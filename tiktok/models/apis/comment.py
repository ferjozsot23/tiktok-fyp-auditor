from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from tiktok.models.apis.common import Extra, LogPb


class Comment(BaseModel):
    cid: str | None = None
    text: str | None = None
    digg_count: int | None = None
    create_time: int | None = None


class CommentListResponse(BaseModel):
    comments: list[Comment] = Field(default_factory=list)
    cursor: int | None = None
    extra: Extra | None = None
    has_more: bool | None = None
    log_pb: LogPb | None = None
    status_code: int | None = None
    status_msg: str | None = None
    total: int | None = None


class CommentDiggResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    extra: Extra | None = None
    status_code: int | None = None
    status_msg: str | None = None
    log_pb: LogPb | None = None
