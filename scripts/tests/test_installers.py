import os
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
}
ROOTS = ("deployments", "docker-deploy")
BASH = shutil.which("bash")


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


@unittest.skipUnless(BASH, "Bash is required to exercise the deployment installers")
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
        required = APPS[app]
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


if __name__ == "__main__":
    unittest.main()
