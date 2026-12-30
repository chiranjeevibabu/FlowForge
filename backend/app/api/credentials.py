from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.core.encryption import build_masked_preview, encrypt_secret_payload
from app.models.credential import Credential
from app.schemas.common import CredentialCreateRequest, CredentialOut, CredentialUpdateRequest

router = APIRouter(prefix="/credentials", tags=["Credentials"])


def _get_workspace_credential(db: Session, workspace_id: str, credential_id: str) -> Credential:
    cred = (
        db.query(Credential)
        .filter(Credential.id == credential_id, Credential.workspace_id == workspace_id)
        .first()
    )
    if not cred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.")
    return cred


@router.get("", response_model=List[CredentialOut])
def list_credentials(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> List[CredentialOut]:
    items = (
        db.query(Credential)
        .filter(Credential.workspace_id == ctx.workspace.id)
        .order_by(Credential.updated_at.desc())
        .all()
    )
    return [CredentialOut.model_validate(c) for c in items]


@router.post("", response_model=CredentialOut, status_code=status.HTTP_201_CREATED)
def create_credential(
    payload: CredentialCreateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> CredentialOut:
    name = payload.name.strip()
    existing = (
        db.query(Credential)
        .filter(Credential.workspace_id == ctx.workspace.id, Credential.name == name)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A credential named '{name}' already exists in this workspace.",
        )

    encrypted = encrypt_secret_payload(payload.data)
    preview = build_masked_preview(payload.credential_type, payload.data)
    cred = Credential(
        workspace_id=ctx.workspace.id,
        name=name,
        credential_type=payload.credential_type,
        description=payload.description.strip() if payload.description else None,
        encrypted_payload=encrypted,
        masked_preview=preview,
        created_by=ctx.user.id,
    )
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return CredentialOut.model_validate(cred)


@router.put("/{credential_id}", response_model=CredentialOut)
def update_credential(
    credential_id: str,
    payload: CredentialUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> CredentialOut:
    cred = _get_workspace_credential(db, ctx.workspace.id, credential_id)

    if payload.name is not None:
        new_name = payload.name.strip()
        if new_name != cred.name:
            dup = (
                db.query(Credential)
                .filter(
                    Credential.workspace_id == ctx.workspace.id,
                    Credential.name == new_name,
                    Credential.id != cred.id,
                )
                .first()
            )
            if dup:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"A credential named '{new_name}' already exists.",
                )
            cred.name = new_name

    if payload.description is not None:
        cred.description = payload.description.strip() or None

    if payload.data is not None and len(payload.data) > 0:
        cred.encrypted_payload = encrypt_secret_payload(payload.data)
        cred.masked_preview = build_masked_preview(cred.credential_type, payload.data)

    db.commit()
    db.refresh(cred)
    return CredentialOut.model_validate(cred)


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(
    credential_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> None:
    cred = _get_workspace_credential(db, ctx.workspace.id, credential_id)
    db.delete(cred)
    db.commit()
