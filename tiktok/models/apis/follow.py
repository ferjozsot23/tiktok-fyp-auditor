from pydantic import BaseModel, ConfigDict
from tiktok.models.apis.common import Extra, LogPb


class FollowResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    extra: Extra | None = None
    follow_status: int | None = None
    status_code: int | None = None
    status_msg: str | None = None
    log_pb: LogPb | None = None
