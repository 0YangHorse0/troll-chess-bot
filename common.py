"""Загрузка настроек и запуск Stockfish."""

from __future__ import annotations

import logging
from pathlib import Path

import chess.engine
import yaml

ROOT = Path(__file__).resolve().parent


def load_config(path: str | Path = ROOT / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def open_engine(cfg: dict) -> chess.engine.SimpleEngine:
    e = cfg["engine"]
    path = Path(e["path"])
    if not path.is_absolute():
        path = ROOT / path
    engine = chess.engine.SimpleEngine.popen_uci(str(path))
    engine.configure({"Threads": e["threads"], "Hash": e["hash_mb"]})
    return engine


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("chess.engine").setLevel(logging.WARNING)
