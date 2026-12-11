"""Одна партия на Lichess: поток состояния → выбор хода → ход + подколка."""

from __future__ import annotations

import datetime as dt
import logging
import random
import time

import berserk
import chess

from brain import GameMemory, TrollBrain
from clock import extra_delay, think_budget
from common import open_engine
from taunts import Taunter

log = logging.getLogger("game")


def to_seconds(value) -> float | None:
    """berserk отдаёт время то числом миллисекунд, то datetime/timedelta."""
    if value is None:
        return None
    if isinstance(value, dt.timedelta):
        return value.total_seconds()
    if isinstance(value, dt.datetime):
        epoch = dt.datetime(1970, 1, 1, tzinfo=value.tzinfo)
        return (value - epoch).total_seconds()
    return float(value) / 1000


class Game:
    def __init__(self, client: berserk.Client, game_id: str, my_id: str, cfg: dict):
        self.client = client
        self.game_id = game_id
        self.my_id = my_id.lower()
        self.cfg = cfg
        self.rng = random.Random()
        self.mem = GameMemory()
        self.taunter = Taunter(cfg, self.rng)
        self.color: chess.Color = chess.WHITE
        self.initial_fen = chess.STARTING_FEN

    def chat(self, text: str | None) -> None:
        if not text:
            return
        try:
            self.client.bots.post_message(self.game_id, text)
        except berserk.exceptions.ResponseError as e:
            log.warning("chat failed: %s", e)

    def run(self) -> None:
        engine = open_engine(self.cfg)
        brain = TrollBrain(engine, self.cfg, self.rng)
        try:
            for event in self.client.bots.stream_game_state(self.game_id):
                kind = event.get("type")
                if kind == "gameFull":
                    self.color = chess.WHITE if event["white"].get("id", "").lower() == self.my_id else chess.BLACK
                    fen = event.get("initialFen", "startpos")
                    self.initial_fen = chess.STARTING_FEN if fen == "startpos" else fen
                    log.info("%s: играю %s", self.game_id, "белыми" if self.color else "чёрными")
                    if not event["state"]["moves"]:
                        self.chat(self.taunter.say("game_start"))
                    if self.handle_state(brain, event["state"]):
                        break
                elif kind == "gameState":
                    if self.handle_state(brain, event):
                        break
        finally:
            engine.quit()
            log.info("%s: статистика издёвок %s", self.game_id, self.mem.stats)

    def handle_state(self, brain: TrollBrain, state: dict) -> bool:
        """Возвращает True, когда партия закончилась."""
        status = state.get("status", "started")
        if status not in ("created", "started"):
            self.on_finish(state)
            return True

        board = chess.Board(self.initial_fen)
        for uci in state["moves"].split():
            board.push_uci(uci)
        if board.turn != self.color or board.is_game_over():
            return False

        mine, theirs = ("wtime", "btime") if self.color == chess.WHITE else ("btime", "wtime")
        inc = to_seconds(state.get("winc" if self.color == chess.WHITE else "binc")) or 0.0
        my_time, opp_time = to_seconds(state.get(mine)), to_seconds(state.get(theirs))

        started = time.monotonic()
        decision = brain.choose(board, self.mem, think_budget(self.cfg, my_time, inc), opp_time)
        delay = extra_delay(self.cfg, decision, my_time, opp_time, self.rng)
        if delay > 0:
            log.info("%s: тяну время %.1f с", self.game_id, delay)
            time.sleep(delay)

        try:
            self.client.bots.make_move(self.game_id, decision.move.uci())
        except berserk.exceptions.ResponseError as e:
            log.warning("move failed: %s", e)
            return False
        log.info(
            "%s: %s [%s] оценка %+d (лучшая %+d) %s за %.1f с",
            self.game_id, board.san(decision.move), decision.mode, decision.score,
            decision.best_score, sorted(decision.tags), time.monotonic() - started,
        )
        self.chat(self.taunter.for_tags(decision.tags, board.ply()))
        return False

    def on_finish(self, state: dict) -> None:
        winner = state.get("winner")
        status = state.get("status")
        if winner is None:
            event = "draw"
        elif (winner == "white") == (self.color == chess.WHITE):
            event = "opp_resigned" if status in ("resign", "timeout", "outoftime") else None
        else:
            event = "bot_lost"
        if event:
            self.chat(self.taunter.say(event))
        self.chat(self.taunter.say("rematch"))
        log.info("%s: конец партии (%s, победитель: %s)", self.game_id, status, winner)
