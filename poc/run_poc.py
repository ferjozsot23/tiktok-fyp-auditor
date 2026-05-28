import asyncio
import logging

from tiktok.bot.config import BotConfig
from tiktok.bot.tiktok_bot import TikTokBot
from tiktok.config import Config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


async def main() -> None:
    config = Config()

    if not config.ms_token or not config.session_id or not config.csrf_token:
        raise ValueError("Faltan credenciales en el .env (ms_token, session_id, csrf_token)")

    bot_config = BotConfig()

    bot = TikTokBot(
        ms_token=config.ms_token,
        session_id=config.session_id,
        csrf_token=config.csrf_token,
        config=bot_config,
    )

    logging.info("Iniciando PoC — %d ciclos", bot_config.max_cycles)
    await bot.run()
    logging.info("PoC completado. Logs en scripts/search/search_children/")


if __name__ == "__main__":
    asyncio.run(main())
