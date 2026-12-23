"""Shared HTTPS SSL & JSON request helper that works reliably on macOS python.org builds.

Maintains full TLS certificate verification using:
1. Configured SSL_CERT_FILE / Python default CA / certifi / OS CA bundle (/etc/ssl/cert.pem)
2. macOS System Keychain extra trusted roots (if present)
3. Verified macOS /usr/bin/curl fallback (Apple native Keychain TLS) if OpenSSL rejects a corporate CA
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


SYSTEM_CA_CANDIDATES = [
    "/etc/ssl/cert.pem",  # macOS system root CA bundle
    "/etc/ssl/certs/ca-certificates.crt",  # Debian/Ubuntu
    "/etc/pki/tls/certs/ca-bundle.crt",  # RHEL/Fedora
]

_CACHED_CTX: ssl.SSLContext | None = None


def _load_macos_keychain_pem() -> str:
    """Export extra trusted roots from macOS System.keychain (e.g. corporate VPN/proxy roots)."""
    if platform.system() != "Darwin":
        return ""
    sec_bin = shutil.which("security")
    if not sec_bin:
        return ""
    chunks: list[str] = []
    for kc in ("/Library/Keychains/System.keychain",):
        if not Path(kc).exists():
            continue
        try:
            proc = subprocess.run(
                [sec_bin, "find-certificate", "-a", "-p", kc],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if proc.returncode == 0 and "BEGIN CERTIFICATE" in proc.stdout:
                chunks.append(proc.stdout)
        except Exception:
            pass
    return "\n".join(chunks)


def build_ssl_context() -> ssl.SSLContext:
    """Return a verified SSLContext using OS/Keychain/certifi CA bundles."""
    global _CACHED_CTX
    if _CACHED_CTX is not None:
        return _CACHED_CTX

    ctx: ssl.SSLContext | None = None

    env_ca = os.environ.get("SSL_CERT_FILE")
    if env_ca and Path(env_ca).is_file():
        ctx = ssl.create_default_context(cafile=env_ca)

    if ctx is None:
        paths = ssl.get_default_verify_paths()
        if paths.cafile and Path(paths.cafile).is_file():
            ctx = ssl.create_default_context()

    if ctx is None:
        try:
            import certifi  # type: ignore

            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass

    if ctx is None:
        for candidate in SYSTEM_CA_CANDIDATES:
            if Path(candidate).is_file():
                ctx = ssl.create_default_context(cafile=candidate)
                break

    if ctx is None:
        ctx = ssl.create_default_context()

    extra_pem = _load_macos_keychain_pem()
    if extra_pem:
        try:
            ctx.load_verify_locations(cadata=extra_pem)
        except Exception:
            pass

    _CACHED_CTX = ctx
    return ctx


def _curl_json_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Perform a strictly TLS-verified HTTPS request using OS curl (macOS Keychain trust store)."""
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError("curl tidak tersedia untuk fallback TLS.")

    cmd = [
        curl_bin,
        "--silent",
        "--show-error",
        "--max-time",
        str(timeout),
        "--write-out",
        "\n%{http_code}",
        "-X",
        method,
    ]
    for k, v in (headers or {}).items():
        cmd.extend(["-H", f"{k}: {v}"])

    input_bytes: bytes | None = None
    if json_body is not None:
        input_bytes = json.dumps(json_body).encode("utf-8")
        cmd.extend(["--data-binary", "@-"])

    cmd.append(url)
    proc = subprocess.run(cmd, input=input_bytes, capture_output=True, timeout=timeout + 5, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(f"HTTPS request gagal ({proc.returncode}): {err}")

    out = proc.stdout.decode("utf-8", errors="ignore")
    body_text, _, code_str = out.rpartition("\n")
    status = int(code_str.strip()) if code_str.strip().isdigit() else 0
    if status >= 400:
        raise RuntimeError(f"HTTP {status}: {body_text[:300]}")
    return json.loads(body_text)


def https_json_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Perform a verified HTTPS JSON request with automatic macOS curl TLS fallback."""
    req_headers = dict(headers or {})
    data_bytes: bytes | None = None
    if json_body is not None:
        data_bytes = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=build_ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        try:
            err_msg = json.loads(body).get("error", {}).get("message", body[:300])
        except Exception:
            err_msg = body[:300]
        raise RuntimeError(f"HTTP {e.code}: {err_msg}") from e
    except urllib.error.URLError as e:
        # If Python OpenSSL hits a certificate verify error (e.g. corporate CA only in macOS Keychain),
        # retry with macOS native curl (still strictly TLS-verified via Apple Keychain!).
        if isinstance(e.reason, ssl.SSLError) and platform.system() == "Darwin":
            return _curl_json_request(
                url=url,
                method=method,
                headers=req_headers,
                json_body=json_body,
                timeout=timeout,
            )
        raise RuntimeError(str(e)) from e
