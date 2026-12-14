"""Read-only Bambu Cloud client: login, token renewal and device listing.

The Bambu Cloud API is not documented publicly. Endpoints follow the ones used
by established open-source integrations; hosts can be overridden through
BAMBU_API_URL and BAMBU_MQTT_HOST. Passwords and login codes are passed through
once and never stored or logged.
"""

import base64
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

REGIONS = ("eu", "us", "cn")
API = {
    "eu": "https://api.bambulab.com",
    "us": "https://api.bambulab.com",
    "cn": "https://api.bambulab.cn",
}
BROKER = {
    "eu": "us.mqtt.bambulab.com",
    "us": "us.mqtt.bambulab.com",
    "cn": "cn.mqtt.bambulab.com",
}
USER_AGENT = "Spulenheld/1.0 (read-only filament manager)"
TIMEOUT = 15
MAX_BODY = 1_000_000
DEFAULT_LIFETIME = 90 * 24 * 3600
BLOCK_SECONDS = 15 * 60
MAX_BLOCK_SECONDS = 6 * 3600


class CloudError(Exception):
    """kind: code | tfa | credentials | expired | blocked | error."""

    def __init__(self, kind: str, retry_after: float | None = None):
        super().__init__(kind)
        self.kind = kind
        self.retry_after = retry_after


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str
    expires: float


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward the bearer token to another location."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect)


def urlopen(request: urllib.request.Request, timeout: float):
    return opener.open(request, timeout=timeout)


def api_url(region: str) -> str:
    return os.getenv("BAMBU_API_URL") or API[region]


def broker(region: str) -> str:
    return os.getenv("BAMBU_MQTT_HOST") or BROKER[region]


def retry_after(error: urllib.error.HTTPError) -> float:
    value = error.headers.get("Retry-After", "") if error.headers else ""
    try:
        seconds = float(value)
    except ValueError:
        seconds = BLOCK_SECONDS
    return min(MAX_BLOCK_SECONDS, max(60.0, seconds))


def call(region: str, path: str, body: dict | None = None, token: str = "") -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(
        api_url(region) + path,
        data=data,
        headers=headers,
        method="POST" if body is not None else "GET",
    )
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BODY + 1)
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise CloudError("blocked", retry_after(error)) from None
        if error.code == 401:
            raise CloudError("expired") from None
        if error.code == 400:
            raise CloudError("credentials") from None
        raise CloudError("error") from None
    except (OSError, ValueError):
        raise CloudError("error") from None
    if len(raw) > MAX_BODY:
        raise CloudError("error")
    try:
        result = json.loads(raw or b"{}")
    except ValueError:
        raise CloudError("error") from None
    if not isinstance(result, dict):
        raise CloudError("error")
    return result


def tokens(result: dict) -> Tokens:
    access = result.get("accessToken")
    if not isinstance(access, str) or not access:
        raise CloudError("credentials")
    refresh = result.get("refreshToken")
    try:
        lifetime = float(result.get("expiresIn") or DEFAULT_LIFETIME)
    except (TypeError, ValueError):
        lifetime = DEFAULT_LIFETIME
    return Tokens(
        access, refresh if isinstance(refresh, str) else "", time.time() + lifetime
    )


def login(region: str, email: str, password: str = "", code: str = "") -> Tokens:
    """Log in with password, or finish a login with the emailed code.

    Raises CloudError("code") after Bambu sent a verification code by email.
    """
    path = "/v1/user-service/user/login"
    if code:
        return tokens(call(region, path, {"account": email, "code": code}))
    result = call(region, path, {"account": email, "password": password})
    kind = result.get("loginType")
    if kind == "verifyCode":
        call(
            region,
            "/v1/user-service/user/sendemail/code",
            {"email": email, "type": "codeLogin"},
        )
        raise CloudError("code")
    if kind == "tfa":
        raise CloudError("tfa")
    return tokens(result)


def renew(region: str, refresh: str) -> Tokens:
    if not refresh:
        raise CloudError("expired")
    result = call(
        region, "/v1/user-service/user/refreshtoken", {"refreshToken": refresh}
    )
    renewed = tokens(result)
    return Tokens(renewed.access, renewed.refresh or refresh, renewed.expires)


def claims(token: str) -> dict:
    """Read JWT claims without verification; only used to find the user id."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def mqtt_user(region: str, token: str) -> str:
    data = claims(token)
    for key in ("username", "preferred_username"):
        value = str(data.get(key) or "")
        if value.startswith("u_"):
            return value
    uid = call(region, "/v1/design-user-service/my/preference", token=token).get("uid")
    if not uid:
        raise CloudError("error")
    return f"u_{uid}"


def devices(region: str, token: str) -> list[dict]:
    result = call(region, "/v1/iot-service/api/user/bind", token=token)
    found = []
    for item in result.get("devices") or []:
        if not isinstance(item, dict) or not item.get("dev_id"):
            continue
        found.append(
            {
                "serial": str(item["dev_id"])[:64],
                "name": str(item.get("name") or item["dev_id"])[:120],
                "model": str(
                    item.get("dev_product_name") or item.get("dev_model_name") or ""
                )[:120],
                "online": bool(item.get("online")),
            }
        )
    return found
