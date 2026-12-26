"""One-time code at sign-up. SMTP is switched on with a fake sender; no real mail or DNS is used."""

from __future__ import annotations

import re
from datetime import timedelta

import dns.resolver
import pytest
from email_validator import EmailUndeliverableError
from sqlalchemy import select, update

from app.core.config import get_settings
from app.database.base import utcnow
from app.models import AuthToken, User
from app.services import email_verification

PW = "Str0ng-Passw0rd!"
VERIFY = "/api/v1/auth/verify-email"
RESEND = "/api/v1/auth/resend-verification"
STATUS = "/api/v1/auth/email-verification"


@pytest.fixture
def mailbox(monkeypatch):
    """Email sending configured. `mailbox.sent` holds the messages; set `mailbox.ok = False` to simulate a refusal."""

    class Box:
        ok = True

        def __init__(self):
            self.sent: list[tuple[str, str, str]] = []

        def send(self, to, subject, body):
            if self.ok:
                self.sent.append((to, subject, body))
            return self.ok

        @property
        def code(self) -> str:
            return re.search(r"^(\d{6})$", self.sent[-1][2], re.M).group(1)

        @property
        def wrong(self) -> str:
            return f"{(int(self.code) + 1) % 1_000_000:06d}"

    box = Box()
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    get_settings.cache_clear()
    monkeypatch.setattr(email_verification, "send_email", box.send)
    monkeypatch.setattr("app.services.auth_service.send_email", box.send)
    monkeypatch.setattr(email_verification, "check_domain_accepts_email", lambda email: None)
    yield box
    monkeypatch.undo()
    get_settings.cache_clear()


def age_codes(db, **delta):
    """Pretend the codes were sent earlier."""
    db.execute(update(AuthToken).values(created_at=AuthToken.created_at - timedelta(**delta),
                                        expires_at=AuthToken.expires_at - timedelta(**delta)))
    db.commit()


def test_account_is_locked_until_the_code_is_entered(client, mailbox):
    user = client.register()
    assert user["email_verified"] is False and user["email_verification_required"] is True
    assert mailbox.sent[0][0] == "ada@example.com" and mailbox.code in mailbox.sent[0][1]

    for path in ("/api/v1/dashboard", "/api/v1/profile"):
        r = client.get(path)
        assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified", path
    assert client.get(STATUS).json()["code_sent"] is True

    r = client.post(VERIFY, json={"code": f"{mailbox.code[:3]} {mailbox.code[3:]}"})
    assert r.status_code == 200, r.text
    me = client.get("/api/v1/auth/me").json()
    assert me["email_verified"] is True and me["email_verification_required"] is False
    assert client.get("/api/v1/dashboard").status_code == 200


def test_code_is_stored_hashed(client, mailbox, db):
    client.register()
    row = db.scalar(select(AuthToken))
    assert len(row.token_hash) == 64 and mailbox.code not in row.token_hash


def test_digits_from_other_keyboards_are_accepted(client, mailbox):
    client.register()
    arabic = mailbox.code.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    assert client.post(VERIFY, json={"code": arabic}).status_code == 200


@pytest.mark.parametrize("bad", ["", "12345", "1234567", "abcdef", "12a3456"])
def test_malformed_code_is_not_counted(client, mailbox, db, bad):
    client.register()
    assert client.post(VERIFY, json={"code": bad}).status_code == 422
    assert db.scalar(select(AuthToken.attempts)) == 0


def test_five_wrong_codes_cancel_the_code(client, mailbox):
    client.register()
    for left in (4, 3, 2, 1):
        r = client.post(VERIFY, json={"code": mailbox.wrong})
        assert r.json()["error"]["code"] == "code_incorrect" and str(left) in r.json()["error"]["message"]
    assert client.post(VERIFY, json={"code": mailbox.wrong}).json()["error"]["code"] == "code_expired"
    # the right code no longer works either
    assert client.post(VERIFY, json={"code": mailbox.code}).json()["error"]["code"] == "code_expired"
    assert client.get("/api/v1/auth/me").json()["email_verified"] is False


def test_code_expires(client, mailbox, db):
    client.register()
    age_codes(db, minutes=11)
    assert client.post(VERIFY, json={"code": mailbox.code}).json()["error"]["code"] == "code_expired"


def test_resend_waits_replaces_the_old_code_and_is_capped(client, mailbox, db):
    client.register()
    r = client.post(RESEND)
    assert r.status_code == 429 and r.json()["error"]["code"] == "code_cooldown"
    first = mailbox.code
    age_codes(db, seconds=61)
    assert client.post(RESEND).status_code == 200
    if first != mailbox.code:
        assert client.post(VERIFY, json={"code": first}).status_code == 422
    for _ in range(3):
        age_codes(db, seconds=61)
        assert client.post(RESEND).status_code == 200
    age_codes(db, seconds=61)
    assert client.post(RESEND).json()["error"]["code"] == "code_limit"
    assert len(mailbox.sent) == 5
    assert client.post(VERIFY, json={"code": mailbox.code}).status_code == 200


def test_a_code_only_works_for_its_own_account(make_client, mailbox):
    a, b = make_client(), make_client()
    a.register()
    code_a = mailbox.code
    b.register(email="bob@example.com")
    if code_a != mailbox.code:
        assert b.post(VERIFY, json={"code": code_a}).status_code == 422
    assert make_client().post(VERIFY, json={"code": code_a}).status_code == 401


