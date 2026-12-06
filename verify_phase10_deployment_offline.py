"""Phase 10 Production Deployment, DevOps, Observability & Ops Verification Suite."""

from __future__ import annotations

import importlib.util
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


class TestPhase10DeploymentAndOps(unittest.TestCase):
    def test_dockerfiles_use_multistage_nonroot_and_healthcheck(self) -> None:
        backend_df = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("AS builder", backend_df)
        self.assertIn("AS runtime", backend_df)
        self.assertIn("USER microflex", backend_df)
        self.assertIn("HEALTHCHECK", backend_df)
        self.assertIn("gunicorn", backend_df)

        frontend_df = (REPO_ROOT / "Dockerfile.frontend").read_text(encoding="utf-8")
        self.assertIn("AS builder", frontend_df)
        self.assertIn("AS runtime", frontend_df)
        self.assertIn("USER nextjs", frontend_df)
        self.assertIn("HEALTHCHECK", frontend_df)
        self.assertIn("server.js", frontend_df)

    def test_docker_compose_and_postgres_init_extensions_exist(self) -> None:
        init_sql = REPO_ROOT / "docker/postgres/init-extensions.sql"
        self.assertTrue(init_sql.is_file(), "Missing docker/postgres/init-extensions.sql")
        sql_text = init_sql.read_text(encoding="utf-8")
        for ext in ("citext", "pg_trgm", "vector", "pgcrypto"):
            self.assertIn(f"CREATE EXTENSION IF NOT EXISTS {ext}", sql_text)

        prod_compose = (REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
        for svc in ("postgres:", "redis:", "backend:", "worker:", "frontend:", "nginx:"):
            self.assertIn(svc, prod_compose)
        self.assertIn("internal: true", prod_compose)
        self.assertIn("no-new-privileges:true", prod_compose)

    def test_nginx_config_has_security_headers_and_rate_limiting(self) -> None:
        nginx = (REPO_ROOT / "docker/nginx/nginx.conf").read_text(encoding="utf-8")
        self.assertIn("server_tokens off;", nginx)
        self.assertIn("limit_req_zone", nginx)
        self.assertIn("Strict-Transport-Security", nginx)
        self.assertIn("X-Frame-Options", nginx)
        self.assertIn("proxy_pass http://backend_api", nginx)
        self.assertIn("proxy_pass http://frontend_web", nginx)

    def test_next_config_enables_standalone_and_hides_powered_by(self) -> None:
        next_cfg = (REPO_ROOT / "next.config.ts").read_text(encoding="utf-8")
        self.assertIn('output: "standalone"', next_cfg)
        self.assertIn("poweredByHeader: false", next_cfg)

    def test_main_app_readyz_returns_503_when_degraded_and_version_is_1_0_0(self) -> None:
        main_src = (BACKEND_DIR / "app/main.py").read_text(encoding="utf-8")
        self.assertIn('APP_VERSION = "1.0.0"', main_src)
        self.assertIn("HTTP_503_SERVICE_UNAVAILABLE", main_src)
        self.assertIn("configure_logging", main_src)
        self.assertIn("init_sentry_if_configured", main_src)

    def test_structured_logging_redacts_secrets_and_pii(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "microflex_logging_mod", BACKEND_DIR / "app/core/logging.py"
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        redacted = mod.redact_value(
            "payload",
            {
                "password": "my-secret-password",
                "nid_number": "1234567890",
                "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.abc.def",
                "safe": "hello Bearer tok12345",
            },
        )
        self.assertEqual(redacted["password"], "[REDACTED]")
        self.assertEqual(redacted["nid_number"], "[REDACTED]")
        self.assertEqual(redacted["authorization"], "[REDACTED]")
        self.assertEqual(redacted["safe"], "hello Bearer [REDACTED]")

    def test_production_env_template_enforces_safe_defaults(self) -> None:
        env_prod = (REPO_ROOT / ".env.production.example").read_text(encoding="utf-8")
        for line in (
            "ENVIRONMENT=production",
            "DEBUG=false",
            "COOKIE_SECURE=true",
            "BNPL_ENABLED=false",
            "CHATTERMATE_ENABLED=false",
            "LOCAL_PAYMENT_ENABLED=false",
            "SUBSCRIPTION_BILLING_ENABLED=false",
            "MICROFLEX_ROLLOUT_PHASE=phase_a_membership_only",
        ):
            self.assertIn(line, env_prod)

    def test_github_workflows_and_runbook_exist(self) -> None:
        ci_yml = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("verify_phase10_deployment_offline.py", ci_yml)
        self.assertIn("alembic upgrade head", ci_yml)
        self.assertIn("docker build -f backend/Dockerfile", ci_yml)

        deploy_yml = (REPO_ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        self.assertIn("preflight-check.sh", deploy_yml)
        self.assertIn("backup-db.sh", deploy_yml)
        self.assertIn("smoke-test.sh", deploy_yml)

        runbook = (REPO_ROOT / "docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md").read_text(encoding="utf-8")
        self.assertIn("Zero-Downtime Release Procedure", runbook)
        self.assertIn("Backup, Disaster Recovery & Rollback", runbook)

    def test_operational_shell_scripts_pass_bash_syntax_check(self) -> None:
        for script_name in (
            "preflight-check.sh",
            "backup-db.sh",
            "restore-db.sh",
            "smoke-test.sh",
        ):
            script_path = REPO_ROOT / "scripts" / script_name
            self.assertTrue(script_path.is_file(), f"Missing {script_path}")
            res = subprocess.run(
                ["bash", "-n", str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"bash -n failed for {script_name}: {res.stderr}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
