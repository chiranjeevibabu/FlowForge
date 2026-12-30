from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import RefreshToken, User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UpdateWorkspaceRequest,
    UserOut,
    WorkspaceOut,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

AVATAR_COLORS = ["#6366f1", "#8b5cf6", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899"]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return f"{slug or 'workspace'}-{secrets.token_hex(3)}"


def _workspace_out(workspace: Workspace, role: str) -> WorkspaceOut:
    return WorkspaceOut(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        description=workspace.description,
        timezone=workspace.timezone,
        default_timeout_seconds=workspace.default_timeout_seconds,
        role=role,
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


def _issue_tokens(db: Session, user: User, workspace: Workspace, role: str) -> AuthResponse:
    settings = get_settings()
    access_token = create_access_token(user.id, workspace.id, {"email": user.email})
    refresh_token, expires_at = create_refresh_token(user.id, workspace.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=expires_at,
            revoked=False,
        )
    )
    db.commit()
    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserOut.model_validate(user),
        workspace=_workspace_out(workspace, role),
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    color = AVATAR_COLORS[abs(hash(email_norm)) % len(AVATAR_COLORS)]
    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        avatar_color=color,
    )
    db.add(user)
    db.flush()

    ws_name = (payload.workspace_name or f"{payload.full_name.split()[0]}'s Workspace").strip()
    workspace = Workspace(
        name=ws_name,
        slug=_slugify(ws_name),
        description="Default automation workspace",
        timezone="UTC",
        default_timeout_seconds=get_settings().default_execution_timeout_seconds,
        created_by=user.id,
    )
    db.add(workspace)
    db.flush()

    membership = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
    db.add(membership)
    db.flush()

    return _issue_tokens(db, user, workspace, "owner")


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been deactivated.")

    membership = db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No workspace assigned to this account.")
    workspace = db.query(Workspace).filter(Workspace.id == membership.workspace_id).first()
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    return _issue_tokens(db, user, workspace, membership.role)


@router.post("/refresh", response_model=AuthResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)) -> AuthResponse:
    try:
        claims = decode_token(payload.refresh_token, expected_type="refresh")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token.")

    t_hash = hash_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
    now = datetime.now(timezone.utc)
    if not stored or stored.revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked.")
    expires = stored.expires_at if stored.expires_at.tzinfo else stored.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    user = db.query(User).filter(User.id == str(claims["sub"]), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")

    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.user_id == user.id,
            WorkspaceMember.workspace_id == str(claims.get("wid", "")),
        )
        .first()
    )
    if not membership:
        membership = db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace access denied.")
    workspace = db.query(Workspace).filter(Workspace.id == membership.workspace_id).first()
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    # Rotate refresh token
    stored.revoked = True
    db.flush()
    return _issue_tokens(db, user, workspace, membership.role)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, db: Session = Depends(get_db)) -> None:
    if payload.refresh_token:
        t_hash = hash_token(payload.refresh_token)
        stored = db.query(RefreshToken).filter(RefreshToken.token_hash == t_hash).first()
        if stored:
            stored.revoked = True
            db.commit()


@router.get("/me", response_model=MeResponse)
def get_me(ctx: AuthContext = Depends(get_auth_context)) -> MeResponse:
    return MeResponse(
        user=UserOut.model_validate(ctx.user),
        workspace=_workspace_out(ctx.workspace, ctx.role),
    )


@router.put("/me", response_model=UserOut)
def update_profile(
    payload: UpdateProfileRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> UserOut:
    user = ctx.user
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.avatar_color is not None:
        user.avatar_color = payload.avatar_color.strip()
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference
    if payload.compact_sidebar is not None:
        user.compact_sidebar = payload.compact_sidebar
    if payload.email_notifications is not None:
        user.email_notifications = payload.email_notifications
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_200_OK)
def change_password(
    payload: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    ctx.user.password_hash = hash_password(payload.new_password)
    # Revoke existing refresh tokens on password change
    db.query(RefreshToken).filter(RefreshToken.user_id == ctx.user.id, RefreshToken.revoked.is_(False)).update(
        {"revoked": True}
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.put("/workspace", response_model=WorkspaceOut)
def update_workspace(
    payload: UpdateWorkspaceRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceOut:
    if ctx.role not in ("owner", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to update workspace.")
    ws = ctx.workspace
    if payload.name is not None:
        ws.name = payload.name.strip()
    if payload.description is not None:
        ws.description = payload.description.strip() or None
    if payload.timezone is not None:
        ws.timezone = payload.timezone.strip()
    if payload.default_timeout_seconds is not None:
        ws.default_timeout_seconds = payload.default_timeout_seconds
    db.commit()
    db.refresh(ws)
    return _workspace_out(ws, ctx.role)
