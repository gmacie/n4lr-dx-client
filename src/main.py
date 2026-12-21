"""LRspots (the N4LR DX Client) - entry point (this is what `flet run` and `flet build` start)."""

import logging

import flet as ft

from services.settings import data_dir
from ui.app import main

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(data_dir() / "app.log", encoding="utf-8"), logging.StreamHandler()],
    )
    ft.run(main, assets_dir="assets")
