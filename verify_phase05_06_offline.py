"""Offline verification suite for MicroFlex Commerce Phases 05 & 06.

Runs in environments without PostgreSQL/Redis/SQLAlchemy installed by verifying:
1. Python syntax & AST compilation across 100% of backend files.
2. Linear, conflict-free Alembic migration graph (0001 -> 0002 -> 0003 -> 0004 -> 0005).
3. Phase 05 state machines (Shipment, Return/RMA, Support Ticket).
4. Security sanitization (HTML XSS stripping, javascript: URL rejection, CSV formula guard).
5. Pydantic v2 schema AST checks (always) and runtime validation (when Pydantic v2 is installed).
6. Frontend TypeScript/TSX route presence & non-empty checks.
"""

from __future__ import annotations

import ast
import importlib.util
import py_compile
import sys
import types
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pydantic
from pydantic import ValidationError

PYDANTIC_MAJOR = int(getattr(pydantic, "__version__", "1.0.0").split(".")[0])

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _load_mod(full_name: str, rel_path: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(full_name, BACKEND_DIR / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


# Stub package containers so pure-Python enum/sanitizer/schema modules can be loaded
# without triggering SQLAlchemy/pgvector imports in `app.models.__init__`.
for pkg_name in ("app", "app.core", "app.models", "app.schemas"):
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(BACKEND_DIR / pkg_name.replace(".", "/"))]
        sys.modules[pkg_name] = pkg

sanitize_mod = _load_mod("app.core.sanitize", "app/core/sanitize.py")
catalog_enums_mod = _load_mod("app.models.catalog_enums", "app/models/catalog_enums.py")
commerce_enums_mod = _load_mod("app.models.commerce_enums", "app/models/commerce_enums.py")

if PYDANTIC_MAJOR >= 2:
    shipping_schemas = _load_mod("app.schemas.shipping", "app/schemas/shipping.py")
    returns_schemas = _load_mod("app.schemas.returns_support", "app/schemas/returns_support.py")
    customer_schemas = _load_mod("app.schemas.customer_portal", "app/schemas/customer_portal.py")
    staff_cms_schemas = _load_mod("app.schemas.staff_cms_settings", "app/schemas/staff_cms_settings.py")
else:
    shipping_schemas = None
    returns_schemas = None
    customer_schemas = None
    staff_cms_schemas = None


class TestBackendCompilationAndMigrations(unittest.TestCase):
    def test_all_backend_python_files_compile_cleanly(self) -> None:
        py_files = sorted(BACKEND_DIR.rglob("*.py"))
        self.assertGreater(len(py_files), 40)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_alembic_migration_chain_is_linear_and_unique(self) -> None:
        versions_dir = BACKEND_DIR / "alembic" / "versions"
        revisions: dict[str, str | None] = {}
        for mig in sorted(versions_dir.glob("*.py")):
            tree = ast.parse(mig.read_text(encoding="utf-8"))
            rev = None
            down = None
            for node in tree.body:
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    if node.target.id == "revision" and isinstance(node.value, ast.Constant):
                        rev = node.value.value
                    elif node.target.id == "down_revision" and isinstance(node.value, ast.Constant):
                        down = node.value.value
            self.assertIsNotNone(rev, f"Missing revision in {mig.name}")
            self.assertNotIn(rev, revisions, f"Duplicate Alembic revision ID: {rev}")
            revisions[str(rev)] = down

        self.assertEqual(
            revisions,
            {
                "0001_extensions": None,
                "0002_identity_system": "0001_extensions",
                "0003_catalog": "0002_identity_system",
                "0004_commerce_core": "0003_catalog",
                "0005_shipping_returns_support": "0004_commerce_core",
                "0006_ai_chattermate": "0005_shipping_returns_support",
                "0007_microflex_extensions": "0006_ai_chattermate",
                "0008_bnpl_fintech_ecosystem": "0007_microflex_extensions",
            },
        )


class TestPhase05StateMachines(unittest.TestCase):
    def test_shipment_lifecycle_transitions(self) -> None:
        ShipmentStatus = commerce_enums_mod.ShipmentStatus
        can_t = commerce_enums_mod.can_transition_shipment
        self.assertTrue(can_t(ShipmentStatus.LABEL_CREATED.value, ShipmentStatus.DISPATCHED.value))
        self.assertTrue(can_t(ShipmentStatus.DISPATCHED.value, ShipmentStatus.DELIVERED.value))
        self.assertFalse(can_t(ShipmentStatus.DELIVERED.value, ShipmentStatus.IN_TRANSIT.value))
        self.assertFalse(can_t(ShipmentStatus.LABEL_CREATED.value, ShipmentStatus.DELIVERED.value))

    def test_return_rma_lifecycle_transitions(self) -> None:
        ReturnStatus = commerce_enums_mod.ReturnStatus
        can_t = commerce_enums_mod.can_transition_return
        self.assertTrue(can_t(ReturnStatus.REQUESTED.value, ReturnStatus.APPROVED.value))
        self.assertTrue(can_t(ReturnStatus.REQUESTED.value, ReturnStatus.REJECTED.value))
        self.assertTrue(can_t(ReturnStatus.APPROVED.value, ReturnStatus.RECEIVED.value))
        self.assertTrue(can_t(ReturnStatus.RECEIVED.value, ReturnStatus.RESOLVED.value))
        self.assertTrue(can_t(ReturnStatus.RESOLVED.value, ReturnStatus.CLOSED.value))
        self.assertFalse(can_t(ReturnStatus.REQUESTED.value, ReturnStatus.RESOLVED.value))
        self.assertFalse(can_t(ReturnStatus.CLOSED.value, ReturnStatus.APPROVED.value))

    def test_support_ticket_transitions(self) -> None:
        TicketStatus = commerce_enums_mod.TicketStatus
        can_t = commerce_enums_mod.can_transition_ticket
        self.assertTrue(can_t(TicketStatus.OPEN.value, TicketStatus.ASSIGNED.value))
        self.assertTrue(can_t(TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value))
        self.assertTrue(can_t(TicketStatus.CLOSED.value, TicketStatus.OPEN.value))


class TestSecuritySanitizationAndSchemas(unittest.TestCase):
    def test_html_sanitizer_strips_xss_and_event_handlers(self) -> None:
        dirty = (
            '<p onclick="evil()">Hello</p><script>alert(1)</script>'
            '<a href="javascript:alert(2)">Bad</a>'
            '<a href="https://example.com" target="_blank">Good</a>'
        )
        clean = sanitize_mod.sanitize_html(dirty)
        self.assertNotIn("<script", clean)
        self.assertNotIn("alert(1)", clean)
        self.assertNotIn("onclick", clean)
        self.assertNotIn("javascript:", clean)
        self.assertIn("https://example.com", clean)
        self.assertIn('rel="noopener noreferrer"', clean)

    def test_url_validator_blocks_javascript_and_data_schemes(self) -> None:
        self.assertTrue(sanitize_mod.is_safe_url("/products/widget"))
        self.assertTrue(sanitize_mod.is_safe_url("https://microflex.example/track/123"))
        self.assertFalse(sanitize_mod.is_safe_url("javascript:alert(1)"))
        self.assertFalse(sanitize_mod.is_safe_url("  JaVaScRiPt:alert(1)"))
        self.assertFalse(sanitize_mod.is_safe_url("data:text/html,<script>alert(1)</script>"))
        with self.assertRaises(ValueError):
            sanitize_mod.validate_safe_url("javascript:void(0)")

    def test_csv_formula_injection_and_filename_safety(self) -> None:
        self.assertEqual(sanitize_mod.sanitize_csv_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(sanitize_mod.sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_mod.sanitize_csv_cell("ORD-123"), "ORD-123")
        self.assertEqual(sanitize_mod.safe_filename("../../etc/passwd", "csv"), "etc_passwd.csv")

    def test_pydantic_v2_schema_files_define_security_guards_ast(self) -> None:
        schema_expectations = {
            "app/schemas/customer_portal.py": ['extra="forbid"', "CustomerProfileUpdate"],
            "app/schemas/shipping.py": ["ShippingMethodCreate", "CarrierCreate", "model_validator"],
            "app/schemas/returns_support.py": ["AttachmentMetaInput", "ALLOWED_ATTACHMENT_TYPES", "RefundCreate"],
            "app/schemas/staff_cms_settings.py": ["BannerCreate", "validate_safe_url", "CmsPageCreate"],
            "app/schemas/admin_reports.py": ["DatePreset", "ReturnReportOut"],
        }
        for rel, markers in schema_expectations.items():
            src = (BACKEND_DIR / rel).read_text(encoding="utf-8")
            ast.parse(src)
            for marker in markers:
                self.assertIn(marker, src, f"Missing expected marker '{marker}' in {rel}")

    @unittest.skipIf(
        PYDANTIC_MAJOR < 2,
        f"Requires Pydantic v2 (environment has pydantic {pydantic.__version__})",
    )
    def test_pydantic_schemas_enforce_strict_validation(self) -> None:
        assert customer_schemas and shipping_schemas and staff_cms_schemas and returns_schemas

        # Customer profile rejects mass-assignment of staff/role fields
        with self.assertRaises(ValidationError):
            customer_schemas.CustomerProfileUpdate(first_name="Jane", user_type="staff")

        # Shipping method rejects invalid day range and negative cents
        with self.assertRaises(ValidationError):
            shipping_schemas.ShippingMethodCreate(
                code="bad", name="Bad", price_cents=500, estimated_min_days=5, estimated_max_days=2
            )
        with self.assertRaises(ValidationError):
            shipping_schemas.ShippingMethodCreate(code="neg", name="Neg", price_cents=-10)

        # Banner rejects unsafe javascript: CTA URL and reversed dates
        with self.assertRaises(ValidationError):
            staff_cms_schemas.BannerCreate(headline="Sale", cta_href="javascript:alert(1)")
        now = datetime.now(UTC)
        with self.assertRaises(ValidationError):
            staff_cms_schemas.BannerCreate(
                headline="Sale", starts_at=now, ends_at=now - timedelta(hours=1)
            )

        # Support attachment rejects executable files and disallowed MIME types
        with self.assertRaises(ValidationError):
            returns_schemas.AttachmentMetaInput(
                storage_key="k/1",
                filename="malware.exe",
                content_type="application/pdf",
                size_bytes=1024,
            )
        with self.assertRaises(ValidationError):
            returns_schemas.AttachmentMetaInput(
                storage_key="k/2",
                filename="photo.png",
                content_type="application/x-msdownload",
                size_bytes=1024,
            )

        # Valid schemas succeed
        valid_carrier = shipping_schemas.CarrierCreate(
            code="ups_ground",
            name="UPS Ground",
            tracking_url_template="https://ups.example/track/{tracking_number}",
        )
        self.assertEqual(valid_carrier.integration_mode.value, "manual")
        valid_refund = returns_schemas.RefundCreate(order_id=uuid.uuid4(), amount_cents=1500)
        self.assertEqual(valid_refund.amount_cents, 1500)


class TestFrontendRoutesPresence(unittest.TestCase):
    def test_all_phase05_06_frontend_pages_exist(self) -> None:
        required_pages = [
            "lib/api.ts",
            "components/portal/StatusBadge.tsx",
            "components/portal/CustomerShell.tsx",
            "components/portal/AdminShell.tsx",
            "app/page.tsx",
            "app/faq/page.tsx",
            "app/track/page.tsx",
            "app/pages/[slug]/page.tsx",
            "app/account/page.tsx",
            "app/account/profile/page.tsx",
            "app/account/addresses/page.tsx",
            "app/account/security/page.tsx",
            "app/account/orders/page.tsx",
            "app/account/wishlist/page.tsx",
            "app/account/returns/page.tsx",
            "app/account/support/page.tsx",
            "app/account/notifications/page.tsx",
            "app/admin/page.tsx",
            "app/admin/shipping/page.tsx",
            "app/admin/returns/page.tsx",
            "app/admin/support/page.tsx",
            "app/admin/reports/page.tsx",
            "app/admin/cms/page.tsx",
            "app/admin/staff/page.tsx",
            "app/admin/settings/page.tsx",
            "app/admin/audit-logs/page.tsx",
            "app/admin/health/page.tsx",
        ]
        for rel in required_pages:
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing frontend file: {rel}")
            content = path.read_text(encoding="utf-8")
            self.assertGreater(len(content), 100, f"Frontend file unexpectedly empty: {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
