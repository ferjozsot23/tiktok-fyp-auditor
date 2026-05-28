from typing import Any
from pydantic import BaseModel
from tiktok.models.apis.common import Extra, LogPb, TikTokVideo, User


class SearchUser(BaseModel):
    user_info: User
    position: int | None = None


class SearchResult(BaseModel):
    type: int
    item: TikTokVideo | None = None
    user_list: list[SearchUser] | None = None
    common: dict[str, Any]


class SearchData(BaseModel):
    items: list[TikTokVideo] | None = None
    cursor: int | None = None
    has_more: bool | None = None


class SearchResponse(BaseModel):
    qc: str | None = None
    cursor: int | None = None
    has_more: bool | None = None
    extra: Extra | None = None
    log_pb: LogPb | None = None
    status_code: int | None = None
    data: SearchData | None = None
