"""Administración de usuarios, roles y bitácora de auditoría (solo Administrador - RF-11)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.rbac import ROLE_ADMIN, require_roles
from app.core.security import hash_password
from app.db.models import AuditLog, Role, User
from app.db.session import get_db
from app.schemas.auth import AuditLogOut, RoleOut, UserCreate, UserOut, UserUpdate
from app.services.audit import log_audit

router = APIRouter(tags=["Administración"])


@router.get("/roles", response_model=list[RoleOut])
def list_roles(
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> list[RoleOut]:
    roles = db.scalars(select(Role).order_by(Role.id)).all()
    return [RoleOut.model_validate(r) for r in roles]


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    request: Request,
    payload: UserCreate,
    admin_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> UserOut:
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario registrado con ese correo electrónico.",
        )

    role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Rol no encontrado: {payload.role_name}",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        action="users.create",
        resource_type="user",
        resource_id=str(user.id),
        user_id=admin_user.id,
        request=request,
        metadata={"email": email, "role": role.name},
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    request: Request,
    payload: UserUpdate,
    admin_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")

    if user.id == admin_user.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes desactivar tu propia cuenta de administrador.",
            )
        if payload.role_name is not None and payload.role_name != ROLE_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes cambiar tu propio rol fuera de administrador.",
            )

    changes: dict[str, object] = {}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
        changes["full_name"] = user.full_name
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
        changes["password_changed"] = True
    if payload.is_active is not None:
        user.is_active = payload.is_active
        changes["is_active"] = payload.is_active
    if payload.role_name is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role_name))
        if role is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Rol no encontrado: {payload.role_name}",
            )
        user.role_id = role.id
        changes["role"] = role.name

    log_audit(
        db,
        action="users.update",
        resource_type="user",
        resource_id=str(user.id),
        user_id=admin_user.id,
        request=request,
        metadata=changes,
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.get("/audit-log", response_model=list[AuditLogOut])
def get_audit_log(
    limit: int = 100,
    _: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    safe_limit = max(1, min(limit, 500))
    entries = db.scalars(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(safe_limit)
    ).all()
    return [AuditLogOut.model_validate(e) for e in entries]
