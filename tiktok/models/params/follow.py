from typing import Self
from pydantic import Field
from tiktok.models.params.base import TikTokParams


class FollowParams(TikTokParams):
    user_id: str | None = Field(None, serialization_alias="user_id")

    @classmethod
    def with_user_id(cls, user_id: str, params: TikTokParams) -> Self:
        return cls(**params.model_dump(), user_id=user_id)
