"""LRspots (the N4LR DX Client) - entry point (this is what `flet run` and `flet build` start)."""

import logging

import flet as ft

from services import settings
from services.settings import data_dir
from ui.app import main

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(data_dir() / "app.log", encoding="utf-8"), logging.StreamHandler()],
    )
    if settings.MOVED:  # 0.9.24: the user's files moved from data\ to userdata\
        logging.getLogger("startup").info("moved from %s to %s: %s", data_dir().parent / settings.OLD_DIR,
                                          data_dir(), ", ".join(settings.MOVED))
    ft.run(main, assets_dir="assets")
