"""Беззлобные подколки в чат. Оскорбления запрещены правилами Lichess — за них банят бота."""

from __future__ import annotations

import random

PHRASES = {
    "ru": {
        "game_start": ["Удачи! Она тебе понадобится 🙂", "Привет! Постараюсь не зевать. Наверное.", "Погнали. Я сегодня в хорошем настроении."],
        "bongcloud": ["Королю тоже надо размяться.", "Это теория. Честно.", "Рокировка — для слабых."],
        "underpromotion": ["Конь — моя любимая фигура.", "Ферзь? Слишком просто.", "Решил сделать интереснее."],
        "mate_small_piece": ["Скромненько, но со вкусом.", "Мат — он и пешкой мат.", "Даже ферзь не понадобился."],
        "mate": ["Мат. Спасибо за партию!", "Хорошая была попытка 🙂"],
        "spared_piece": ["Оставлю это на потом.", "Не люблю есть на ходу.", "Пусть пока постоит."],
        "hope": ["Ой.", "Кажется, я что-то упустил...", "Интересная позиция стала."],
        "king_walk": ["Король просто гуляет.", "Иду на прогулку."],
        "opp_blunder": ["Интересная идея 🤔", "Это был план?", "Спасибо!"],
        "opp_comeback": ["Почти получилось!", "О, а ты не так прост.", "Ладно, теперь серьёзно."],
        "opp_resigned": ["Уже? Только начиналось самое интересное.", "Принято. Реванш?"],
        "bot_lost": ["Хорошая партия, ты заслужил.", "Ну наконец-то! Поздравляю 👏"],
        "draw": ["Ничья. Ещё партию?"],
        "rematch": ["Ещё партию?", "Реванш? Я подожду."],
    },
    "en": {
        "game_start": ["Good luck! You'll need it 🙂", "Hi! I'll try not to blunder. Probably.", "Let's go. I'm in a good mood today."],
        "bongcloud": ["The king needs some exercise too.", "This is theory. Honestly.", "Castling is overrated."],
        "underpromotion": ["Knights are my favourite.", "A queen? Too easy.", "Let's make it interesting."],
        "mate_small_piece": ["Modest, but tasteful.", "Mate is mate, even with a pawn.", "Didn't even need the queen."],
        "mate": ["Checkmate. Thanks for the game!", "Nice try 🙂"],
        "spared_piece": ["I'll save that for later.", "Not hungry right now.", "Let it stay there for now."],
        "hope": ["Oops.", "Hmm, did I miss something...", "This got interesting."],
        "king_walk": ["The king is just taking a walk.", "Going for a stroll."],
        "opp_blunder": ["Interesting idea 🤔", "Was that the plan?", "Thanks!"],
        "opp_comeback": ["Almost had it!", "Oh, you're better than I thought.", "Okay, now I'm serious."],
        "opp_resigned": ["Already? It was just getting fun.", "Accepted. Rematch?"],
        "bot_lost": ["Well played, you earned it.", "Finally! Congrats 👏"],
        "draw": ["A draw. Another one?"],
        "rematch": ["Another game?", "Rematch? I'll wait."],
    },
}

# Чем раньше в списке, тем важнее. События из ALWAYS игнорируют ограничение частоты.
PRIORITY = [
    "mate_small_piece", "mate", "underpromotion", "bongcloud", "opp_comeback",
    "opp_blunder", "spared_piece", "hope", "king_walk",
]
ALWAYS = {"game_start", "mate", "mate_small_piece", "opp_resigned", "bot_lost", "draw", "rematch"}
# Шанс, что бот вообще прокомментирует событие (чтобы не спамить).
CHANCE = {"spared_piece": 0.5, "hope": 0.4, "king_walk": 0.3, "opp_blunder": 0.7}


class Taunter:
    def __init__(self, cfg: dict, rng: random.Random | None = None):
        c = cfg["chat"]
        self.enabled = c["enabled"]
        self.phrases = PHRASES.get(c["lang"], PHRASES["en"])
        self.gap = c["min_plies_between"]
        self.rng = rng or random.Random()
        self.last_ply = -10**9

    def say(self, event: str, ply: int = 0) -> str | None:
        if not self.enabled or event not in self.phrases:
            return None
        if event not in ALWAYS:
            if ply - self.last_ply < self.gap or self.rng.random() > CHANCE.get(event, 1.0):
                return None
        self.last_ply = ply
        return self.rng.choice(self.phrases[event])

    def for_tags(self, tags: set[str], ply: int) -> str | None:
        """Одна фраза на ход — по самому важному событию."""
        for event in PRIORITY:
            if event in tags:
                if event == "mate" and "mate_small_piece" in tags:
                    continue
                return self.say(event, ply)
        return None
