"""Точка входа: слушает события Lichess, принимает вызовы и запускает партии."""

from __future__ import annotations

import logging
import os
import threading
import time

import berserk
import requests
from dotenv import load_dotenv

from common import ROOT, load_config, setup_logging
from game import Game

log = logging.getLogger("bot")


def decline_reason(ch: dict, cfg: dict, active: int) -> str | None:
    c = cfg["challenge"]
    if active >= c["max_games"]:
        return "later"
    if ch.get("variant", {}).get("key") not in c["variants"]:
        return "variant"
    if ch.get("speed") not in c["speeds"]:
        return "timeControl"
    if ch.get("rated") and not c["allow_rated"]:
        return "casual"
    if not ch.get("rated") and not c["allow_casual"]:
        return "rated"
    tc = ch.get("timeControl", {})
    if tc.get("type") == "clock" and tc.get("limit", 0) < c["min_initial_s"]:
        return "tooFast"
    return None


def main() -> None:
    setup_logging()
    load_dotenv(ROOT / ".env")
    token = os.environ.get("LICHESS_TOKEN")
    if not token:
        raise SystemExit("Нет LICHESS_TOKEN. Создайте файл .env (см. .env.example).")
    cfg = load_config()
    client = berserk.Client(session=berserk.TokenSession(token))
    me = client.account.get()
    if me.get("title") != "BOT":
        raise SystemExit(f"Аккаунт {me['username']} ещё не BOT. Сначала запустите upgrade_to_bot.py.")
    my_id = me["id"]
    log.info("Вошёл как %s. Жду вызовов...", me["username"])

    games: dict[str, threading.Thread] = {}

    def start_game(game_id: str) -> None:
        if game_id in games and games[game_id].is_alive():
            return
        t = threading.Thread(target=Game(client, game_id, my_id, cfg).run, name=game_id, daemon=True)
        games[game_id] = t
        t.start()

    while True:
        try:
            for event in client.bots.stream_incoming_events():
                kind = event.get("type")
                active = sum(t.is_alive() for t in games.values())
                if kind == "challenge":
                    ch = event["challenge"]
                    if ch.get("challenger", {}).get("id") == my_id:
                        continue
                    reason = decline_reason(ch, cfg, active)
                    who = ch.get("challenger", {}).get("name", "?")
                    try:
                        if reason:
                            log.info("Отклоняю вызов от %s (%s)", who, reason)
                            client.bots.decline_challenge(ch["id"], reason=reason)
                        else:
                            log.info("Принимаю вызов от %s", who)
                            client.bots.accept_challenge(ch["id"])
                    except berserk.exceptions.ResponseError as e:
                        log.warning("Ошибка ответа на вызов: %s", e)
                elif kind == "gameStart":
                    start_game(event["game"]["gameId"] if "gameId" in event["game"] else event["game"]["id"])
        except (requests.exceptions.RequestException, berserk.exceptions.ResponseError) as e:
            log.warning("Соединение потеряно (%s), переподключаюсь через 5 с", e)
            time.sleep(5)


if __name__ == "__main__":
    main()
