from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agents.evidence_agent import MANIFESTS, analyze_repository
from app.api.deps import CurrentUser, get_current_user, require_non_demo
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ServiceUnavailableError, ValidationFailed
from app.core.rate_limit import hit
from app.core.security import decrypt_secret, encrypt_secret
from app.database.base import utcnow
from app.database.session import get_db
from app.integrations import github as gh
from app.models import GithubConnection, GithubRepository, Skill, SkillEvidence
from app.services import evidence_service
from app.services.audit import audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/github", tags=["github"])


def _conn(db: Session, user_id: uuid.UUID) -> GithubConnection:
    c = db.scalar(select(GithubConnection).where(GithubConnection.user_id == user_id))
    if c is None:
        raise NotFoundError("GitHub is not connected")
    return c


def _client(c: GithubConnection) -> gh.GitHubClient:
    token = decrypt_secret(c.access_token_encrypted)
    if not token:
        raise ValidationFailed("Stored GitHub token could not be read; please reconnect", code="github_token_invalid")
    return gh.GitHubClient(token)


def repo_dict(r: GithubRepository) -> dict:
    return {"id": str(r.id), "full_name": r.full_name, "html_url": r.html_url, "description": r.description,
            "is_private": r.is_private, "is_fork": r.is_fork, "selected": r.selected, "languages": r.languages,
            "pushed_at": r.pushed_at.isoformat() if r.pushed_at else None, "analysis_status": r.analysis_status,
            "analysis": r.analysis, "analyzed_at": r.analyzed_at.isoformat() if r.analyzed_at else None}


@router.get("/status")
def status(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(GithubConnection).where(GithubConnection.user_id == current.id))
    return {"oauth_configured": get_settings().github_configured, "connected": c is not None,
            "login": c.login if c else None, "allow_private": c.allow_private if c else False,
            "connected_at": c.connected_at.isoformat() if c else None,
            "last_synced_at": c.last_synced_at.isoformat() if c and c.last_synced_at else None}


class ConnectRequest(BaseModel):
    allow_private: bool = False


@router.post("/oauth/start")
def oauth_start(body: ConnectRequest, current: CurrentUser = Depends(require_non_demo)):
    if not get_settings().github_configured:
        raise ServiceUnavailableError("GitHub OAuth is not configured on this server (GITHUB_CLIENT_ID/SECRET). "
                                      "You can connect with a read-only personal access token instead.",
                                      code="github_not_configured")
    return {"url": gh.authorize_url(str(current.id), body.allow_private)}


class CallbackRequest(BaseModel):
    code: str = Field(min_length=4, max_length=200)
    state: str = Field(min_length=10, max_length=500)


def _store_connection(db: Session, user_id: uuid.UUID, token: str, scopes: str, allow_private: bool) -> GithubConnection:
    client = gh.GitHubClient(token)
    me = client.user()
    if not me:
        raise ValidationFailed("Could not read the GitHub account for this token")
    c = db.scalar(select(GithubConnection).where(GithubConnection.user_id == user_id))
    if c is None:
        c = GithubConnection(user_id=user_id, github_user_id=me["id"], login=me["login"], access_token_encrypted="",
                             connected_at=utcnow())
        db.add(c)
    c.github_user_id, c.login = me["id"], me["login"]
    c.access_token_encrypted = encrypt_secret(token)
    c.scopes, c.allow_private = scopes, allow_private
    audit(db, "github.connected", actor_id=user_id, target_type="github", target_id=str(me["id"]))
    db.commit()
    return c


@router.post("/oauth/callback")
def oauth_callback(body: CallbackRequest, current: CurrentUser = Depends(require_non_demo),
                   db: Session = Depends(get_db)):
    state = gh.verify_state(body.state)
    if state["u"] != str(current.id):
        raise ValidationFailed("OAuth state does not belong to this account")
    data = gh.exchange_code(body.code)
    c = _store_connection(db, current.id, data["access_token"], data.get("scope", ""), bool(state["p"]))
    return {"connected": True, "login": c.login}


class TokenConnect(BaseModel):
    token: str = Field(min_length=20, max_length=300)
    allow_private: bool = False


@router.post("/token")
def connect_with_token(body: TokenConnect, current: CurrentUser = Depends(require_non_demo),
                       db: Session = Depends(get_db)):
    """Alternative to OAuth: a fine-grained, read-only personal access token. Stored encrypted."""
    c = _store_connection(db, current.id, body.token.strip(), "token", body.allow_private)
    return {"connected": True, "login": c.login}


@router.post("/sync")
def sync_repos(current: CurrentUser = Depends(require_non_demo), db: Session = Depends(get_db)):
    c = _conn(db, current.id)
    hit(f"github:{current.id}", 10)
    repos = _client(c).repos(c.allow_private)
    existing = {r.github_repo_id: r for r in db.scalars(select(GithubRepository).where(
        GithubRepository.user_id == current.id))}
    from datetime import datetime

    for r in repos:
        if r.get("private") and not c.allow_private:
            continue
        row = existing.get(r["id"])
        if row is None:
            row = GithubRepository(user_id=current.id, github_repo_id=r["id"], full_name=r["full_name"],
                                   html_url=r["html_url"])
            db.add(row)
        row.full_name, row.html_url, row.description = r["full_name"], r["html_url"], r.get("description")
        row.is_private, row.is_fork = bool(r.get("private")), bool(r.get("fork"))
        row.languages = {"primary": r.get("language")} if r.get("language") else {}
        pushed = r.get("pushed_at")
        row.pushed_at = datetime.fromisoformat(pushed.replace("Z", "+00:00")) if pushed else None
    c.last_synced_at = utcnow()
    db.commit()
    return {"count": len(repos)}


