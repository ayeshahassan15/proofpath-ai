# Security

This page describes the security controls that exist in the code, how they were checked, and what is still missing.
It is not a certification or a compliance statement; no GDPR or other legal compliance assessment has been done.

## Controls in place

**Authentication and sessions**
- Passwords are hashed with Argon2 (`argon2-cffi`); weak passwords are rejected at registration.
- Sessions are opaque random tokens in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` outside development). Only a
  hash of the token is stored. Users can list and revoke sessions; password change and reset revoke other sessions.
- CSRF: double-submit cookie (`pp_csrf`) checked against the `X-CSRF-Token` header on every unsafe request.
- Role-based access control (learner, reviewer, admin) is enforced in the API, not only in the UI. Admin actions are
  written to an audit log.
- Rate limits per IP: authentication 10/min, AI endpoints 30/min (Redis when configured, in-process otherwise).

**Data handling**
- API keys for OpenAI, Anthropic, Gemini and GitHub live only in backend environment variables. The frontend has no
  `NEXT_PUBLIC_*` secrets and calls the backend through a same-origin proxy.
- GitHub access tokens are encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`).
- Uploads: PDF, DOCX or TXT only, checked by content, 10 MB limit, stored outside the web root, owner-only access.
- Logs do not include passwords, tokens, resume text or assessment answers.
- Users can export all their data as JSON and delete their account (files and personal records are removed).
- Career passports are private by default. Share links are random, revocable and stored hashed; the public view hides
  e-mail and private repositories.
- Link previews (LinkedIn, WhatsApp) of a public passport contain only the name, headline, target role and proven
  skills that are not hidden. Share links and passports that are not public get a preview without personal details.
  Social apps keep their own copy of a preview, so an old post can still show it after a passport is made private.

**Untrusted content and AI**
- Resume text, repository content, retrieved documents and learner answers are treated as untrusted data and kept in
  delimited blocks in prompts. A prompt-injection resume is part of the evaluation set (resisted 1/1).
- LLM output is parsed into strict schemas and verified: extracted skills must cite source lines, scores are clamped,
  feedback cannot contradict the deterministic result, and learning resources must come from the curated catalogue
  (no invented URLs).
- An LLM cannot change skill status or other critical records directly; all changes go through application services
  with ownership checks. AI-generated text is always labelled.

**Code execution**
- Learner code never runs in the API process. It runs in the separate sandbox service, after a static check for
  banned imports and dangerous builtins, with time and memory limits. SQL runs read-only against an in-memory SQLite
  copy of the challenge data.
- Repository analysis reads files through the GitHub API and never executes repository code.
- The sandbox's container image (Phase 9) adds a non-root user, no network, a read-only filesystem and dropped
  capabilities. **Without that image (local development on Windows), the sandbox only has process-level limits and
  is not a security boundary.** `/health` reports `isolated: false` in that case.
- On an all-Vercel deployment, learner code runs in Vercel Sandbox instead: a fresh Firecracker microVM per run,
  network policy `deny-all` (no outbound traffic or DNS), a session time limit and a per-command kill timer; the
  microVM is destroyed afterwards. Uploads go to a private Vercel Blob store (no public URLs). The cron endpoint
  `/api/internal/jobs/run` returns 404 unless `CRON_SECRET` is set and 401 without the matching bearer token.

**Skill test integrity**
- Each attempt has a time limit (1.5 × the estimate, at least 3 minutes) that the server enforces; answers more than
  30 seconds late are refused. The question is not sent to the browser before the clock starts.
- Options, quiz questions and quiz options are in a different order for every attempt.
- The same question can be retaken 1 hour after the first try and 24 hours after each later one. Attempts that ran
  out of time count as tries. The shared demo account has no wait.
- The full answer is only shown after a pass. The number of tries is part of the passport data.
- Not covered: tests are not supervised, so outside help cannot be detected.

**HTTP**
- Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
  strict-origin-when-cross-origin`, `Permissions-Policy` (camera and geolocation off, microphone same-origin for voice
  input). Errors use one JSON envelope without stack traces.

## How this was checked (2026-12-20)

- Backend test suite (59 tests) covers auth, CSRF, RBAC, ownership checks, share-link revocation, hidden challenge
  answers, sandbox rejection of unsafe code, and data export and deletion.
- Grading evaluation: a `DROP TABLE` query, an `os.system` call and an infinite loop were all rejected (3/3).
- Dependency audit: `npm audit --omit=dev` found 0 vulnerabilities; `pip-audit` found no known vulnerabilities in the
  installed backend packages.
- Code search: no secrets in the repository, no `eval`/`exec`/`subprocess` in the API, and the only
  `dangerouslySetInnerHTML` is the static theme/language boot script.

## Known gaps

- No Content-Security-Policy yet (the inline boot script needs a nonce or hash first).
- No multi-factor authentication.
- Without SMTP settings, new accounts are **not** asked to verify their e-mail, and password-reset e-mails are not sent.
  Configure `SMTP_*` before launch; `/api/health/ready` shows `"email": "configured"` once it is active.
- In-process rate limiting does not work across several instances; configure `REDIS_URL` in production.
- No external penetration test has been done.
- The hardened sandbox container has not been run on this machine (no Docker); it must be tested on the deployment
  host before real users submit code.

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository instead of a public issue.
