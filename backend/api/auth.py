from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.passwords import hash_password, verify_password
from backend.db.database import get_db
from backend.db.models import Employee

router = APIRouter(
    prefix="/api/auth",
    tags=["Auth"],
)

bearer = HTTPBearer(auto_error=False)

DB = Annotated[Session, Depends(get_db)]

DUMMY_HASH = hash_password(token_urlsafe(32))


class LoginRequest(BaseModel):
    email: str
    password: SecretStr


class EmployeeResponse(BaseModel):
    id: UUID
    full_name: str
    email: str
    role: str
    department_id: UUID


def jwt_key() -> str:

    key = settings.jwt_secret_key.get_secret_value().strip()

    if len(key) < 32:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured",
        )

    return key


def unauthorized() -> HTTPException:

    return HTTPException(
        status_code=401,
        detail="Invalid credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/login")
def login(
    data: LoginRequest,
    db: DB,
    response: Response,
):

    key = jwt_key()

    email = data.email.strip().lower()

    # Retrieve employee
    employee = db.scalar(
        select(Employee).where(
            Employee.email == email
        )
    )

    # Verify password
    stored = employee.password_hash if employee else DUMMY_HASH

    valid = verify_password(
        data.password.get_secret_value(),
        stored,
    )

    if not valid or employee is None or not employee.is_active:
        raise unauthorized()

    # Generate access token
    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": str(employee.id),
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        key,
        algorithm="HS256",
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "access_token": token,
        "token_type": "bearer",
    }


def get_current_employee(
    db: DB,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
) -> Employee:

    if credentials is None:
        raise unauthorized()

    # Validate access token
    try:

        payload = jwt.decode(
            credentials.credentials,
            jwt_key(),
            algorithms=["HS256"],
            options={
                "require": ["sub", "iat", "exp"]
            },
        )

        employee_id = UUID(payload["sub"])

    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise unauthorized() from error

    # Retrieve current employee
    employee = db.get(Employee, employee_id)

    if employee is None or not employee.is_active:
        raise unauthorized()

    return employee


@router.get("/me", response_model=EmployeeResponse)
def me(
    employee: Annotated[
        Employee,
        Depends(get_current_employee),
    ],
):
    return employee


def require_roles(*roles: str):

    def check_role(
        employee: Annotated[
            Employee,
            Depends(get_current_employee),
        ],
    ) -> Employee:

        if employee.role not in roles:

            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions",
            )

        return employee

    return check_role