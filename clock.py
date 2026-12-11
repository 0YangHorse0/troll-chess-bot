"""Сколько думать и сколько «тянуть время» перед ходом."""

from __future__ import annotations

import random

from brain import SERIOUS, Decision


def think_budget(cfg: dict, my_time_s: float | None, inc_s: float) -> float:
    """Сколько секунд движок может анализировать позицию."""
    cap = cfg["engine"]["max_think_s"]
    if my_time_s is None:  # партия без часов (переписка)
        return cap
    budget = my_time_s / 40 + inc_s * 0.7
    if my_time_s < 10:
        budget = min(budget, my_time_s / 60)
    return max(0.05, min(cap, budget))


def extra_delay(
    cfg: dict,
    decision: Decision,
    my_time_s: float | None,
    opp_time_s: float | None,
    rng: random.Random | None = None,
) -> float:
    """Дополнительная пауза после анализа.

    В выигранной позиции бот обычно ходит мгновенно. Но иногда, когда соперник
    безнадёжен, бот специально тянет время, чтобы тот ждал. Делает это только
    с большим запасом своего времени, чтобы никогда не проиграть по часам.
    """
    rng = rng or random.Random()
    c = cfg["clock"]
    if decision.mode == SERIOUS or my_time_s is None or opp_time_s is None:
        return 0.0
    if decision.best_score < c["hopeless_cp"]:
        return 0.0
    reserve = max(c["stall_min_reserve_s"], 2 * opp_time_s)
    spare = my_time_s - reserve
    if spare <= 1 or rng.random() >= c["stall_chance"]:
        return 0.0
    return min(c["stall_max_s"], spare * 0.3) * rng.uniform(0.6, 1.0)
