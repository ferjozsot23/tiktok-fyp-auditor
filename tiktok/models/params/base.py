from typing import Self
from pydantic import BaseModel, Field


class TikTokParams(BaseModel):
    device_id: str | None = None
    device_platform: str | None = None
    device_type: str | None = None
    browser_name: str | None = None
    browser_platform: str | None = None
    browser_version: str | None = None
    browser_online: str | None = None
    os: str | None = None
    screen_height: int | None = None
    screen_width: int | None = None
    aid: str | None = None
    app_name: str | None = None
    app_language: str | None = None
    browser_language: str | None = None
    language: str | None = None
    webcast_language: str | None = None
    web_id_last_time: int | None = Field(None, serialization_alias="WebIdLastTime")
    focus_state: str | None = None
    is_fullscreen: str | None = None
    is_page_visible: str | None = None
    cookie_enabled: str | None = None
    history_len: int = 0
    from_page: str = "fyp"
    count: int = 10
    pull_type: int | None = Field(None, serialization_alias="pullType")
    item_id: str | None = Field(None, serialization_alias="itemID")
    is_non_personalized: str | None = Field(None, serialization_alias="isNonPersonalized")
    vv_count_fyp: int | None = None
    region: str | None = None
    priority_region: str | None = None
    tz_name: str | None = None
    data_collection_enabled: str | None = None
    show_about_this_ad: str | None = Field(None, serialization_alias="showAboutThisAd")
    show_ads: str | None = Field(None, serialization_alias="showAds")
    client_ab_versions: str | None = Field(None, serialization_alias="clientABVersions")
    user_is_login: str | None = None
    odin_id: str | None = Field(None, serialization_alias="odinId")
    verify_fp: str | None = None
    ms_token: str | None = Field(None, serialization_alias="msToken")
    x_bogus: str | None = Field(None, serialization_alias="X-Bogus")
    signature: str | None = Field(None, serialization_alias="_signature")
    cover_format: int | None = Field(None, serialization_alias="coverFormat")
    referer: str | None = None
    channel: str | None = None
    watch_live_last_time: str | None = Field(None, serialization_alias="watchLiveLastTime")
    app_version: str | None = None
    effect_sdk_version: str | None = None
    last_install_time: int | None = None
    is_pad: str | None = None

    @classmethod
    def default_web(cls) -> Self:
        return cls(
            aid="1988",
            app_language="en",
            app_name="tiktok_web",
            browser_language="en-US",
            browser_name="Mozilla",
            browser_online="true",
            browser_platform="MacIntel",
            browser_version="5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            channel="tiktok_web",
            cookie_enabled="true",
            count=10,
            device_id="7433893465412503072",
            device_platform="web_pc",
            focus_state="true",
            from_page="fyp",
            history_len=100,
            is_fullscreen="true",
            is_page_visible="true",
            language="en",
            os="mac",
            priority_region="",
            referer="",
            region="IT",
            screen_height=982,
            screen_width=1512,
            tz_name="Europe/Rome",
            webcast_language="en",
        )