def test_failed_sending_keeps_the_account_and_allows_a_retry(client, mailbox):
    mailbox.ok = False
    client.register()
    assert client.get(STATUS).json() == {"required": True, "code_sent": False, "resend_in_seconds": 0}
    assert client.post(RESEND).json()["error"]["code"] == "email_not_sent"
    mailbox.ok = True
    assert client.post(RESEND).status_code == 200
    assert client.post(VERIFY, json={"code": mailbox.code}).status_code == 200


def test_login_sends_a_code_only_when_none_is_waiting(client, mailbox, db):
    client.register()
    login = {"email": "ada@example.com", "password": PW}
    r = client.post("/api/v1/auth/login", json=login)
    client.csrf = r.json()["csrf_token"]
    assert r.json()["user"]["email_verification_required"] is True and len(mailbox.sent) == 1
    age_codes(db, minutes=11)
    client.csrf = client.post("/api/v1/auth/login", json=login).json()["csrf_token"]
    assert len(mailbox.sent) == 2
    assert client.post(VERIFY, json={"code": mailbox.code}).status_code == 200


def test_password_reset_link_also_proves_the_inbox(client, mailbox, db):
    client.register()
    client.post("/api/v1/auth/forgot-password", json={"email": "ada@example.com"})
    token = mailbox.sent[-1][2].split("token=")[1].split()[0]
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": "N3w-Str0ng-Pass!"}).status_code == 200
    assert db.scalar(select(User)).email_verified_at is not None


def test_not_enforced_without_email_sending(client):
    user = client.register()
    assert user["email_verified"] is False and user["email_verification_required"] is False
    assert client.get("/api/v1/dashboard").status_code == 200


def test_domain_that_cannot_receive_mail_is_rejected_at_signup(client, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    get_settings.cache_clear()

    def no_such_domain(*_, **__):
        raise EmailUndeliverableError("no such domain") from dns.resolver.NXDOMAIN()

    monkeypatch.setattr(email_verification, "validate_email", no_such_domain)
    monkeypatch.setattr(email_verification, "_dns_works", lambda: True)
    r = client.post("/api/v1/auth/register", json={"name": "X", "email": "x@no-such-domain-1.com", "password": PW})
    get_settings.cache_clear()
    assert r.status_code == 422 and r.json()["error"]["code"] == "email_undeliverable"


@pytest.mark.parametrize("domain", ["mailinator.com", "MAILINATOR.com", "inbox.mailinator.com", "yopmail.com"])
def test_temporary_email_services_are_refused(client, domain):
    r = client.post("/api/v1/auth/register", json={"name": "X", "email": f"x@{domain}", "password": PW})
    assert r.status_code == 422 and r.json()["error"]["code"] == "email_disposable"


@pytest.mark.parametrize("domain", ["gmail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "yahoo.com.pk",
                                    "icloud.com", "proton.me", "some-company.com.pk"])
def test_everyday_email_services_are_allowed(domain):
    email_verification.reject_disposable(f"x@{domain}")


def test_dns_trouble_does_not_block_signup(monkeypatch):
    def broken(*_, **__):
        raise EmailUndeliverableError("lookup error") from OSError("network down")

    monkeypatch.setattr(email_verification, "_dns_works", lambda: True)
    monkeypatch.setattr(email_verification, "validate_email", broken)
    email_verification.check_domain_accepts_email("a@example.com")
    monkeypatch.setattr(email_verification, "validate_email", lambda *_, **__: (_ for _ in ()).throw(dns.resolver.NoResolverConfiguration()))
    email_verification.check_domain_accepts_email("a@example.com")


def test_resolver_that_denies_every_domain_does_not_block_signup(monkeypatch):
    def denies(*_, **__):
        raise EmailUndeliverableError("no such domain") from dns.resolver.NXDOMAIN()

    monkeypatch.setattr(email_verification, "validate_email", denies)
    monkeypatch.setattr(email_verification, "_dns_works", lambda: False)
    email_verification.check_domain_accepts_email("a@example.com")


def test_admin_created_from_the_command_line_is_verified(engine, mailbox, db, monkeypatch):
    from app.cli import main

    monkeypatch.setenv("ADMIN_PASSWORD", PW)
    assert main(["create-admin", "boss@example.com"]) == 0
    assert db.scalar(select(User)).email_verified_at <= utcnow() and mailbox.sent == []


def test_message_has_the_headers_mail_servers_expect(monkeypatch):
    from app.services import email

    sent = []

    class FakeSMTP:
        def __init__(self, *_, **__): ...
        def __enter__(self):
            return self
        def __exit__(self, *_): ...
        def starttls(self, **_): ...
        def send_message(self, msg):
            sent.append(msg)

    monkeypatch.setattr(email.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_FROM", "ProofPath AI <sender@gmail.com>")
    get_settings.cache_clear()
    ok = email.send_email("a@example.com", "Hi", "Body")
    get_settings.cache_clear()
    assert ok and sent[0]["Date"] and sent[0]["Message-ID"].endswith("@gmail.com>") and sent[0]["To"] == "a@example.com"
