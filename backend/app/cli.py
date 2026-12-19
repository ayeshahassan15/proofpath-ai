"""Management commands: python -m app.cli <command>

  seed                 load reference data (tracks, skills, templates, resources) and index resources
  seed-demo [--reset]  create the labelled demo account through the real application flows
  create-admin EMAIL   create or promote an admin (password from ADMIN_PASSWORD or an interactive prompt)
  reindex              re-embed the curated resource catalogue
  evaluate SUITE [PROVIDER ...]  run an evaluation suite and save results (baseline = rule-based)
"""

from __future__ import annotations

import getpass
import json
import os
import sys

import app.models  # noqa: F401


def main(argv: list[str]) -> int:
    from app.database.session import SessionLocal

    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    with SessionLocal() as db:
        if cmd == "seed":
            from app.seed.loader import seed_reference_data

            print(seed_reference_data(db))
            db.commit()
        elif cmd == "seed-demo":
            from app.services.demo_service import seed_demo

            user = seed_demo(db, reset="--reset" in args)
            print(f"Demo account ready: {user.email} (sign in with POST /api/v1/auth/demo when DEMO_MODE=true)")
        elif cmd == "create-admin":
            if not args:
                print("usage: create-admin EMAIL")
                return 1
            from sqlalchemy import select

            from app.core.security import validate_password_strength
            from app.models import User
            from app.services import auth_service

            from pydantic import EmailStr, TypeAdapter, ValidationError

            try:
                email = TypeAdapter(EmailStr).validate_python(args[0]).lower()
            except ValidationError:
                print("Invalid email address (it must also be accepted by the login form).")
                return 1
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password for the new admin: ")
                problems = validate_password_strength(pw)
                if problems:
                    print("Weak password: " + "; ".join(problems))
                    return 1
                user = auth_service.register(db, name="Administrator", email=email, password=pw)
            auth_service.grant_role(db, user, "admin")
            db.commit()
            print(f"{email} is an admin")
        elif cmd == "reindex":
            from app.rag.store import index_resources

            print({"indexed": index_resources(db)})
            db.commit()
        elif cmd == "evaluate":
            from app.evaluation.suites import run_suite

            suite, providers = args[0], [None if p == "baseline" else p for p in (args[1:] or ["baseline"])]
            for row in run_suite(db, suite, providers):
                print(json.dumps({"suite": row.suite, "provider": row.provider, "model": row.model,
                                  "metrics": row.metrics}, indent=2))
        else:
            print(__doc__)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
