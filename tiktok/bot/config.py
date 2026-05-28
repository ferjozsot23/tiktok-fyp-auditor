from pydantic_settings import BaseSettings


class BotConfig(BaseSettings):
    """Bot configuration."""

    trending_videos_process_batch: int = 1
    trending_videos_fetch_batch: int = 1
    max_cycles: int = 22
    sleep_time: tuple[int, int] = (5, 10)
    tq_like: float = 0.14
    bq_like: float = 0.06
    follow: float = 0.015
    comments_read: int = 10
    session_sec: float = 471.6
