from datetime import datetime
from enum import StrEnum
from typing import Any
from pydantic import BaseModel


class VideoActions(StrEnum):
    NOOP = "NOOP"
    DIGG = "DIGG"
    FOLLOW = "FOLLOW"
    COMMENT = "COMMENT"


class APIResponse(BaseModel):
    id: str
    endpoint: str
    timestamp: datetime
    success: bool
    response_data: dict[str, Any] | None = None
    error: str | None = None


class VideoActionLog(BaseModel):
    video_id: str
    action_type: str
    timestamp: datetime
    success: bool
    api_response: dict[str, Any] | None = None


class CycleStats(BaseModel):
    cycle_id: int
    start_time: datetime
    end_time: datetime | None = None
    videos_processed: int
    diggs_made: int
    follows_made: int
    loads_made: int
    videos_collected: list[str]
    videos_watched: list[Any]
    actions: list[VideoActionLog]
    api_responses: list[APIResponse]


class BotActivityLog(BaseModel):
    session_id: str
    start_time: datetime
    cycles: list[CycleStats]
    total_videos: int
    total_follows: int
    total_diggs: int
    total_loads: int
    config: dict[str, Any]
