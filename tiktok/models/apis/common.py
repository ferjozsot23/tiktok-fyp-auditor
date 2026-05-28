from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class Extra(BaseModel):
    api_debug_info: Any | None = None
    fatal_item_ids: Any | None = None
    now: int | None = None


class LogPb(BaseModel):
    impr_id: str | None = None


class Author(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str | None = None
    unique_id: str | None = Field(None, alias="uniqueId")
    nickname: str | None = None
    avatar_thumb: Any | None = Field(None, alias="avatarThumb")


class VideoPlayAddr(BaseModel):
    uri: str | None = None
    url_list: list[str] | None = None
    url_prefix: str | None = None


class Video(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    play_addr: str | None = Field(None, alias="playAddr")
    duration: int | None = None
    ratio: str | None = None


class Statistics(BaseModel):
    aweme_id: str | None = None
    comment_count: int | None = None
    digg_count: int | None = None
    play_count: int | None = None
    share_count: int | None = None


class User(BaseModel):
    id: str | None = None
    unique_id: str | None = None
    nickname: str | None = None
    sec_uid: str | None = None


class TikTokVideo(BaseModel):
    id: str
    desc: str | None = None
    author: Author | None = None
    video: Video | None = None
    statistics: Statistics | None = None
    text_extra: list[Any] | None = None

    @property
    def hashtags(self) -> list[str]:
        if not self.text_extra:
            return []
        return [
            t.get("hashtag_name", "")
            for t in self.text_extra
            if isinstance(t, dict) and t.get("hashtag_name")
        ]
