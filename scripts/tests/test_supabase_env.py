import base64
import hashlib
import hmac
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "generate-supabase-env.py"


def decode_segment(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def decode_and_verify_jwt(token: str, secret: str):
    header_part, payload_part, signature_part = token.split(".")
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual = decode_segment(signature_part)
    if not hmac.compare_digest(expected, actual):
        raise AssertionError("JWT signature did not verify")
    return json.loads(decode_segment(header_part)), json.loads(decode_segment(payload_part))


class SupabaseEnvTests(unittest.TestCase):
    def test_generates_private_values_and_valid_legacy_jwt_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / ".env"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--output", str(output)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            values = dict(
                line.split("=", 1)
                for line in output.read_text(encoding="utf-8").splitlines()
            )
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

            anon_header, anon_payload = decode_and_verify_jwt(values["ANON_KEY"], values["JWT_SECRET"])
            service_header, service_payload = decode_and_verify_jwt(values["SERVICE_ROLE_KEY"], values["JWT_SECRET"])
            self.assertEqual(anon_header, {"alg": "HS256", "typ": "JWT"})
            self.assertEqual(service_header, {"alg": "HS256", "typ": "JWT"})
            self.assertEqual(anon_payload["role"], "anon")
            self.assertEqual(service_payload["role"], "service_role")
            for payload in (anon_payload, service_payload):
                self.assertEqual(payload["iss"], "supabase")
                self.assertGreater(payload["exp"], payload["iat"])

            self.assertEqual(len(values["POSTGRES_PASSWORD"]), 32)
            self.assertTrue(all(char in "0123456789abcdef" for char in values["POSTGRES_PASSWORD"]))
            self.assertEqual(len(base64.b64decode(values["JWT_SECRET"])), 30)
            self.assertEqual(len(base64.b64decode(values["SECRET_KEY_BASE"])), 48)
            self.assertTrue(all(value not in result.stdout + result.stderr for value in values.values()))

            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_refuses_to_overwrite_existing_env_file(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / ".env"
            original = b"KEEP_ME=unchanged\n"
            output.write_bytes(original)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--output", str(output)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_bytes(), original)
            self.assertNotIn("KEEP_ME", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
