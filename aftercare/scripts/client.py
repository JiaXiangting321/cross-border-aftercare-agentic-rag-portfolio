"""HTTP client for the pinned Onyx API, always through the web proxy."""

import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


class OnyxClient:
    def __init__(self, register: bool = False) -> None:
        self.base = os.environ.get("AFTERCARE_URL", "http://127.0.0.1:13820")
        if urllib.parse.urlsplit(self.base).scheme not in {"http", "https"}:
            raise ValueError("AFTERCARE_URL must use HTTP or HTTPS")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(self.cookies),
        )
        email = os.environ.get("AFTERCARE_ADMIN_EMAIL", "admin_user@example.com")
        password = os.environ.get("AFTERCARE_ADMIN_PASSWORD", "TestPassword123!")
        if register:
            try:
                self.request(
                    "POST", "/auth/register", {"email": email, "password": password}
                )
            except urllib.error.HTTPError as error:
                body = error.read().decode()
                if error.code != 400 or "REGISTER_USER_ALREADY_EXISTS" not in body:
                    raise RuntimeError(
                        f"Registration failed ({error.code}): {body}"
                    ) from error
        self.request(
            "POST", "/auth/login", {"username": email, "password": password}, form=True
        )

    def request(
        self,
        method: str,
        path: str,
        payload: object = None,
        form: bool = False,
        timeout: float = 600,
    ) -> Any:
        headers = {}
        data = None
        if payload is not None:
            if form:
                data = urllib.parse.urlencode(payload).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                data = json.dumps(payload, ensure_ascii=False).encode()
                headers["Content-Type"] = "application/json"
        request = urllib.request.Request(  # noqa: S310 - HTTP(S) scheme checked above.
            self.base + "/api" + path,
            data=data,
            headers=headers,
            method=method,
        )
        with self.opener.open(request, timeout=timeout) as response:
            raw = response.read().decode()
            return json.loads(raw) if raw else None


def save_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
