"""Prompt 09 QA, Security, Accessibility & Bug-Fix Regression Suite."""

from __future__ import annotations

import ast
import py_compile
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


class TestPrompt09QaAndSecurityRegression(unittest.TestCase):
    def test_bug01_04_07_main_app_cors_startup_validation_and_request_id(self) -> None:
        src = (BACKEND_DIR / "app/main.py").read_text(encoding="utf-8")
        self.assertIn("X-AI-Guest-Token", src)
        self.assertIn("validate_chattermate_config", src)
        self.assertIn("X-Request-Id", src)
        self.assertIn("X-Content-Type-Options", src)
        self.assertIn("X-Frame-Options", src)
        self.assertIn("Strict-Transport-Security", src)

    def test_bug02_authenticated_bnpl_preview_has_csrf_protection(self) -> None:
        src = (BACKEND_DIR / "app/api/v1/endpoints/bnpl/router.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "preview_bnpl_checkout":
                self.assertIn("CsrfProtected", ast.unparse(node.args))
                return
        self.fail("preview_bnpl_checkout not found")

    def test_bug03_guest_order_tracking_has_rate_limit(self) -> None:
        src = (BACKEND_DIR / "app/api/v1/endpoints/store/router.py").read_text(encoding="utf-8")
        self.assertIn("guest_track_limiter", src)
        self.assertIn("HTTP_429_TOO_MANY_REQUESTS", src)

    def test_bug05_cms_page_has_defense_in_depth_html_sanitizer(self) -> None:
        src = (REPO_ROOT / "app/pages/[slug]/page.tsx").read_text(encoding="utf-8")
        self.assertIn("stripUnsafeHtml", src)

    def test_bug06_seed_rbac_seeds_default_membership_tiers(self) -> None:
        src = (BACKEND_DIR / "app/db/seed_rbac.py").read_text(encoding="utf-8")
        self.assertIn("DEFAULT_MEMBERSHIP_TIERS", src)
        for tier in ('"free"', '"silver"', '"gold"', '"diamond"'):
            self.assertIn(tier, src)

    def test_zero_secrets_in_frontend_and_zero_broken_internal_links(self) -> None:
        app_routes = set()
        for p in (REPO_ROOT / "app").rglob("page.tsx"):
            rel = "/" + str(p.parent.relative_to(REPO_ROOT / "app"))
            app_routes.add("/" if rel == "/." else rel)

        secret_re = re.compile(r"CHATTERMATE_API_KEY|SECRET_KEY|MFA_ENCRYPTION_KEY|JWT_SIGNING_KEY")
        for f in list((REPO_ROOT / "app").rglob("*.tsx")) + list((REPO_ROOT / "components").rglob("*.tsx")):
            txt = f.read_text(encoding="utf-8")
            self.assertIsNone(secret_re.search(txt), f"Secret reference found in frontend {f}")
            for m in re.finditer(r'href\s*[:=]\s*["\'](/[^"\'#?]+)["\']', txt):
                href = m.group(1)
                if not href.startswith("/pages/") and not href.startswith("/products/"):
                    self.assertIn(href, app_routes, f"Broken internal href {href} in {f}")

    def test_all_115_plus_backend_python_files_compile_cleanly(self) -> None:
        py_files = sorted(BACKEND_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 115)
        for p in py_files:
            py_compile.compile(str(p), doraise=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
