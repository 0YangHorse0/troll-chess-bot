"""Загрузка настроек и запуск Stockfish."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import chess.engine
import yaml

ROOT = Path(__file__).resolve().parent


def load_config(path: str | Path = ROOT / "config.yaml") -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def find_engine(setting: str) -> Path:
    if setting and setting != "auto":
        path = Path(setting)
        return path if path.is_absolute() else ROOT / path
    for p in sorted((ROOT / "engine").glob("stockfish/stockfish*")):
        if p.is_file() and p.suffix not in (".txt", ".md"):
            return p
    found = shutil.which("stockfish")
    if found:
        return Path(found)
    raise SystemExit("Stockfish не найден. Запустите: python install.py")


def open_engine(cfg: dict) -> chess.engine.SimpleEngine:
    e = cfg["engine"]
    path = find_engine(e["path"])
    engine = chess.engine.SimpleEngine.popen_uci(str(path))
    engine.configure({"Threads": e["threads"], "Hash": e["hash_mb"]})
    return engine


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("chess.engine").setLevel(logging.WARNING)
