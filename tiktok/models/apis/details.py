from pydantic import BaseModel
from tiktok.models.apis.common import Extra, LogPb, TikTokVideo


class VideoDetailsResponse(BaseModel):
    item_info: TikTokVideo | None = None
    extra: Extra | None = None
    status_code: int | None = None
    status_msg: str | None = None
    log_pb: LogPb | None = None
