from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from typing import Mapping
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from driftwatch.config import settings
from driftwatch.db.models import ApiKey, ColumnStat, Project, ReferenceProfile, User
from driftwatch.db.session import get_db
from driftwatch.services.window_profile import CategoricalRef, ColumnRef, NumericRef

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_session(db: Session = Depends(get_db)):
    """Keep the legacy dependency name while using the app's configured DB session."""
    return db


def get_owned_project(project_id: UUID, user: User, db: Session) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == user.id))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise invalid
    user = db.get(User, user_id)
    if user is None:
        raise invalid
    return user


def new_api_key() -> tuple[str, str, str]:
    plaintext = "dw_" + secrets.token_urlsafe(32)
    return plaintext, hashlib.sha256(plaintext.encode()).hexdigest(), plaintext[:11]


def get_project_id(x_api_key: str | None = Header(None), session: Session = Depends(get_session)) -> UUID:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    digest = hashlib.sha256(x_api_key.encode()).hexdigest()
    key = session.scalar(select(ApiKey).where(ApiKey.key_hash == digest, ApiKey.revoked_at.is_(None)))
    if key is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked API key")
    return key.project_id


@dataclass
class ProjectContext:
    project_id: UUID
    task: str
    window_size: str
    reference: Mapping[str, ColumnRef]
    reference_profile_id: UUID


def _context_for(project: Project, session: Session) -> ProjectContext:
    profile = session.scalar(
        select(ReferenceProfile).where(ReferenceProfile.project_id == project.id)
        .order_by(ReferenceProfile.created_at.desc(), ReferenceProfile.id.desc()).limit(1)
    )
    if profile is None:
        raise HTTPException(status_code=409, detail="Create a reference profile first")
    reference: dict[str, ColumnRef] = {}
    stats_rows = session.scalars(select(ColumnStat).where(ColumnStat.profile_id == profile.id)).all()
    for row in stats_rows:
        stats = row.stats
        if stats.get("role") != "feature":
            continue
        if stats.get("kind") == "numeric" and len(stats.get("bin_edges", [])) >= 2:
            reference[row.column_name] = NumericRef(tuple(float(v) for v in stats["bin_edges"]))
        elif stats.get("kind") == "categorical":
            reference[row.column_name] = CategoricalRef(
                tuple(str(item["value"]) for item in stats.get("categories", []))
            )
    size = project.window_size if project.window_size in {"day", "week", "batch"} else "day"
    return ProjectContext(project.id, project.task_type.value, size, reference, profile.id)


def get_project_context(
    project_id: UUID = Depends(get_project_id), session: Session = Depends(get_session)
) -> ProjectContext:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return _context_for(project, session)


def get_project_access(
    project_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ProjectContext:
    project = get_owned_project(project_id, user, session)
    return _context_for(project, session)
