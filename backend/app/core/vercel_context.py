"""Pass each request's headers to the Vercel SDK so it can use the project's OIDC token
(x-vercel-oidc-token) for Vercel Sandbox and Blob. Only installed when running on Vercel."""

from __future__ import annotations


class VercelHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from vercel.headers import headers_from_asgi_scope, set_headers

            set_headers(headers_from_asgi_scope(scope))
        await self.app(scope, receive, send)
