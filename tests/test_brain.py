import copy
import random
import sys
from pathlib import Path

import chess
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from brain import FINISH, SERIOUS, TEASE, GameMemory, TrollBrain  # noqa: E402
from common import load_config, open_engine  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    c = load_config()
    c["engine"]["nodes"] = 150_000
    c["engine"]["threads"] = 1
    return c


@pytest.fixture(scope="module")
def engine(cfg):
    e = open_engine(cfg)
    yield e
    e.quit()


def brain(engine, cfg, seed=0, **overrides):
    c = copy.deepcopy(cfg)
    for k, v in overrides.items():
        section, key = k.split("__")
        c[section][key] = v
    return TrollBrain(engine, c, random.Random(seed))


def test_underpromotes_to_knight_when_queen_also_wins(engine, cfg):
    board = chess.Board("7k/4P3/8/8/8/8/8/R3K3 w - - 0 1")
    d = brain(engine, cfg).choose(board, GameMemory(), think_s=1)
    assert d.mode == TEASE
    assert d.move.promotion == chess.KNIGHT
    assert "underpromotion" in d.tags


def test_mates_with_pawn_instead_of_queen(engine, cfg):
    board = chess.Board("k7/p1K5/1P6/8/8/8/7Q/8 w - - 0 1")
    for seed in range(5):
        d = brain(engine, cfg, seed).choose(board, GameMemory(), think_s=0.5)
        assert d.move == chess.Move.from_uci("b6b7"), board.san(d.move)
        assert "mate_small_piece" in d.tags


def test_never_stalemates(engine, cfg):
    board = chess.Board("k7/8/1K6/8/8/8/8/2Q5 w - - 0 1")
    for seed in range(10):
        b = brain(engine, cfg, seed)
        for mode in (TEASE, FINISH):
            d = b.choose(board, GameMemory(mode=mode), think_s=0.3)
            board.push(d.move)
            assert not board.is_stalemate(), d.move
            board.pop()


def test_never_goes_below_hope_floor(engine, cfg):
    # Белые без проблем выигрывают: лишняя ладья.
    board = chess.Board("r1bqk2r/pppp1ppp/2n2n2/4p3/1bB1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 1")
    board.remove_piece_at(chess.A8)
    floor = cfg["troll"]["hope_floor"]
    for seed in range(5):
        d = brain(engine, cfg, seed).choose(board, GameMemory(), think_s=0.5)
        assert d.mode == TEASE
        assert d.score >= floor or d.score == d.best_score


def test_equal_position_plays_seriously(engine, cfg):
    board = chess.Board()
    b = brain(engine, cfg, troll__enabled=False)
    top = [c.move for c in b.analyse(board, 0.5)[:4]]
    for seed in range(5):
        d = brain(engine, cfg, seed, troll__enabled=False).choose(board, GameMemory(), think_s=0.5)
        assert d.mode == SERIOUS
        assert d.move in top


def test_finish_mode_after_long_tease(engine, cfg):
    board = chess.Board("7k/4P3/8/8/8/8/8/R3K3 w - - 0 1")
    mem = GameMemory(mode=TEASE, tease_plies=cfg["troll"]["tease_moves"])
    d = brain(engine, cfg).choose(board, mem, think_s=0.5)
    assert d.mode == FINISH


def test_losing_position_is_serious(engine, cfg):
    # У бота (белые) всё плохо: у чёрных лишний ферзь.
    board = chess.Board("q3k3/8/8/8/8/8/8/4K3 w - - 0 1")
    d = brain(engine, cfg).choose(board, GameMemory(mode=TEASE), think_s=0.3)
    assert d.mode == SERIOUS
    assert "opp_comeback" in d.tags
