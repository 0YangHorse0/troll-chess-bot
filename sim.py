"""Локальный матч: троль-бот против Stockfish с ограниченной силой (UCI_Elo).

Пример: python sim.py --opponent-elo 2100 --games 20 --pgn games.pgn
"""

from __future__ import annotations

import argparse
import random
from collections import Counter

import chess
import chess.engine
import chess.pgn

from brain import GameMemory, TrollBrain
from common import load_config, open_engine


def play_game(brain, opponent, bot_color, think_s, opp_s, rng, max_plies=400):
    board = chess.Board()
    mem = GameMemory()
    # Немного разнообразия: первые два полухода соперника случайны среди разумных.
    while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
        if board.turn == bot_color:
            move = brain.choose(board, mem, think_s=think_s).move
        else:
            move = opponent.play(board, chess.engine.Limit(time=opp_s)).move
            if board.ply() < 2:
                move = rng.choice(list(board.legal_moves)[:5]) if rng.random() < 0.3 else move
        board.push(move)
    return board, mem


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--opponent-elo", type=int, default=2100)
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--think", type=float, default=0.3, help="секунд на ход боту")
    ap.add_argument("--opp-think", type=float, default=0.3, help="секунд на ход сопернику")
    ap.add_argument("--no-troll", action="store_true")
    ap.add_argument("--pgn", help="сохранить партии в файл")
    args = ap.parse_args()

    cfg = load_config()
    cfg["engine"]["threads"] = 1
    if args.no_troll:
        cfg["troll"]["enabled"] = False
    rng = random.Random(1)
    bot_engine = open_engine(cfg)
    opponent = open_engine(cfg)
    opponent.configure({"UCI_LimitStrength": True, "UCI_Elo": args.opponent_elo})
    brain = TrollBrain(bot_engine, cfg, rng)

    results = Counter()
    total_stats = Counter()
    endings = Counter()
    try:
        for i in range(args.games):
            bot_color = chess.WHITE if i % 2 == 0 else chess.BLACK
            board, mem = play_game(brain, opponent, bot_color, args.think, args.opp_think, rng)
            outcome = board.outcome(claim_draw=True)
            if outcome is None:
                res, why = "draw", "max_plies"
            elif outcome.winner is None:
                res, why = "draw", outcome.termination.name
            else:
                res, why = ("win" if outcome.winner == bot_color else "loss"), outcome.termination.name
            results[res] += 1
            endings[why] += 1
            total_stats.update(mem.stats)
            print(f"партия {i + 1}: бот {'белыми' if bot_color else 'чёрными'} — {res} ({why}, {board.fullmove_number} ходов) {mem.stats}")
            if args.pgn:
                game = chess.pgn.Game.from_board(board)
                game.headers["White"] = "TrollBot" if bot_color else f"Stockfish {args.opponent_elo}"
                game.headers["Black"] = f"Stockfish {args.opponent_elo}" if bot_color else "TrollBot"
                with open(args.pgn, "a", encoding="utf-8") as f:
                    print(game, file=f, end="\n\n")
    finally:
        bot_engine.quit()
        opponent.quit()

    n = args.games
    score = (results["win"] + 0.5 * results["draw"]) / n * 100
    print(f"\nИтого: +{results['win']} ={results['draw']} -{results['loss']}  ({score:.0f}%)")
    print("Окончания:", dict(endings))
    print("Издёвки:", dict(total_stats))


if __name__ == "__main__":
    main()
