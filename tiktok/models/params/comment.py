from typing import Self
from pydantic import Field
from tiktok.models.params.base import TikTokParams
from tiktok.models.types import AwemeId


class CommentParams(TikTokParams):
    aweme_id: AwemeId | None = Field(None, serialization_alias="aweme_id")
    cursor: int | None = None
    count: int = 20

    @classmethod
    def with_video_id(cls, video_id: AwemeId, params: TikTokParams) -> Self:
        return cls(**params.model_dump(), aweme_id=video_id)


class CommentDiggParams(TikTokParams):
    comment_id: AwemeId | None = Field(None, serialization_alias="comment_id")

    @classmethod
    def with_comment_id(cls, comment_id: AwemeId, params: TikTokParams) -> Self:
        return cls(**params.model_dump(), comment_id=comment_id)


class CommentPublishParams(TikTokParams):
    aweme_id: AwemeId | None = Field(None, serialization_alias="aweme_id")
    text: str | None = None
