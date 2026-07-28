from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from pydantic import SecretStr

from ultravision.config import Settings
from ultravision.main import create_app
from ultravision.models import (
    CrossingName,
    CrossingState,
    CrossingStatus,
    StatusResponse,
)
from ultravision.source import SourceUnavailable


TOKEN = "a" * 32


class SuccessfulService:
    async def check(self) -> StatusResponse:
        return StatusResponse(
            result="complete",
            observed_at=datetime(2026, 7, 26, 21, 0, tzinfo=ZoneInfo("Europe/Athens")),
            summary_el="Ποσειδωνία: Ανοιχτή\nΊσθμια: Κλειστή",
            crossings={
                CrossingName.POSEIDONIA: CrossingStatus(
                    state=CrossingState.OPEN,
                    text_el="Η γέφυρα είναι ανοιχτή",
                ),
                CrossingName.ISTHMIA: CrossingStatus(
                    state=CrossingState.CLOSED,
                    text_el="Η γέφυρα είναι κλειστή",
                ),
            },
        )


class FailedService:
    async def check(self) -> StatusResponse:
        raise SourceUnavailable("offline")


def make_client(service: object) -> TestClient:
    settings = Settings(api_token=SecretStr(TOKEN))
    app = create_app(settings)
    app.state.status_service = service
    return TestClient(app)


def test_status_requires_bearer_token_before_service_work() -> None:
    client = make_client(SuccessfulService())

    response = client.get("/v1/status")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"


def test_returns_both_crossings_in_one_fresh_response() -> None:
    client = make_client(SuccessfulService())

    response = client.get(
        "/v1/status",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 200
    assert response.json()["crossings"]["poseidonia"]["state"] == "open"
    assert response.json()["crossings"]["isthmia"]["state"] == "closed"
    assert response.headers["cache-control"] == "no-store"


def test_returns_structured_502_when_source_is_unavailable() -> None:
    client = make_client(FailedService())

    response = client.get(
        "/v1/status",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 502
    assert response.json()["error"] == "status_unavailable"
    assert "διαθέσιμη" in response.json()["message_el"]

