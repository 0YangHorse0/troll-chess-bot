"""Однократно переводит аккаунт Lichess в BOT. ВНИМАНИЕ: это необратимо!"""

import os

import berserk
from dotenv import load_dotenv

from common import ROOT

load_dotenv(ROOT / ".env")
token = os.environ.get("LICHESS_TOKEN")
if not token:
    raise SystemExit("Нет LICHESS_TOKEN в .env")

client = berserk.Client(session=berserk.TokenSession(token))
me = client.account.get()
if me.get("title") == "BOT":
    raise SystemExit(f"{me['username']} уже BOT.")

print(f"Аккаунт: {me['username']}")
print("Аккаунт НАВСЕГДА станет ботом: играть им вручную будет нельзя.")
if input("Введите имя аккаунта для подтверждения: ").strip().lower() != me["username"].lower():
    raise SystemExit("Отменено.")
client.account.upgrade_to_bot()
print("Готово! Теперь запускайте: python bot.py")
