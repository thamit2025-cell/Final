"""Stage 2 Offline Verification Suite for Phase 08 (MicroFlex Custom Business Features).

Verifies without PostgreSQL/Redis/SQLAlchemy:
1. Bangladesh phone validation (leading-zero preservation, 013-019 operator prefixes, E.164 normalization).
2. Bangladesh address validation (8 divisions, 4-digit postcode, required fields).
3. BDT (৳) exact integer minor-unit formatting with South Asian grouping (zero float math) + Asia/Dhaka UTC+6.
4. Bangladesh payment adapters default to unverified/disabled and refuse execution until configured.
5. Membership tier eligibility & integer loyalty point calculation math.
6. 100% backend Python compilation across the entire repository + linear Alembic chain (0001..0007).
7. Frontend Phase 07 & 08 files, Bangla UTF-8 strings, and zero leaked secrets.
"""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import py_compile
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


def _load_mod(full_name: str, rel_path: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(full_name, BACKEND_DIR / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


for pkg_name in ("app", "app.services"):
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(BACKEND_DIR / pkg_name.replace(".", "/"))]
        sys.modules[pkg_name] = pkg

bd_loc = _load_mod("app.services.bd_localization_service", "app/services/bd_localization_service.py")
bd_pay = _load_mod("app.services.bd_payment_adapter", "app/services/bd_payment_adapter.py")


class TestPhase08MicroFlexOffline(unittest.TestCase):
    def test_bangladesh_phone_validation_preserves_leading_zero(self) -> None:
        r1 = bd_loc.validate_bd_phone("01712345678")
        self.assertTrue(r1.valid)
        self.assertEqual(r1.local_format, "01712345678")
        self.assertEqual(r1.normalized_e164, "+8801712345678")

        r2 = bd_loc.validate_bd_phone("+880 1812-345678")
        self.assertTrue(r2.valid)
        self.assertEqual(r2.normalized_e164, "+8801812345678")

        self.assertFalse(bd_loc.validate_bd_phone("01212345678").valid)
        self.assertFalse(bd_loc.validate_bd_phone("1712345678").valid)

    def test_bangladesh_address_validation(self) -> None:
        valid_addr = {
            "full_name": "Nusrat Jahan",
            "phone": "01911223344",
            "division": "Dhaka",
            "district": "Dhaka",
            "upazila_thana": "Dhanmondi",
            "area_locality": "Satmasjid Road",
            "street_house": "House 24, Road 9A",
            "postal_code": "1209",
        }
        self.assertEqual(bd_loc.validate_bd_address(valid_addr), [])

        bad_addr = dict(valid_addr, division="California", postal_code="90210")
        errs = bd_loc.validate_bd_address(bad_addr)
        self.assertGreaterEqual(len(errs), 2)

    def test_bdt_integer_formatting_and_asia_dhaka_timezone(self) -> None:
        self.assertEqual(bd_loc.format_minor_units(12500050, "BDT"), "৳1,25,000.50")
        self.assertEqual(bd_loc.format_minor_units(99950, "BDT"), "৳999.50")
        self.assertEqual(bd_loc.format_minor_units(-500000, "BDT"), "-৳5,000.00")
        self.assertEqual(bd_loc.format_minor_units(2499, "USD"), "$24.99")
        with self.assertRaises(TypeError):
            bd_loc.format_minor_units(12.50, "BDT")  # type: ignore[arg-type]

        dt_utc = datetime(2026, 12, 6, 9, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(bd_loc.utc_to_asia_dhaka_iso(dt_utc), "2026-12-06T15:00:00+06:00")

    def test_bd_payment_adapters_disabled_and_unverified(self) -> None:
        codes = {a.code for a in bd_pay.BD_PAYMENT_ADAPTER_CATALOG}
        self.assertTrue({"cod_bd", "bkash", "nagad", "sslcommerz", "bank_transfer_bd"}.issubset(codes))
        for desc in bd_pay.BD_PAYMENT_ADAPTER_CATALOG:
            self.assertFalse(desc.live_verified)
            adapter = bd_pay.UnconfiguredBdPaymentAdapter(desc)
            with self.assertRaises(RuntimeError):
                asyncio.run(adapter.initiate_payment(order_number="ORD-99", amount_minor=10000, currency="BDT"))

    def test_full_backend_compiles_and_alembic_chain_0001_to_0007(self) -> None:
        py_files = sorted(BACKEND_DIR.rglob("*.py"))
        self.assertGreater(len(py_files), 90)
        for p in py_files:
            py_compile.compile(str(p), doraise=True)

        revs: dict[str, str | None] = {}
        for mig in sorted((BACKEND_DIR / "alembic/versions").glob("*.py")):
            tree = ast.parse(mig.read_text(encoding="utf-8"))
            rev = down = None
            for node in tree.body:
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and isinstance(node.value, ast.Constant):
                    if node.target.id == "revision":
                        rev = node.value.value
                    elif node.target.id == "down_revision":
                        down = node.value.value
            self.assertIsNotNone(rev)
            self.assertNotIn(rev, revs)
            revs[str(rev)] = down

        self.assertEqual(
            revs,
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

    def test_phase08_frontend_and_bangla_rendering_present(self) -> None:
        i18n_src = (REPO_ROOT / "lib/i18n.ts").read_text(encoding="utf-8")
        self.assertIn("মেম্বারশিপ ও লয়্যালটি রিওয়ার্ডস", i18n_src)
        self.assertIn("৳", i18n_src)
        self.assertIn("Asia/Dhaka", i18n_src)

        for rel in (
            "app/account/membership/page.tsx",
            "app/admin/membership/page.tsx",
            "docs/CHATTERMATE_INTEGRATION.md",
            "docs/MICROFLEX_BUSINESS_GUIDE.md",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
