from typing import Self
from pydantic import BaseModel, Field
from tiktok.models.params.base import TikTokParams
from tiktok.models.types import AwemeId


class DiggParams(TikTokParams):
    aweme_id: AwemeId | None = Field(None, serialization_alias="aweme_id")

    @classmethod
    def with_video_id(cls, video_id: AwemeId, params: TikTokParams) -> Self:
        return cls(**params.model_dump(), aweme_id=video_id)
