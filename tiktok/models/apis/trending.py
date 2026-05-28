from pydantic import BaseModel, ConfigDict, Field
from tiktok.models.apis.common import Extra, LogPb, TikTokVideo


class TrendingResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    item_list: list[TikTokVideo] = Field(alias="itemList")
    extra: Extra
    has_more: bool = Field(alias="hasMore")
    statusCode: int
    status_code: int
    status_msg: str
    log_pb: LogPb


class SimulateWatchResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    extra: Extra | None = None
    status_code: int | None = None
    status_msg: str | None = None
    log_pb: LogPb | None = None
