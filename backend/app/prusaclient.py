"""Read-only HTTP client for PrusaLink (Prusa MK4, MK3.9, Core One, MINI, MK3S).

Only GET requests: Spulenheld never controls the printer. Requests go
straight to the configured host without proxies or redirects, time out after
ten seconds and read at most 1 MiB.
"""

import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import quote

TIMEOUT = 10
LIMIT = 1024 * 1024
MAX_GRAMS = 100_000


class Unauthorized(Exception):
    """PrusaLink refused the user name, password or API key."""


@dataclass(frozen=True)
class Target:
    host: str  # host name or address, optionally with ":port"
    login: str  # empty: send the secret as X-Api-Key
    secret: str

    def __repr__(self) -> str:  # never print the secret
        return f"Target(host={self.host!r}, login={self.login!r})"


def target_of(printer) -> Target:
    """Connection target of a printer row; decrypts the stored secret."""
    return Target(
        printer.host,
        printer.login or "",
        printer.cipher().decrypt(printer.encrypted_code).decode(),
    )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener(target: Target) -> urllib.request.OpenerDirector:
    handlers: list = [urllib.request.ProxyHandler({}), NoRedirect()]
    if target.login:
        passwords = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        passwords.add_password(
            None, f"http://{target.host}/", target.login, target.secret
        )
        handlers.append(urllib.request.HTTPDigestAuthHandler(passwords))
    return urllib.request.build_opener(*handlers)


def get(target: Target, path: str) -> dict | None:
    """GET a JSON document. None for 204 (no job). Raises Unauthorized or OSError."""
    request = urllib.request.Request(
        f"http://{target.host}{path}", headers={"Accept": "application/json"}
    )
    if not target.login:
        request.add_header("X-Api-Key", target.secret)
    try:
        with opener(target).open(request, timeout=TIMEOUT) as response:
            if response.status == 204:
                return None
            body = response.read(LIMIT + 1)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise Unauthorized() from None
        raise OSError(f"HTTP {error.code}") from None
    if len(body) > LIMIT:
        raise ValueError("Response too large")
    if not body.strip():
        return None
    data = json.loads(body)
    if not isinstance(data, dict):
        raise TypeError("Unexpected response")
    return data


def text(value, limit: int = 200) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def number(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return None


def identify(target: Target) -> dict:
    """Model, firmware, name and serial for the connection test."""
    version = get(target, "/api/version") or {}
    info = get(target, "/api/v1/info") or {}
    return {
        "printer": text(version.get("printer"), 64),
        "firmware": text(version.get("firmware"), 64),
        "name": text(info.get("name"), 120),
        "serial": text(info.get("serial"), 64),
        "mmu": info.get("mmu") is True,
    }


def file_path(file) -> str:
    """Full path of the printed file from the job's file object, or ""."""
    if not isinstance(file, dict):
        return ""
    folder = text(file.get("path"), 300)
    name = text(file.get("name"), 200)
    if not name:
        return folder
    if folder.endswith("/" + name):
        return folder
    return (folder.rstrip("/") + "/" + name) if folder else "/" + name


def safe(path: str) -> bool:
    parts = path.split("/")
    return (
        path.startswith("/")
        and ".." not in parts
        and not any(ord(c) < 32 for c in path)
    )


def filaments(meta) -> list[dict]:
    """Filament type and grams of a single-tool print from PrusaSlicer metadata."""
    if not isinstance(meta, dict):
        raise TypeError("No metadata")
    grams = number(meta.get("filament used [g]"))
    if grams is None:
        tools = meta.get("filament used [g] per tool")
        values = [number(v) for v in tools] if isinstance(tools, list) else []
        if values and all(v is not None for v in values):
            grams = sum(v for v in values if v is not None)
    if grams is None or not 0 < grams <= MAX_GRAMS:
        raise ValueError("No filament usage")
    kind = text(meta.get("filament_type"), 120).split(";")[0].strip()
    return [{"type": kind, "color": "", "grams": round(grams, 2)}]


def usage(target: Target, path: str) -> list[dict]:
    """Planned filament of a file on the printer, from PrusaLink's file metadata."""
    if not path or not safe(path):
        raise ValueError("Unknown file")
    info = get(target, "/api/v1/files" + quote(path))
    if info is None:
        raise ValueError("Unknown file")
    return filaments(info.get("meta"))
