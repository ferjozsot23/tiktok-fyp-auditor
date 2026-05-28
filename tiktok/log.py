import logging
import sys
from typing import Final

import colorlog

_LOGGER = logging.getLogger(__name__)

KNOWN_SPAMMY_LOGGERS: Final[dict[str, int]] = {
    "httpx": logging.WARNING,
    "PIL": logging.WARNING,
    "urllib3.connectionpool": logging.WARNING,
}


def _set_up_local(log_level: int) -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    handler: logging.Handler = colorlog.StreamHandler(sys.stdout)
    handler.setFormatter(
        colorlog.ColoredFormatter(
            fmt=(
                "[%(asctime)s.%(msecs)03d] "
                "%(log_color)s%(levelname)-5s %(name)-27s %(reset)s| "
                "%(message)s"
            ),
            datefmt="%H:%M:%S",
            log_colors={
                "DEBUG": "green",
                "INFO": "blue",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "bold_red",
            },
        )
    )
    root_logger.addHandler(handler)


def set_up(log_level: int = logging.INFO) -> None:
    """Set up logging."""
    _set_up_local(log_level=log_level)
    for logger_name, logger_level in KNOWN_SPAMMY_LOGGERS.items():
        logging.getLogger(logger_name).setLevel(logger_level)
