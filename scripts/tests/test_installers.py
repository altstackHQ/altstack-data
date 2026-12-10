import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPS = {
    "activepieces": ["ACTIVEPIECES_DB_PASSWORD"],
    "affine": ["AFFINE_DB_PASSWORD"],
    "akaunting": ["AKAUNTING_DB_PASSWORD", "AKAUNTING_DB_ROOT_PASSWORD"],
    "glitchtip": ["GLITCHTIP_DB_PASSWORD", "GLITCHTIP_SECRET_KEY"],
    "keycloak": ["KEYCLOAK_ADMIN_PASSWORD", "KEYCLOAK_DB_PASSWORD"],
    "odoo": ["ODOO_DB_PASSWORD"],
    "plane": ["POSTGRES_PASSWORD", "PLANE_SECRET_KEY"],
    "rustfs": ["RUSTFS_ACCESS_KEY", "RUSTFS_SECRET_KEY"],
    "plausible": ["POSTGRES_PASSWORD", "SECRET_KEY_BASE"],
    "n8n": ["N8N_BASIC_AUTH_PASSWORD", "N8N_ENCRYPTION_KEY"],
}
ROOTS = ("deployments", "docker-deploy")


def usable_bash():
    candidate = shutil.which("bash")
    if not candidate:
        return None
    try:
        result = subprocess.run(
            [candidate, "--version"],
            text=True,
            capture_output=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return candidate if result.returncode == 0 else None


BASH = usable_bash()


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def fake_tools(bin_dir: Path, openssl_script: str) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    write_executable(bin_dir / "docker", "#!/bin/sh\nexit 0\n")
    write_executable(bin_dir / "openssl", openssl_script)


def run_installer(installer: Path, cwd: Path, bin_dir: Path):
    env = os.environ.copy()
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    return subprocess.run(
        [BASH, str(installer)],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


class InstallerStaticTests(unittest.TestCase):
    def test_supabase_templates_require_generated_secrets(self):
        full_installer = (ROOT / "deployments" / "supabase" / "install.sh").read_text(encoding="utf-8")
        full_compose = (ROOT / "deployments" / "supabase" / "docker-compose.yml").read_text(encoding="utf-8")
        minimal_installer = (ROOT / "docker-deploy" / "supabase" / "install.sh").read_text(encoding="utf-8")
        minimal_compose = (ROOT / "docker-deploy" / "supabase" / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn("ensure_supabase_env", full_installer)
        self.assertIn("generate-supabase-env.py", full_installer)
        self.assertIn("80e3de788fd8d510665f9c48d51c27778864a0e8", full_installer)
        for key in ("POSTGRES_PASSWORD", "JWT_SECRET", "ANON_KEY", "SERVICE_KEY"):
            self.assertIn(key, full_installer)
            self.assertIn(key, full_compose)
        for key in ("POSTGRES_PASSWORD", "JWT_SECRET"):
            self.assertIn(key, minimal_installer)
            self.assertIn(key, minimal_compose)
        for insecure in ("postgres:postgres@db", "your-super-secret-jwt-token", "POSTGRES_PASSWORD: postgres"):
            self.assertNotIn(insecure, full_compose)
            self.assertNotIn(insecure, minimal_compose)
        self.assertIn("set -euo pipefail", full_installer)
        self.assertIn("set -euo pipefail", minimal_installer)

    def test_all_hardened_installers_and_compose_files_use_the_required_secrets(self):
        insecure_defaults = (
            "changeme123",
            "ChangeMeChangeMe",
            "replace-me-with-a-secure-random-string",
            "POSTGRES_PASSWORD: affine",
            "POSTGRES_PASSWORD: odoo",
            "RUSTFS_ACCESS_KEY=admin",
            "RUSTFS_SECRET_KEY=changeme123",
            "POSTGRES_PASSWORD=postgres",
            "POSTGRES_PASSWORD=plausible",
        )
        for root_name in ROOTS:
            for app, required in APPS.items():
                with self.subTest(root=root_name, app=app):
                    installer = (ROOT / root_name / app / "install.sh").read_text(encoding="utf-8")
                    compose = (ROOT / root_name / app / "docker-compose.yml").read_text(encoding="utf-8")
                    self.assertIn("set -euo pipefail", installer)
                    self.assertIn("ensure_env()", installer)
                    self.assertIn("ensure_env " + " ".join(required), installer)
                    self.assertIn("umask 077", installer)
                    self.assertIn("openssl rand -hex 32", installer)
                    self.assertIn("chmod 600 .env", installer)
                    self.assertTrue(all(value not in installer for value in insecure_defaults))
                    self.assertTrue(all(value not in compose for value in insecure_defaults))
                    placeholders = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", compose))
                    self.assertTrue(set(required).issubset(placeholders), (required, placeholders))

    def test_installer_scripts_have_valid_bash_syntax_when_bash_is_available(self):
        if not BASH:
            self.skipTest("No usable Bash interpreter is available on this machine.")
        for root_name in ROOTS:
            for app in APPS:
                installer = ROOT / root_name / app / "install.sh"
                result = subprocess.run(
                    [BASH, "-n", str(installer)],
                    text=True,
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(BASH, "A usable Bash interpreter is required to execute deployment installers")
class InstallerSecretTests(unittest.TestCase):
    def test_all_hardened_installers_generate_private_env_and_preserve_it(self):
        fake_openssl = (
            "#!/bin/sh\n"
            "[ \"$1\" = rand ] && [ \"$2\" = -hex ] && [ \"$3\" = 32 ] || exit 2\n"
            "printf '%064d' 0\n"
        )

        for root_name in ROOTS:
            for app, required in APPS.items():
                with self.subTest(root=root_name, app=app), tempfile.TemporaryDirectory() as temp:
                    work = Path(temp)
                    bin_dir = work / "bin"
                    fake_tools(bin_dir, fake_openssl)
                    installer = ROOT / root_name / app / "install.sh"

                    result = run_installer(installer, work, bin_dir)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

                    app_dir = work / f"{app}-deploy"
                    env_file = app_dir / ".env"
                    compose_file = app_dir / "docker-compose.yml"
                    self.assertTrue(env_file.is_file())
                    self.assertTrue(compose_file.is_file())

                    lines = env_file.read_text(encoding="utf-8").splitlines()
                    values = dict(line.split("=", 1) for line in lines)
                    self.assertEqual(set(values), set(required))
                    self.assertTrue(all(len(value) == 64 for value in values.values()))
                    self.assertTrue(all(set(value) <= set("0123456789abcdef") for value in values.values()))
                    self.assertTrue(all(value not in result.stdout + result.stderr for value in values.values()))

                    if os.name != "nt":
                        self.assertEqual(stat.S_IMODE(env_file.stat().st_mode), 0o600)

                    compose = compose_file.read_text(encoding="utf-8")
                    for name in required:
                        self.assertIn(name, compose)

                    original = env_file.read_bytes()
                    write_executable(bin_dir / "openssl", "#!/bin/sh\nexit 99\n")
                    rerun = run_installer(installer, work, bin_dir)
                    self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
                    self.assertEqual(env_file.read_bytes(), original)

    def test_existing_incomplete_env_fails_without_overwriting_it(self):
        app = "activepieces"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            bin_dir = work / "bin"
            fake_tools(bin_dir, "#!/bin/sh\nexit 99\n")
            app_dir = work / f"{app}-deploy"
            app_dir.mkdir()
            env_file = app_dir / ".env"
            original = b"KEEP_ME=unchanged\n"
            env_file.write_bytes(original)

            result = run_installer(ROOT / "deployments" / app / "install.sh", work, bin_dir)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(env_file.read_bytes(), original)


@unittest.skipUnless(BASH, "A usable Bash interpreter is required to execute Supabase installers")
class SupabaseInstallerTests(unittest.TestCase):
    def test_full_installer_generates_complete_private_env_and_preserves_it(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            bin_dir = work / "bin"
            fake_tools(bin_dir, "#!/bin/sh\\nexit 0\\n")
            write_executable(
                bin_dir / "curl",
                "#!/bin/sh\\n"
                "[ \"$1\" = -fsSL ] && [ \"$3\" = -o ] || exit 2\\n"
                "cp \"$SUPABASE_GENERATOR_SOURCE\" \"$4\"\\n",
            )
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["SUPABASE_GENERATOR_SOURCE"] = str(ROOT / "scripts" / "generate-supabase-env.py")
            installer = ROOT / "deployments" / "supabase" / "install.sh"

            result = subprocess.run(
                [BASH, str(installer)], cwd=work, env=env, text=True,
                capture_output=True, check=False, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            env_file = work / "supabase-deploy" / ".env"
            compose_file = work / "supabase-deploy" / "docker-compose.yml"
            self.assertTrue(env_file.is_file())
            self.assertTrue(compose_file.is_file())
            values = dict(line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines())
            expected = {
                "JWT_SECRET", "ANON_KEY", "SERVICE_ROLE_KEY", "SERVICE_KEY",
                "SECRET_KEY_BASE", "REALTIME_DB_ENC_KEY", "VAULT_ENC_KEY",
                "PG_META_CRYPTO_KEY", "LOGFLARE_PUBLIC_ACCESS_TOKEN",
                "LOGFLARE_PRIVATE_ACCESS_TOKEN", "S3_PROTOCOL_ACCESS_KEY_ID",
                "S3_PROTOCOL_ACCESS_KEY_SECRET", "MINIO_ROOT_PASSWORD",
                "POSTGRES_PASSWORD", "DASHBOARD_PASSWORD",
            }
            self.assertEqual(set(values), expected)
            self.assertEqual(values["SERVICE_KEY"], values["SERVICE_ROLE_KEY"])
            self.assertTrue(all(value not in result.stdout + result.stderr for value in values.values()))
            self.assertIn("POSTGRES_PASSWORD", compose_file.read_text(encoding="utf-8"))
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(env_file.stat().st_mode), 0o600)

            original = env_file.read_bytes()
            write_executable(bin_dir / "curl", "#!/bin/sh\\nexit 99\\n")
            rerun = subprocess.run(
                [BASH, str(installer)], cwd=work, env=env, text=True,
                capture_output=True, check=False, timeout=30,
            )
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
            self.assertEqual(env_file.read_bytes(), original)

    def test_full_installer_refuses_incomplete_existing_env_without_overwriting(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            app_dir = work / "supabase-deploy"
            app_dir.mkdir()
            env_file = app_dir / ".env"
            original = b"POSTGRES_PASSWORD=keep-this-file\\n"
            env_file.write_bytes(original)
            bin_dir = work / "bin"
            fake_tools(bin_dir, "#!/bin/sh\\nexit 99\\n")
            write_executable(bin_dir / "curl", "#!/bin/sh\\nexit 99\\n")
            env = os.environ.copy()
            env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
            env["SUPABASE_GENERATOR_SOURCE"] = str(ROOT / "scripts" / "generate-supabase-env.py")

            result = subprocess.run(
                [BASH, str(ROOT / "deployments" / "supabase" / "install.sh")],
                cwd=work, env=env, text=True, capture_output=True, check=False, timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(env_file.read_bytes(), original)

    def test_minimal_installer_generates_and_preserves_required_values(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            bin_dir = work / "bin"
            fake_tools(
                bin_dir,
                "#!/bin/sh\\n"
                "[ \"$1\" = rand ] && [ \"$2\" = -hex ] && [ \"$3\" = 32 ] || exit 2\\n"
                "printf '%064d' 0\\n",
            )
            installer = ROOT / "docker-deploy" / "supabase" / "install.sh"
            result = run_installer(installer, work, bin_dir)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            env_file = work / "supabase-deploy" / ".env"
            compose_file = work / "supabase-deploy" / "docker-compose.yml"
            self.assertTrue(env_file.is_file())
            self.assertTrue(compose_file.is_file())
            values = dict(line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines())
            self.assertEqual(set(values), {"POSTGRES_PASSWORD", "JWT_SECRET"})
            self.assertTrue(all(len(value) == 64 for value in values.values()))
            self.assertTrue(all(value not in result.stdout + result.stderr for value in values.values()))

            original = env_file.read_bytes()
            write_executable(bin_dir / "openssl", "#!/bin/sh\\nexit 99\\n")
            rerun = run_installer(installer, work, bin_dir)
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
            self.assertEqual(env_file.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
