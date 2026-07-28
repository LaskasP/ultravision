from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CrossingName(StrEnum):
    POSEIDONIA = "poseidonia"
    ISTHMIA = "isthmia"


class CrossingState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"


class ClosureWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: datetime
    ends_at: datetime


class NoticeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text_el: str
    confidence: float = Field(ge=0, le=100)


class CrossingStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: CrossingState
    closure_window: ClosureWindow | None = None
    text_el: str
    confidence: float | None = Field(default=None, ge=0, le=100)
    notices: list[NoticeResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class StatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["complete", "partial"]
    observed_at: datetime
    summary_el: str
    crossings: dict[CrossingName, CrossingStatus]


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str
    message_el: str

