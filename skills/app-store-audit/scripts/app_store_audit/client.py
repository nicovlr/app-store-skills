"""Minimal App Store Connect API client.

- ES256 JWT signed with the system `openssl` (no PyJWT, no pip install). The .p8 file is only ever
  passed to openssl as a path; its content is never read into Python or printed.
- GET by default. Any other method needs allow_write=True, which only the explicit, user-approved
  commands (create-request, reply) pass.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from typing import Iterator, Optional

API = "https://api.appstoreconnect.apple.com"
USER_AGENT = "app-store-skills/0.4"


class APIError(Exception):
    def __init__(self, code: int, detail: str):
        super().__init__(f"HTTP {code}: {summarize_error(detail)}")
        self.code, self.detail = code, detail


class SigningError(Exception):
    pass


def summarize_error(detail: str) -> str:
    """Apple returns {"errors": [{"title", "detail"}]}; keep it short and free of tokens."""
    try:
        errors = json.loads(detail).get("errors") or []
        if errors:
            return "; ".join(f"{e.get('title', '')}: {e.get('detail', '')}".strip(": ") for e in errors)[:400]
    except (ValueError, AttributeError):
        pass
    return (detail or "")[:400]


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def der_to_raw(der: bytes, size: int = 32) -> bytes:
    """openssl emits an ECDSA signature as DER SEQUENCE{INTEGER r, INTEGER s}; JWS wants r||s."""
    if len(der) < 8 or der[0] != 0x30:
        raise SigningError("unexpected signature format from openssl")
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    out = b""
    for _ in range(2):
        if der[i] != 0x02:
            raise SigningError("unexpected signature format from openssl")
        length = der[i + 1]
        value = der[i + 2:i + 2 + length].lstrip(b"\0")
        if len(value) > size:
            raise SigningError("signature component too long")
        out += value.rjust(size, b"\0")
        i += 2 + length
    return out


def make_jwt(issuer_id: str, key_id: str, key_path: str, now: Optional[int] = None, lifetime: int = 1080) -> str:
    """App Store Connect token: ES256, kid = key id, iss = issuer id, aud = appstoreconnect-v1, <= 20 minutes."""
    if not shutil.which("openssl"):
        raise SigningError("openssl not found on PATH")
    now = int(time.time()) if now is None else now
    header = b64url(json.dumps({"alg": "ES256", "kid": key_id, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64url(json.dumps({"iss": issuer_id, "iat": now, "exp": now + lifetime, "aud": "appstoreconnect-v1"},
                                separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode()
    result = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key_path], input=signing_input,
                            capture_output=True)
    if result.returncode != 0 or not result.stdout:
        # openssl's message names the file but never prints key material
        raise SigningError("openssl could not sign with the key file (wrong path, unreadable, or not a .p8 EC key)")
    return f"{header}.{payload}.{b64url(der_to_raw(result.stdout))}"


class Client:
    def __init__(self, issuer_id: str, key_id: str, key_path: str, timeout: int = 120):
        self.issuer_id, self.key_id, self.key_path, self.timeout = issuer_id, key_id, key_path, timeout
        self._token, self._token_time = None, 0

    def token(self) -> str:
        now = int(time.time())
        if not self._token or now - self._token_time > 900:
            self._token, self._token_time = make_jwt(self.issuer_id, self.key_id, self.key_path, now), now
        return self._token

    def request(self, path: str, accept: str = "application/json", raw: bool = False, method: str = "GET",
                body: Optional[dict] = None, allow_write: bool = False):
        if method != "GET" and not allow_write:
            raise PermissionError(f"{method} {path} refused: this tool is read-only unless a write is explicitly approved")
        url = path if path.startswith("https://") else API + path
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            headers = {"Authorization": "Bearer " + self.token(), "Accept": accept, "User-Agent": USER_AGENT}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    payload = response.read()
                if raw:
                    return gunzip(payload)
                return json.loads(payload) if payload else {}
            except urllib.error.HTTPError as error:
                detail = error.read().decode(errors="replace")
                retryable = error.code == 429 or error.code >= 500
                if retryable and attempt < 3 and method == "GET":
                    wait = _retry_after(error) or 5 * (attempt + 1)
                    time.sleep(min(wait, 60))
                    continue
                raise APIError(error.code, detail)
            except urllib.error.URLError as error:
                if attempt < 3 and method == "GET":
                    time.sleep(5 * (attempt + 1))
                    continue
                raise APIError(0, f"network error: {error.reason}")
        raise APIError(0, "gave up after retries")

    def get(self, path: str, **kwargs):
        return self.request(path, **kwargs)

    def paginate(self, path: str, max_pages: int = 50) -> Iterator[dict]:
        url, pages = path, 0
        while url and pages < max_pages:
            page = self.get(url)
            for item in page.get("data") or []:
                yield item
            url = (page.get("links") or {}).get("next")
            pages += 1


def _retry_after(error) -> Optional[int]:
    try:
        return int(error.headers.get("Retry-After"))
    except (TypeError, ValueError, AttributeError):
        return None


def gunzip(payload: bytes) -> bytes:
    return gzip.decompress(payload) if payload[:2] == b"\x1f\x8b" else payload


def download(url: str, expected_md5: Optional[str] = None, timeout: int = 120) -> bytes:
    """Analytics report segment: pre-signed URL (no Authorization header). Checks Apple's MD5 when given."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                payload = response.read()
            break
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    if expected_md5 and hashlib.md5(payload, usedforsecurity=False).hexdigest().lower() != expected_md5.lower():
        raise APIError(0, "segment checksum mismatch")
    return gunzip(payload)
