#!/usr/bin/env python3
"""Generate private, self-hosted Supabase secrets and legacy HS256 API keys."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _jwt(secret: str, role: str, issued_at: int, expires_at: int) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"role": role, "iss": "supabase", "iat": issued_at, "exp": expires_at}
    encoded_header = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    encoded_payload = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{encoded_header}.{encoded_payload}"
    signature = hmac.new(secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url(signature)}"


def build_values(now: int | None = None) -> dict[str, str]:
    issued_at = int(time.time()) if now is None else int(now)
    expires_at = issued_at + 5 * 3600 * 24 * 365
    jwt_secret = base64.b64encode(secrets.token_bytes(30)).decode("ascii")
    service_role_key = _jwt(jwt_secret, "service_role", issued_at, expires_at)

    return {
        "JWT_SECRET": jwt_secret,
        "ANON_KEY": _jwt(jwt_secret, "anon", issued_at, expires_at),
        "SERVICE_ROLE_KEY": service_role_key,
        # The AltStack's storage template uses this legacy alias.
        "SERVICE_KEY": service_role_key,
        "SECRET_KEY_BASE": base64.b64encode(secrets.token_bytes(48)).decode("ascii"),
        "REALTIME_DB_ENC_KEY": secrets.token_hex(8),
        "VAULT_ENC_KEY": secrets.token_hex(16),
        "PG_META_CRYPTO_KEY": base64.b64encode(secrets.token_bytes(24)).decode("ascii"),
        "LOGFLARE_PUBLIC_ACCESS_TOKEN": base64.b64encode(secrets.token_bytes(24)).decode("ascii"),
        "LOGFLARE_PRIVATE_ACCESS_TOKEN": base64.b64encode(secrets.token_bytes(24)).decode("ascii"),
        "S3_PROTOCOL_ACCESS_KEY_ID": secrets.token_hex(16),
        "S3_PROTOCOL_ACCESS_KEY_SECRET": secrets.token_hex(32),
        "MINIO_ROOT_PASSWORD": secrets.token_hex(16),
        "POSTGRES_PASSWORD": secrets.token_hex(16),
        "DASHBOARD_PASSWORD": secrets.token_hex(16),
    }


def write_env_file(output: Path, values: dict[str, str]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(output, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for name, value in values.items():
                handle.write(f"{name}={value}\n")
            handle.flush()
            os.fsync(handle.fileno())
        output.chmod(0o600)
    except Exception:
        try:
            output.unlink()
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".env"))
    args = parser.parse_args()
    try:
        values = build_values()
        write_env_file(args.output, values)
    except FileExistsError:
        print(f"Refusing to overwrite existing file: {args.output}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"Unable to generate Supabase environment file: {exc}", file=sys.stderr)
        return 1
    print(f"Generated {len(values)} Supabase values in {args.output}; values were not displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
