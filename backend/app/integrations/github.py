"""GitHub REST API client (OAuth App flow or user-supplied fine-grained token). Read-only usage.

Repository code is never executed. Rate limits are respected via X-RateLimit-Remaining.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError, ValidationFailed

OAUTH_AUTHORIZE = "https://github.com/login/oauth/authorize"
OAUTH_TOKEN = "https://github.com/login/oauth/access_token"


class GitHubRateLimited(ServiceUnavailableError):
    code = "github_rate_limited"


def sign_state(user_id: str, allow_private: bool) -> str:
    payload = json.dumps({"u": user_id, "p": allow_private, "t": int(time.time())}, separators=(",", ":"))
    sig = hmac.new(get_settings().secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=") + "." + sig


def verify_state(state: str, max_age: int = 600) -> dict:
    try:
        b64, sig = state.rsplit(".", 1)
        payload = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
    except Exception as exc:
        raise ValidationFailed("Invalid OAuth state") from exc
    expected = hmac.new(get_settings().secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, expected):
        raise ValidationFailed("Invalid OAuth state")
    data = json.loads(payload)
    if time.time() - data["t"] > max_age:
        raise ValidationFailed("OAuth state expired — please try connecting again")
    return data


def authorize_url(user_id: str, allow_private: bool) -> str:
    s = get_settings()
    scope = "read:user repo" if allow_private else "read:user public_repo"
    return OAUTH_AUTHORIZE + "?" + urlencode({
        "client_id": s.github_client_id, "redirect_uri": f"{s.frontend_url}/app/github/callback",
        "scope": scope, "state": sign_state(user_id, allow_private), "allow_signup": "false",
    })


def exchange_code(code: str) -> dict:
    s = get_settings()
    r = httpx.post(OAUTH_TOKEN, headers={"Accept": "application/json"}, timeout=15, data={
        "client_id": s.github_client_id, "client_secret": s.github_client_secret, "code": code,
        "redirect_uri": f"{s.frontend_url}/app/github/callback",
    })
    data = r.json()
    if "access_token" not in data:
        raise ValidationFailed(f"GitHub authorization failed: {data.get('error_description', 'unknown error')}")
    return data


# Tests set this to an httpx.MockTransport; production leaves it None (real network).
TRANSPORT: httpx.BaseTransport | None = None


class GitHubClient:
    def __init__(self, token: str, http: httpx.Client | None = None):
        self.http = http or httpx.Client(base_url=get_settings().github_api_url, timeout=15, transport=TRANSPORT)
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ProofPath-AI"}
        self.remaining: int | None = None

    def _get(self, path: str, params: dict | None = None, raw: bool = False) -> Any:
        if self.remaining is not None and self.remaining < 5:
            raise GitHubRateLimited("GitHub API rate limit nearly exhausted; please try again later.")
        r = self.http.get(path, params=params, headers=self.headers)
        rem = r.headers.get("x-ratelimit-remaining")
        if rem is not None:
            self.remaining = int(rem)
        if r.status_code == 403 and self.remaining == 0:
            raise GitHubRateLimited("GitHub API rate limit reached; please try again later.")
        if r.status_code == 404:
            return None
        if r.status_code == 401:
            raise ValidationFailed("GitHub token is invalid or was revoked", code="github_token_invalid")
        r.raise_for_status()
        return r.text if raw else r.json()

    def user(self) -> dict:
        return self._get("/user")

    def repos(self, include_private: bool) -> list[dict]:
        out: list[dict] = []
        for page in range(1, 6):
            batch = self._get("/user/repos", {"per_page": 100, "page": page, "sort": "pushed",
                                              "visibility": "all" if include_private else "public",
                                              "affiliation": "owner,collaborator"}) or []
            out.extend(batch)
            if len(batch) < 100:
                break
        return out

    def repo(self, full_name: str) -> dict:
        return self._get(f"/repos/{full_name}") or {}

    def languages(self, full_name: str) -> dict:
        return self._get(f"/repos/{full_name}/languages") or {}

    def readme(self, full_name: str) -> str:
        data = self._get(f"/repos/{full_name}/readme")
        if not data or "content" not in data:
            return ""
        try:
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")[:20_000]
        except Exception:
            return ""

    def tree(self, full_name: str, branch: str) -> list[str]:
        data = self._get(f"/repos/{full_name}/git/trees/{branch}", {"recursive": "1"})
        if not data:
            return []
        return [t["path"] for t in data.get("tree", []) if t.get("type") == "blob"][:5000]

    def file(self, full_name: str, path: str) -> str:
        data = self._get(f"/repos/{full_name}/contents/{path}")
        if not data or isinstance(data, list) or "content" not in data or data.get("size", 0) > 200_000:
            return ""
        try:
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        except Exception:
            return ""

    def commit_count_by(self, full_name: str, login: str) -> int:
        data = self._get(f"/repos/{full_name}/commits", {"author": login, "per_page": 100}) or []
        return len(data)

    def contributors(self, full_name: str) -> list[dict]:
        return self._get(f"/repos/{full_name}/contributors", {"per_page": 30}) or []
