"""Сыграть с троль-ботом прямо в терминале, без Lichess.

    python play.py                  # случайный цвет
    python play.py --color white    # играть белыми
    python play.py --ascii          # если в терминале не видно фигур
"""

from __future__ import annotations

import argparse
import random
import sys
import time

import chess

from brain import GameMemory, TrollBrain
from common import load_config, open_engine
from taunts import Taunter

UNICODE = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}


def render(board: chess.Board, me: chess.Color, ascii_only: bool, last: chess.Move | None) -> str:
    ranks = range(7, -1, -1) if me == chess.WHITE else range(8)
    files = range(8) if me == chess.WHITE else range(7, -1, -1)
    lines = []
    for r in ranks:
        row = []
        for f in files:
            sq = chess.square(f, r)
            piece = board.piece_at(sq)
            if piece:
                ch = piece.symbol() if ascii_only else UNICODE[piece.symbol()]
            else:
                ch = "." if ascii_only else "·"
            if last and sq in (last.from_square, last.to_square):
                ch = f"[{ch}]"
            else:
                ch = f" {ch} "
            row.append(ch)
        lines.append(f" {r + 1} " + "".join(row))
    lines.append("    " + "".join(f" {chess.FILE_NAMES[f]} " for f in files))
    return "\n".join(lines)


def ask_move(board: chess.Board) -> chess.Move | None:
    while True:
        try:
            text = input("Ваш ход (например e4, Nf3, O-O или e2e4; 'сдаюсь' — сдаться): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if text.lower() in ("сдаюсь", "resign", "q", "quit", "exit"):
            return None
        for parse in (board.parse_san, board.parse_uci):
            try:
                return parse(text)
            except ValueError:
                pass
        print("  Не понял ход или он невозможен. Попробуйте ещё раз.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Игра с троль-ботом в терминале")
    ap.add_argument("--color", choices=["white", "black", "random"], default="random")
    ap.add_argument("--think", type=float, default=1.5, help="секунд на ход боту")
    ap.add_argument("--ascii", action="store_true", help="рисовать доску буквами")
    args = ap.parse_args()

    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except AttributeError:
            pass

    cfg = load_config()
    rng = random.Random()
    me = {"white": chess.WHITE, "black": chess.BLACK}.get(args.color, rng.choice([chess.WHITE, chess.BLACK]))
    engine = open_engine(cfg)
    brain = TrollBrain(engine, cfg, rng)
    mem = GameMemory()
    taunter = Taunter(cfg, rng)
    board = chess.Board()
    last = None

    def bot_says(text: str | None) -> None:
        if text:
            print(f"\n  🤖 Бот: {text}")

    print(f"\nВы играете {'белыми' if me == chess.WHITE else 'чёрными'}.")
    bot_says(taunter.say("game_start"))
    resigned = False
    try:
        while not board.is_game_over(claim_draw=True):
            print("\n" + render(board, me, args.ascii, last) + "\n")
            if board.turn == me:
                move = ask_move(board)
                if move is None:
                    resigned = True
                    break
            else:
                print("Бот думает...")
                started = time.monotonic()
                d = brain.choose(board, mem, think_s=args.think)
                spent = time.monotonic() - started
                if d.best_score >= cfg["clock"]["hopeless_cp"] and rng.random() < 0.3:
                    time.sleep(rng.uniform(2, 5))  # пусть подождёт
                elif spent < 0.3:
                    time.sleep(0.3 - spent)
                move = d.move
                print(f"Бот: {board.san(move)}")
                bot_says(taunter.for_tags(d.tags, board.ply()))
            board.push(move)
            last = move
    finally:
        engine.quit()

    print("\n" + render(board, me, args.ascii, last) + "\n")
    outcome = board.outcome(claim_draw=True)
    if resigned:
        print("Вы сдались.")
        bot_says(taunter.say("opp_resigned"))
    elif outcome and outcome.winner is None:
        print(f"Ничья ({outcome.termination.name}).")
        bot_says(taunter.say("draw"))
    elif outcome and outcome.winner == me:
        print("Вы победили! 🎉")
        bot_says(taunter.say("bot_lost"))
    else:
        print("Мат. Бот победил.")
    if mem.stats:
        print("Издёвки за партию:", ", ".join(f"{k}: {v}" for k, v in mem.stats.items()))
    if not resigned:
        bot_says(taunter.say("rematch"))


if __name__ == "__main__":
    main()