@router.get("/repos")
def list_repos(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(GithubRepository).where(GithubRepository.user_id == current.id)
                      .order_by(GithubRepository.pushed_at.desc().nulls_last()))
    return {"items": [repo_dict(r) for r in rows]}


class SelectRequest(BaseModel):
    repo_ids: list[uuid.UUID] = Field(max_length=30)


@router.put("/repos/selection")
def select_repos(body: SelectRequest, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = set(body.repo_ids)
    for r in db.scalars(select(GithubRepository).where(GithubRepository.user_id == current.id)):
        r.selected = r.id in ids
    db.commit()
    return {"selected": len(ids)}


def run_analysis(db: Session, user_id: uuid.UUID, repo: GithubRepository, client: gh.GitHubClient, login: str) -> dict:
    full = repo.full_name
    meta = client.repo(full)
    branch = meta.get("default_branch", "main")
    languages = client.languages(full)
    readme = client.readme(full)
    paths = client.tree(full, branch)
    manifests = {p: client.file(full, p) for p in paths if p.split("/")[-1] in MANIFESTS and p.count("/") <= 1}
    commits = client.commit_count_by(full, login)
    contributors = client.contributors(full)
    report = analyze_repository(meta, languages, readme, paths, manifests, commits, contributors, login)
    repo.languages = languages
    repo.analysis = report
    repo.analysis_status = "analyzed"
    repo.analyzed_at = utcnow()
    # Replace previous evidence from this repo, then add "supporting" evidence (never "demonstrated").
    skills = {s.slug: s for s in db.scalars(select(Skill))}
    old = db.scalars(select(SkillEvidence).where(SkillEvidence.user_id == user_id,
                                                 SkillEvidence.source_type == "github_repo",
                                                 SkillEvidence.source_id == str(repo.id)))
    touched = set()
    for e in old:
        e.deleted_at = utcnow()
        touched.add(e.user_skill_id)
    # A fork with no commits by this user is not evidence of the user's own work.
    own_work = not (report["quality"]["is_fork"] and commits == 0)
    for sig in (report["skills"] if own_work else []):
        if sig["skill"] in skills:
            evidence_service.add_evidence(
                db, user_id, skills[sig["skill"]].id, source_type="github_repo",
                title=f"Repository {full}", description="; ".join(sig["reasons"]), url=repo.html_url,
                source_id=str(repo.id), details={"evidence_strength": report["evidence_strength"],
                                                 "private": repo.is_private},
            )
    from app.models import UserSkill

    for us_id in touched:
        us = db.get(UserSkill, us_id)
        if us:
            evidence_service.recompute_status(db, us)
    return report


@router.post("/repos/{repo_id}/analyze")
def analyze_repo(repo_id: uuid.UUID, current: CurrentUser = Depends(require_non_demo), db: Session = Depends(get_db)):
    c = _conn(db, current.id)
    repo = db.get(GithubRepository, repo_id)
    if repo is None or repo.user_id != current.id:
        raise NotFoundError("Repository not found")
    if repo.is_private and not c.allow_private:
        raise ValidationFailed("Private repository analysis was not authorized")
    hit(f"github:{current.id}", 10)
    report = run_analysis(db, current.id, repo, _client(c), c.login)
    db.commit()
    return {"repo": repo_dict(repo), "report": report}


@router.delete("/connection", status_code=204)
def disconnect(remove_evidence: bool = True, current: CurrentUser = Depends(get_current_user),
               db: Session = Depends(get_db)):
    c = _conn(db, current.id)
    token = decrypt_secret(c.access_token_encrypted)
    s = get_settings()
    if token and s.github_configured:  # best-effort token revocation for OAuth tokens
        try:
            import httpx

            httpx.request("DELETE", f"{s.github_api_url}/applications/{s.github_client_id}/token",
                          auth=(s.github_client_id, s.github_client_secret), json={"access_token": token}, timeout=10)
        except httpx.HTTPError:
            logger.warning("GitHub token revocation request failed; token deleted locally")
    if remove_evidence:
        from app.models import UserSkill

        evs = list(db.scalars(select(SkillEvidence).where(SkillEvidence.user_id == current.id,
                                                          SkillEvidence.source_type == "github_repo")))
        for e in evs:
            e.deleted_at = utcnow()
        db.flush()
        for us_id in {e.user_skill_id for e in evs}:
            us = db.get(UserSkill, us_id)
            if us:
                evidence_service.recompute_status(db, us)
    db.execute(delete(GithubRepository).where(GithubRepository.user_id == current.id))
    db.delete(c)
    audit(db, "github.disconnected", actor_id=current.id, target_type="github")
    db.commit()
