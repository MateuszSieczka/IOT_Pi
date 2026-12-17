import logging
import os
import sys

logger = logging.getLogger(__name__)


def launch_spotify() -> None:
    """Start the Spotify app installed on this computer."""
    if sys.platform != "win32":
        logger.warning("Starting Spotify is supported only on Windows")
        return
    try:
        os.startfile("spotify:")
    except OSError as exc:
        logger.warning("Cannot start Spotify: %s", exc)
