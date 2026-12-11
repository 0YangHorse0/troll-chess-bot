"""Мозг троль-бота: выбирает не лучший, а самый обидный ход из тех, что сохраняют выигрыш."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

import chess
import chess.engine

MATE = 100_000
MATE_ZONE = MATE - 500  # всё, что выше, — форсированный мат

SERIOUS, TEASE, FINISH = "SERIOUS", "TEASE", "FINISH"

# Чем меньше фигура, которой поставлен мат, тем обиднее.
MATE_BONUS = {
    chess.KING: 70,
    chess.PAWN: 60,
    chess.KNIGHT: 50,
    chess.BISHOP: 45,
    chess.ROOK: 20,
    chess.QUEEN: 0,
}
UNDERPROMO_BONUS = {chess.KNIGHT: 50, chess.BISHOP: 40, chess.ROOK: 25}


@dataclass
class Candidate:
    move: chess.Move
    score: int  # с точки зрения бота


@dataclass
class Decision:
    move: chess.Move
    mode: str
    best_score: int
    score: int
    tags: set[str] = field(default_factory=set)


@dataclass
class GameMemory:
    """Что бот помнит о партии между ходами."""

    mode: str = SERIOUS
    tease_plies: int = 0
    bongcloud_done: bool = False
    last_expected: int | None = None  # оценка, которую бот ожидал после своего хода
    stats: dict[str, int] = field(default_factory=dict)

    def count(self, tag: str) -> None:
        self.stats[tag] = self.stats.get(tag, 0) + 1


def score_of(info: chess.engine.InfoDict, color: chess.Color) -> int:
    return info["score"].pov(color).score(mate_score=MATE)


def is_mate_score(score: int) -> bool:
    return score >= MATE_ZONE


class TrollBrain:
    def __init__(self, engine: chess.engine.SimpleEngine, cfg: dict, rng: random.Random | None = None):
        self.engine = engine
        self.cfg = cfg
        self.t = cfg["troll"]
        self.rng = rng or random.Random()

    # ---------- анализ ----------
    def analyse(self, board: chess.Board, think_s: float) -> list[Candidate]:
        ecfg = self.cfg["engine"]
        limit = chess.engine.Limit(nodes=ecfg["nodes"], time=think_s)
        infos = self.engine.analyse(board, limit, multipv=ecfg["multipv"])
        cands = [Candidate(i["pv"][0], score_of(i, board.turn)) for i in infos if i.get("pv")]
        seen = {c.move for c in cands}

        # Ходы-издёвки могут не попасть в топ движка — проверим их отдельно.
        special = [m for m in board.legal_moves if m not in seen and self._is_special(board, m)]
        if special:
            limit2 = chess.engine.Limit(nodes=ecfg["nodes"] // 2, time=max(0.05, think_s / 2))
            infos2 = self.engine.analyse(board, limit2, multipv=len(special), root_moves=special)
            cands += [Candidate(i["pv"][0], score_of(i, board.turn)) for i in infos2 if i.get("pv")]
        cands.sort(key=lambda c: c.score, reverse=True)
        return cands

    def _is_special(self, board: chess.Board, move: chess.Move) -> bool:
        if move.promotion and move.promotion != chess.QUEEN:
            return True
        if self._gives_mate(board, move):
            return True
        if (
            board.fullmove_number <= self.t["opening_moves"]
            and len(board.piece_map()) >= 28
            and board.piece_type_at(move.from_square) == chess.KING
            and not board.is_castling(move)
        ):
            return True
        return False

    @staticmethod
    def _gives_mate(board: chess.Board, move: chess.Move) -> bool:
        board.push(move)
        mate = board.is_checkmate()
        board.pop()
        return mate

    # ---------- выбор режима ----------
    def _mode(self, board: chess.Board, best: int, mem: GameMemory, opp_time_s: float | None) -> str:
        t = self.t
        if not t["enabled"] or best < t["serious_threshold"]:
            return SERIOUS
        if mem.mode == FINISH:
            return FINISH
        if mem.mode == TEASE or best >= t["winning_threshold"]:
            if (
                mem.tease_plies >= t["tease_moves"]
                or board.halfmove_clock >= t["finish_halfmove"]
                or (opp_time_s is not None and opp_time_s < t["finish_opp_time_s"])
            ):
                return FINISH
            return TEASE
        return SERIOUS

    # ---------- главная функция ----------
    def choose(
        self,
        board: chess.Board,
        mem: GameMemory,
        think_s: float = 1.0,
        opp_time_s: float | None = None,
    ) -> Decision:
        cands = self.analyse(board, think_s)
        best = cands[0]
        mode = self._mode(board, best.score, mem, opp_time_s)

        if mode == SERIOUS:
            decision = self._serious(board, cands, mem)
        else:
            decision = self._troll(board, cands, mode)

        # Соперник только что зевнул: мы ждали меньше, чем получили.
        if (
            mem.last_expected is not None
            and best.score - mem.last_expected >= 250
            and best.score >= self.t["winning_threshold"]
        ):
            decision.tags.add("opp_blunder")
        # Соперник почти отыгрался, но не дотянул.
        if mem.mode in (TEASE, FINISH) and mode == SERIOUS:
            decision.tags.add("opp_comeback")

        # Обновляем память.
        if mode == SERIOUS:
            mem.tease_plies = 0
        elif mode == TEASE:
            mem.tease_plies += 1
        mem.mode = mode
        mem.last_expected = decision.score
        if "bongcloud" in decision.tags:
            mem.bongcloud_done = True
        for tag in decision.tags:
            mem.count(tag)
        return decision

    # ---------- серьёзная игра ----------
    def _serious(self, board: chess.Board, cands: list[Candidate], mem: GameMemory) -> Decision:
        best = cands[0]
        t, s = self.t, self.cfg["strength"]

        def pick(c: Candidate, *tags: str) -> Decision:
            return Decision(c.move, SERIOUS, best.score, c.score, set(tags) | self._mate_tags(board, c.move))

        if t["enabled"]:
            # Бонгклауд: король гуляет в дебюте, если это почти ничего не стоит.
            if not mem.bongcloud_done and board.fullmove_number <= t["opening_moves"] and not board.is_check():
                for c in cands:
                    if (
                        board.piece_type_at(c.move.from_square) == chess.KING
                        and not board.is_castling(c.move)
                        and not board.is_capture(c.move)
                        and best.score - c.score <= t["opening_troll_max_loss"]
                        and c.score >= -50
                    ):
                        return pick(c, "bongcloud")
            # Недопревращение, если оно не хуже превращения в ферзя.
            for c in cands:
                if c.move.promotion and c.move.promotion != chess.QUEEN and best.score - c.score <= 10:
                    return pick(c, "underpromotion")
            # Мат слабой фигурой, если мат в 1 есть.
            if best.score == MATE - 1:
                mates = [c for c in cands if c.score == MATE - 1]
                return pick(max(mates, key=lambda c: self._mate_bonus(board, c.move)))

        # Регулировка силы: иногда берём не самый лучший, но близкий ход.
        if self.rng.random() < s["inaccuracy_chance"] and not is_mate_score(best.score):
            close = [c for c in cands[1:4] if best.score - c.score <= s["max_cp_loss"]]
            if close:
                return pick(self.rng.choice(close))
        return pick(best)

    # ---------- издёвки ----------
    def _troll(self, board: chess.Board, cands: list[Candidate], mode: str) -> Decision:
        t = self.t
        best = cands[0]
        best_is_capture = board.is_capture(best.move)

        def allowed(c: Candidate) -> bool:
            if c is best:
                return True
            if mode == FINISH:
                if is_mate_score(best.score):
                    if c.score < best.score - t["finish_mate_slack"]:
                        return False
                elif c.score < max(best.score - t["finish_cp_tolerance"], t["hope_floor"]):
                    return False
            else:
                if c.score < t["hope_floor"]:
                    return False
                big_drop = best.score - c.score > t["max_tease_drop"]
                underpromo = c.move.promotion not in (None, chess.QUEEN)
                # Большую потерю разрешаем, только если всё ещё разгром — или ради недопревращения.
                if big_drop and c.score < 2 * t["winning_threshold"] and not (
                    underpromo and c.score >= t["winning_threshold"]
                ):
                    return False
            return self._safe(board, c.move)

        scored: list[tuple[float, int, Candidate, set[str]]] = []
        for c in cands:
            if not allowed(c):
                continue
            bonus, tags = 0.0, set()
            m = c.move
            if m.promotion and m.promotion != chess.QUEEN:
                bonus += UNDERPROMO_BONUS[m.promotion]
                tags.add("underpromotion")
            mate_tags = self._mate_tags(board, m)
            if mate_tags:
                bonus += self._mate_bonus(board, m)
                tags |= mate_tags
            if mode == TEASE:
                drop = best.score - c.score
                if not is_mate_score(best.score) and 0 < drop:
                    bonus += min(drop, t["max_tease_drop"]) / 10
                    if drop >= 100:
                        tags.add("hope")
                if best_is_capture and not board.is_capture(m):
                    bonus += 15
                    tags.add("spared_piece")
                if board.piece_type_at(m.from_square) == chess.KING and not board.is_capture(m) and not board.is_check():
                    bonus += 8
                    tags.add("king_walk")
            elif board.halfmove_clock >= t["finish_halfmove"] and (
                board.is_capture(m) or board.piece_type_at(m.from_square) == chess.PAWN
            ):
                bonus += 10
            bonus += self.rng.uniform(0, 4)
            scored.append((bonus, c.score, c, tags))

        bonus, _, chosen, tags = max(scored, key=lambda x: (x[0], x[1]))
        return Decision(chosen.move, mode, best.score, chosen.score, tags)

    # ---------- вспомогательное ----------
    def _mate_tags(self, board: chess.Board, move: chess.Move) -> set[str]:
        if not self._gives_mate(board, move):
            return set()
        piece = move.promotion or board.piece_type_at(move.from_square)
        tags = {"mate"}
        if piece in (chess.KING, chess.PAWN, chess.KNIGHT, chess.BISHOP):
            tags.add("mate_small_piece")
        return tags

    def _mate_bonus(self, board: chess.Board, move: chess.Move) -> int:
        if not self._gives_mate(board, move):
            return 0
        if move.promotion:
            return MATE_BONUS[move.promotion]
        return MATE_BONUS[board.piece_type_at(move.from_square)]

    @staticmethod
    def _safe(board: chess.Board, move: chess.Move) -> bool:
        """Никаких патов, повторений и ничьих, пока мы выигрываем."""
        board.push(move)
        try:
            if board.is_stalemate() or board.is_insufficient_material():
                return False
            if board.is_repetition(2) or board.can_claim_fifty_moves():
                return False
            return True
        finally:
            board.pop()
