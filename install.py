"""Установка в одну команду: python install.py

Работает на Windows, macOS и Linux. Использует только стандартную библиотеку Python:
1) создаёт виртуальное окружение .venv и ставит зависимости;
2) скачивает Stockfish 19 для вашей системы в папку engine/;
3) создаёт .env из .env.example (для игры на Lichess).
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE_DIR = ROOT / "engine"
SF_URL = "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"


def venv_python() -> Path:
    if sys.platform == "win32":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def stockfish_asset() -> str:
    machine = platform.machine().lower()
    arm = machine in ("arm64", "aarch64")
    if sys.platform == "win32":
        return "stockfish-windows-arm64-universal.zip" if arm else "stockfish-windows-x86-64-universal.zip"
    if sys.platform == "darwin":
        return "stockfish-macos-universal.tar.gz"
    if sys.platform.startswith("linux"):
        return "stockfish-linux-arm64-universal.tar.gz" if arm else "stockfish-linux-x86-64-universal.tar.gz"
    raise SystemExit(f"Неизвестная система {sys.platform}. Скачайте Stockfish вручную: https://stockfishchess.org/download/")


def step(text: str) -> None:
    print(f"\n==> {text}")


def install_python_deps() -> None:
    step("Создаю виртуальное окружение .venv")
    if not venv_python().exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    step("Ставлю зависимости (python-chess, berserk, ...)")
    subprocess.check_call([str(venv_python()), "-m", "pip", "install", "-q", "--upgrade", "pip"])
    subprocess.check_call([str(venv_python()), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")])


def install_engine() -> None:
    existing = [p for p in ENGINE_DIR.glob("stockfish/stockfish*") if p.is_file() and p.suffix not in (".txt", ".md")]
    if existing:
        step(f"Stockfish уже есть: {existing[0].relative_to(ROOT)}")
        return
    asset = stockfish_asset()
    step(f"Скачиваю Stockfish 19 ({asset})")
    ENGINE_DIR.mkdir(exist_ok=True)
    archive = ENGINE_DIR / asset
    urllib.request.urlretrieve(SF_URL + asset, archive)
    if asset.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(ENGINE_DIR)
    else:
        with tarfile.open(archive) as t:
            if hasattr(tarfile, "data_filter"):
                t.extractall(ENGINE_DIR, filter="data")
            else:
                t.extractall(ENGINE_DIR)
    archive.unlink()
    for p in ENGINE_DIR.glob("stockfish/stockfish*"):
        if p.is_file() and sys.platform != "win32":
            p.chmod(0o755)
    print("    готово")


def create_env() -> None:
    env = ROOT / ".env"
    if not env.exists():
        shutil.copy(ROOT / ".env.example", env)
        step("Создал .env — впишите туда токен Lichess, если хотите запускать бота онлайн")


def main() -> None:
    if sys.version_info < (3, 10):
        raise SystemExit("Нужен Python 3.10 или новее: https://www.python.org/downloads/")
    install_python_deps()
    install_engine()
    create_env()
    win = sys.platform == "win32"
    print("\n✅ Установка завершена!\n")
    print("Сыграть с ботом прямо здесь, без Lichess:")
    print("    play.bat" if win else "    ./play.sh")
    print("Запустить бота на Lichess (нужен токен в .env, см. README):")
    print("    bot.bat" if win else "    ./bot.sh")


if __name__ == "__main__":
    main()
