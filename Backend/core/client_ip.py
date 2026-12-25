"""Find the visitor's real address behind Vercel's proxy."""
import ipaddress
import os
from collections.abc import Mapping

# Vercel sets these itself. They are trusted only there: anywhere else a visitor could forge them.
VERCEL_CLIENT_HEADERS = ("x-vercel-forwarded-for", "x-real-ip")


def forwarded_client_ip(headers: Mapping[str, str]) -> str | None:
    if not (os.getenv("VERCEL") or os.getenv("VERCEL_ENV")):
        return None
    for name in VERCEL_CLIENT_HEADERS:
        candidate = headers.get(name, "").split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return None
