"""Control de acceso basado en roles (RBAC) según matriz RF-11."""

from __future__ import annotations

import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.models import Parcel, User
from app.db.session import get_db

ROLE_ADMIN = "admin"
ROLE_TECNICO = "tecnico"
ROLE_ANALISTA = "analista"
ROLE_PRODUCTOR = "productor"
ROLE_CONSULTA = "consulta"

ALL_ROLES = (ROLE_ADMIN, ROLE_TECNICO, ROLE_ANALISTA, ROLE_PRODUCTOR, ROLE_CONSULTA)

ROLE_DEFINITIONS: dict[str, dict[str, object]] = {
    ROLE_ADMIN: {
        "display_name": "Administrador",
        "description": "Control total de usuarios, configuración, parcelas y simulaciones.",
        "permissions": {
            "manage_users": True,
            "crud_parcels": True,
            "register_ag_rain": True,
            "process_dem_simulate": True,
            "view_own_results": True,
            "view_readonly_maps": True,
        },
    },
    ROLE_TECNICO: {
        "display_name": "Técnico agrícola",
        "description": "Gestiona parcelas, puntos topográficos, suelos, cultivos y lluvias.",
        "permissions": {
            "manage_users": False,
            "crud_parcels": True,
            "register_ag_rain": True,
            "process_dem_simulate": False,
            "view_own_results": True,
            "view_readonly_maps": True,
        },
    },
    ROLE_ANALISTA: {
        "display_name": "Analista hidrológico",
        "description": "Procesa DEMs, ejecuta simulaciones de escurrimiento y analiza riesgos.",
        "permissions": {
            "manage_users": False,
            "crud_parcels": False,
            "register_ag_rain": False,
            "process_dem_simulate": True,
            "view_own_results": True,
            "view_readonly_maps": True,
        },
    },
    ROLE_PRODUCTOR: {
        "display_name": "Productor agrícola",
        "description": "Consulta sus parcelas, alertas simplificadas y reportes.",
        "permissions": {
            "manage_users": False,
            "crud_parcels": False,
            "register_ag_rain": False,
            "process_dem_simulate": False,
            "view_own_results": True,
            "view_readonly_maps": True,
        },
    },
    ROLE_CONSULTA: {
        "display_name": "Usuario de consulta",
        "description": "Acceso de solo lectura a mapas y reportes.",
        "permissions": {
            "manage_users": False,
            "crud_parcels": False,
            "register_ag_rain": False,
            "process_dem_simulate": False,
            "view_own_results": False,
            "view_readonly_maps": True,
        },
    },
}

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere autenticación con token Bearer.",
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acceso inválido o expirado.",
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo o inexistente.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependencia FastAPI que valida que el usuario pertenezca a los roles permitidos."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Permiso denegado para el rol '{current_user.role.display_name}'. "
                    f"Se requiere uno de: {', '.join(allowed_roles)}."
                ),
            )
        return current_user

    return _checker


def assert_can_view_parcel(user: User, parcel: Parcel) -> None:
    """El productor solo puede consultar las parcelas que le pertenecen."""
    if user.role.name == ROLE_PRODUCTOR and parcel.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para acceder a esta parcela.",
        )
