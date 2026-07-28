from __future__ import annotations

import asyncio
import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings
from .models import ErrorBody, StatusResponse
from .service import StatusService, StatusUnavailable
from .source import SourceUnavailable


bearer = HTTPBearer(auto_error=False)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    application = FastAPI(
        title="Ultravision",
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    application.state.settings = resolved_settings
    application.state.status_service = StatusService(resolved_settings)

    @application.middleware("http")
    async def prevent_caching(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        return response

    @application.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    async def authenticate(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(bearer),
        ],
    ) -> None:
        expected = resolved_settings.api_token.get_secret_value()
        valid = (
            credentials is not None
            and credentials.scheme.lower() == "bearer"
            and secrets.compare_digest(credentials.credentials, expected)
        )
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @application.get(
        "/v1/status",
        response_model=StatusResponse,
        responses={
            401: {"model": ErrorBody},
            502: {"model": ErrorBody},
        },
        dependencies=[Depends(authenticate)],
    )
    async def crossing_status(request: Request) -> StatusResponse:
        service: StatusService = request.app.state.status_service
        try:
            async with asyncio.timeout(
                resolved_settings.status_timeout_seconds
            ):
                return await service.check()
        except (SourceUnavailable, StatusUnavailable, TimeoutError):
            body = ErrorBody(
                error="status_unavailable",
                message_el=(
                    "Η κατάσταση δεν είναι διαθέσιμη — δεν ήταν δυνατή "
                    "η επικοινωνία με την πηγή ενημέρωσης."
                ),
            )
            return JSONResponse(
                status_code=status.HTTP_502_BAD_GATEWAY,
                content=body.model_dump(mode="json"),
            )

    return application


app = create_app()
