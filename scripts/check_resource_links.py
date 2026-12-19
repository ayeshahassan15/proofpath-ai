"""Check that every curated learning-resource URL still resolves.

Usage (from the repository root):
    backend/.venv/Scripts/python scripts/check_resource_links.py        # Windows
    backend/.venv/bin/python scripts/check_resource_links.py            # macOS / Linux
    ... --json evaluation/results/resource_links.json                    # also save a report

Sends one polite HEAD request per URL (falling back to GET when a site rejects HEAD), sequentially, with a
generic user agent. Exit code 1 if any link is broken, so it can run in a scheduled CI job.
A redirect is reported but not counted as broken; review redirects and update the catalogue by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.seed.resources import RESOURCES  # noqa: E402

HEADERS = {"User-Agent": "ProofPath-link-checker/1.0 (curated resource catalogue check)"}


def check(client: httpx.Client, url: str) -> dict:
    try:
        r = client.head(url)
        if r.status_code in (403, 405, 501) or r.status_code >= 500:
            r = client.get(url)
        final = str(r.url)
        return {"url": url, "status": r.status_code, "ok": r.status_code < 400,
                "redirected_to": final if final.rstrip("/") != url.rstrip("/") else None}
    except httpx.HTTPError as exc:
        return {"url": url, "status": None, "ok": False, "error": type(exc).__name__}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="write a JSON report to this path")
    ap.add_argument("--delay", type=float, default=0.3, help="seconds between requests")
    args = ap.parse_args()
    results = []
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=15.0) as client:
        for res in RESOURCES:
            out = check(client, res["url"])
            out["title"] = res["title"]
            results.append(out)
            mark = "OK " if out["ok"] else "BAD"
            extra = f" -> {out['redirected_to']}" if out.get("redirected_to") else ""
            print(f"{mark} {out['status'] or out.get('error')}  {res['url']}{extra}")
            time.sleep(args.delay)
    broken = [r for r in results if not r["ok"]]
    print(f"\n{len(results) - len(broken)}/{len(results)} links OK, {len(broken)} broken, "
          f"{sum(1 for r in results if r.get('redirected_to'))} redirected")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps({"checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                               "results": results}, indent=2) + "\n", encoding="utf-8")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
