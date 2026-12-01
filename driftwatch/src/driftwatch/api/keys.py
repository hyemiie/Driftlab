"""Owner-managed API keys used by prediction and label ingestion."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from driftwatch.api.deps import get_current_user, get_owned_project, new_api_key
from driftwatch.db.models import ApiKey, User
from driftwatch.db.session import get_db

router = APIRouter(prefix="/projects/{project_id}/api-keys", tags=["api-keys"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_api_key(
    project_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_owned_project(project_id, user, db)
    plaintext, digest, prefix = new_api_key()
    row = ApiKey(project_id=project.id, key_hash=digest, prefix=prefix)
    db.add(row)
    db.commit()
    db.refresh(row)
    # The raw key is shown exactly once; only its hash is stored.
    return {"id": row.id, "prefix": row.prefix, "api_key": plaintext, "created_at": row.created_at}


@router.get("")
def list_api_keys(
    project_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_owned_project(project_id, user, db)
    rows = db.scalars(
        select(ApiKey).where(ApiKey.project_id == project.id).order_by(ApiKey.created_at.desc())
    ).all()
    return {"api_keys": [
        {"id": row.id, "prefix": row.prefix, "created_at": row.created_at,
         "revoked_at": row.revoked_at}
        for row in rows
    ]}


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    project_id: UUID,
    key_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_owned_project(project_id, user, db)
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.project_id == project.id))
    if row is None:
        raise HTTPException(status_code=404, detail="API key not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return None
