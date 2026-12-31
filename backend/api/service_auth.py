import re
from secrets import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

from backend.core.config import settings

n8n_header = APIKeyHeader(
    name="X-N8N-API-Key",
    scheme_name="N8nServiceKey",
    auto_error=False,
)


def require_n8n_service(
    key: Annotated[str | None, Depends(n8n_header)],
) -> None:

    expected = settings.n8n_api_key.get_secret_value()

    # Validate service configuration
    if not re.fullmatch(r"[0-9a-f]{64}", expected):

        raise HTTPException(
            status_code=503,
            detail="Service authentication is not configured",
        )

    # Validate service credentials
    if not key or not compare_digest(
        key.encode(),
        expected.encode(),
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid service credentials",
            headers={"WWW-Authenticate": "APIKey"},
        )