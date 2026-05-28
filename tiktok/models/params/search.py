from typing import Self
from pydantic import Field
from tiktok.models.params.base import TikTokParams


class SearchParams(TikTokParams):
    keyword: str | None = None
    offset: int | None = None
    search_id: str | None = None

    @classmethod
    def with_keyword(cls, keyword: str, params: TikTokParams) -> Self:
        return cls(**params.model_dump(), keyword=keyword)
