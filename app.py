from flask import Flask, render_template, request, jsonify
import random
import unicodedata

app = Flask(__name__)

COLORS = {
    "紅": {"topic": "食物", "hex": "#ef5350"},
    "黃": {"topic": "明星或動漫", "hex": "#f6c945"},
    "綠": {"topic": "國家或城市", "hex": "#45b879"},
    "藍": {"topic": "動物", "hex": "#438ee8"},
}

QUESTIONS = {
    "食物": [
        ("壽司是哪個國家的料理？", ["日本"]),
        ("披薩是哪個國家的料理？", ["義大利", "意大利"]),
        ("豆腐主要由什麼製成？", ["黃豆", "大豆"]),
        ("珍珠奶茶主要起源於哪個國家？", ["台灣", "臺灣"]),
        ("製作巧克力的主要原料是什麼？", ["可可豆", "可可"]),
        ("韓國泡菜主要使用哪種蔬菜製作？", ["白菜", "大白菜"]),
    ],
    "明星或動漫": [
        ("《鬼滅之刃》的主角是誰？", ["炭治郎", "竈門炭治郎"]),
        ("《航海王》的主角是誰？", ["魯夫", "蒙其d魯夫", "蒙其D魯夫"]),
        ("BLACKPINK有幾位成員？", ["4", "四"]),
        ("《名偵探柯南》的主角原本叫什麼名字？", ["工藤新一", "新一"]),
        ("米奇老鼠是哪家公司的代表角色？", ["迪士尼"]),
        ("《灌籃高手》的主角是誰？", ["櫻木花道"]),
    ],
    "國家或城市": [
        ("法國的首都是哪裡？", ["巴黎"]),
        ("韓國的首都是哪裡？", ["首爾"]),
        ("日本最高的山是哪一座？", ["富士山"]),
        ("台灣的首都是哪裡？", ["台北", "臺北"]),
        ("澳洲的首都是哪裡？", ["坎培拉", "堪培拉"]),
        ("泰國的首都是哪裡？", ["曼谷"]),
    ],
    "動物": [
        ("世界上最大的哺乳動物是什麼？", ["藍鯨"]),
        ("袋鼠主要生活在哪個國家？", ["澳洲", "澳大利亞"]),
        ("企鵝會飛嗎？", ["不會"]),
        ("熊貓主要吃什麼？", ["竹子", "竹"]),
        ("蝙蝠屬於鳥類還是哺乳類？", ["哺乳類", "哺乳動物"]),
        ("海豚屬於魚類還是哺乳類？", ["哺乳類", "哺乳動物"]),
    ],
}

def normalize(s):
    s = unicodedata.normalize("NFKC", str(s or "")).strip().casefold()
    return "".join(s.split())

def new_card(kind, **kwargs):
    return {"type": kind, **kwargs}

def create_deck():
    deck = []
    for color in COLORS:
        for number in range(10):
            deck.append(new_card("number", color=color, value=number))
            if number:
                deck.append(new_card("number", color=color, value=number))
    # 沿用你提供的程式：4 張變色牌、1 張搶答+2牌
    deck.extend([new_card("wild") for _ in range(4)])
    deck.append(new_card("quiz"))
    random.shuffle(deck)
    return deck

def card_label(card):
    if card["type"] == "number":
        return f'{card["color"]}色 {card["value"]}'
    return "變色牌" if card["type"] == "wild" else "搶答＋2"

class UnoGame:
    def __init__(self, names):
        self.players = [{"name": n, "hand": []} for n in names]
        self.deck = create_deck()
        self.discard = []
        self.current = 0
        self.current_color = None
        self.phase = "turn"
        self.pending_shout = None
        self.quiz = None
        self.winner = None
        self.message = "遊戲開始！"
        for p in self.players:
            self.draw(p, 7)
        # 起始牌必須為數字牌
        while True:
            c = self.deck.pop()
            if c["type"] == "number":
                break
            self.deck.insert(0, c)
        self.discard.append(c)
        self.current_color = c["color"]

    def recycle(self):
        if len(self.discard) > 1:
            top = self.discard.pop()
            self.deck.extend(self.discard)
            self.discard = [top]
            random.shuffle(self.deck)

    def draw(self, player, amount=1):
        drawn = []
        for _ in range(amount):
            if not self.deck:
                self.recycle()
            if not self.deck:
                break
            c = self.deck.pop()
            player["hand"].append(c)
            drawn.append(c)
        return drawn

    def can_play(self, card):
        top = self.discard[-1]
        if card["type"] in ("wild", "quiz"):
            return True
        if card["color"] == self.current_color:
            return True
        return top["type"] == "number" and card["value"] == top["value"]

    def public_state(self):
        return {
            "players": [
                {"name": p["name"], "count": len(p["hand"])}
                for p in self.players
            ],
            "current": self.current,
            "current_player": self.players[self.current]["name"],
            "top_card": self.discard[-1],
            "top_label": card_label(self.discard[-1]),
            "current_color": self.current_color,
            "current_topic": COLORS[self.current_color]["topic"],
            "deck_count": len(self.deck),
            "phase": self.phase,
            "message": self.message,
            "winner": self.winner,
            "quiz": ({
                "category": self.quiz["category"],
                "question": self.quiz["question"],
                "eligible": self.quiz["eligible"],
                "position": self.quiz["position"],
                "winner": self.quiz["winner"],
            } if self.quiz else None),
            "pending_shout_name": (
                self.players[self.pending_shout]["name"]
                if self.pending_shout is not None else None
            ),
            "can_catch": self.phase == "catch",
        }

    def hand_state(self, player_index):
        p = self.players[player_index]
        return [
            {
                "index": i,
                "type": c["type"],
                "color": c.get("color"),
                "value": c.get("value"),
                "label": card_label(c),
                "playable": self.can_play(c),
                "topic": COLORS[c["color"]]["topic"] if c["type"] == "number" else None,
            }
            for i, c in enumerate(p["hand"])
        ]

    def advance(self):
        self.current = (self.current + 1) % len(self.players)

    def begin_turn(self):
        # A missed shout can only be caught before this next player plays.
        if self.phase == "catch":
            self.phase = "turn"
            self.message = f'輪到 {self.players[self.current]["name"]}。沒有人抓漏，繼續遊戲。'

    def play(self, card_index, chosen_color=None):
        if self.phase != "turn":
            raise ValueError("目前不是出牌階段。")
        p = self.players[self.current]
        if not isinstance(card_index, int) or not (0 <= card_index < len(p["hand"])):
            raise ValueError("牌的位置無效。")
        card = p["hand"][card_index]
        if not self.can_play(card):
            raise ValueError("這張牌目前不能出。")
        if card["type"] == "wild":
            if chosen_color not in COLORS:
                raise ValueError("請先選擇變色牌要指定的顏色。")
        p["hand"].pop(card_index)
        self.discard.append(card)

        if card["type"] == "number":
            self.current_color = card["color"]
            self.message = f'{p["name"]} 打出 {card_label(card)}。'
        elif card["type"] == "wild":
            self.current_color = chosen_color
            self.message = f'{p["name"]} 打出變色牌，指定為{chosen_color}色。'
        else:
            self.message = f'{p["name"]} 打出搶答＋2牌！'
            self.start_quiz()

        # Empty hand wins immediately.
        if not p["hand"]:
            self.winner = p["name"]
            self.phase = "finished"
            self.message = f'恭喜 {p["name"]} 獲勝！'
            return

        # Quiz phase must resolve before the player finishes their turn.
        # If the quiz card leaves one card in hand, shout handling happens after the quiz.
        if self.phase == "quiz":
            return

        # Last card shout. If missed, the next player gets a catch window.
        if len(p["hand"]) == 1:
            self.pending_shout = self.current
            self.phase = "shout"
            self.message = f'{p["name"]} 只剩最後一張牌！請喊「知識王」。'
            return
        self.advance()
        self.phase = "turn"

    def declare_shout(self, shouted):
        if self.phase != "shout":
            raise ValueError("目前沒有喊牌確認。")
        player = self.players[self.pending_shout]
        if shouted:
            self.message = f'{player["name"]} 成功喊出「知識王」！'
            self.pending_shout = None
            self.advance()
            self.phase = "turn"
        else:
            self.message = f'{player["name"]} 漏喊「知識王」！下一位玩家出牌前可抓漏。'
            self.advance()
            self.phase = "catch"

    def catch_shout(self, caught):
        if self.phase != "catch":
            raise ValueError("目前沒有抓漏時段。")
        if caught and self.pending_shout is not None:
            offender = self.players[self.pending_shout]
            self.draw(offender, 2)
            self.message = f'{offender["name"]} 被抓到漏喊，抽 2 張牌！'
        else:
            self.message = "沒有人抓漏，遊戲繼續。"
        self.pending_shout = None
        self.phase = "turn"

    def draw_one(self):
        if self.phase != "turn":
            raise ValueError("目前不能抽牌。")
        p = self.players[self.current]
        cards = self.draw(p, 1)
        if not cards:
            self.message = "牌堆已空，無法抽牌。"
            self.advance()
            return
        card = cards[0]
        self.message = f'{p["name"]} 抽了一張牌。'
        # UNO-style: may play the just-drawn card if legal.
        self.phase = "drawn"
        self.drawn_index = len(p["hand"]) - 1

    def after_draw(self, play_drawn, chosen_color=None):
        if self.phase != "drawn":
            raise ValueError("目前沒有抽牌後的選擇。")
        if play_drawn:
            idx = self.drawn_index
            self.phase = "turn"
            self.play(idx, chosen_color)
        else:
            self.advance()
            self.phase = "turn"
            self.message = "保留抽到的牌，換下一位玩家。"

    def start_quiz(self):
        category = random.choice(list(QUESTIONS.keys()))
        question, answers = random.choice(QUESTIONS[category])
        eligible = [(self.current + step) % len(self.players) for step in range(1, len(self.players))]
        self.quiz = {
            "category": category,
            "question": question,
            "answers": answers,
            "eligible": eligible,
            "position": 0,
            "winner": None,
        }
        self.phase = "quiz"

    def quiz_answer(self, answer):
        if self.phase != "quiz" or not self.quiz:
            raise ValueError("目前沒有進行中的知識問答。")
        q = self.quiz
        responder_index = q["eligible"][q["position"]]
        responder = self.players[responder_index]
        accepted = {normalize(a) for a in q["answers"]}
        if normalize(answer) in accepted:
            q["winner"] = responder_index
            if len(self.players) == 2:
                self.message = f'{responder["name"]} 答對！兩人遊戲不需指定抽牌。'
                self.finish_quiz(None)
                return {"correct": True, "done": True}
            self.phase = "quiz_target"
            self.message = f'{responder["name"]} 答對！請選擇一位玩家抽 2 張牌。'
            return {"correct": True, "done": False}
        q["position"] += 1
        if q["position"] >= len(q["eligible"]):
            self.message = "所有可答題玩家都答錯了，問答結束。"
            self.finish_quiz(None)
            return {"correct": False, "done": True}
        next_name = self.players[q["eligible"][q["position"]]]["name"]
        self.message = f'回答錯誤，換 {next_name} 作答。'
        return {"correct": False, "done": False}

    def quiz_choose_target(self, target_index):
        if self.phase != "quiz_target" or not self.quiz:
            raise ValueError("目前不能指定抽牌玩家。")
        if target_index == self.quiz["winner"] or not (0 <= target_index < len(self.players)):
            raise ValueError("不能指定自己，請選擇其他玩家。")
        target = self.players[target_index]
        self.draw(target, 2)
        self.message = f'{self.players[self.quiz["winner"]]["name"]} 指定 {target["name"]} 抽 2 張牌！'
        self.finish_quiz(target_index)

    def finish_quiz(self, target_index):
        self.quiz = None
        # After quiz, the card player continues the normal turn; their card has already been played.
        player = self.players[self.current]
        if not player["hand"]:
            self.winner = player["name"]
            self.phase = "finished"
            self.message = f'恭喜 {player["name"]} 獲勝！'
            return
        if len(player["hand"]) == 1:
            self.pending_shout = self.current
            self.phase = "shout"
            self.message = f'{player["name"]} 只剩最後一張牌！請喊「知識王」。'
            return
        self.advance()
        self.phase = "turn"

GAME = None

@app.get("/")
def index():
    return render_template("index.html")

@app.post("/api/start")
def start_game():
    global GAME
    data = request.get_json(force=True)
    names = [str(n).strip() for n in data.get("names", []) if str(n).strip()]
    if not 2 <= len(names) <= 4:
        return jsonify(error="請輸入 2～4 位玩家名稱。"), 400
    if len(set(names)) != len(names):
        return jsonify(error="玩家名稱請勿重複。"), 400
    GAME = UnoGame(names)
    return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))

@app.get("/api/state")
def get_state():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    player_index = request.args.get("player", type=int)
    if player_index is None:
        player_index = GAME.current
    if not 0 <= player_index < len(GAME.players):
        return jsonify(error="玩家不存在。"), 400
    return jsonify(state=GAME.public_state(), hand=GAME.hand_state(player_index))

@app.post("/api/play")
def play_card():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        GAME.play(data.get("index"), data.get("color"))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except (ValueError, TypeError) as e:
        return jsonify(error=str(e)), 400

@app.post("/api/draw")
def draw_card():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    try:
        GAME.draw_one()
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except ValueError as e:
        return jsonify(error=str(e)), 400

@app.post("/api/after-draw")
def after_draw():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        GAME.after_draw(bool(data.get("play")), data.get("color"))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except ValueError as e:
        return jsonify(error=str(e)), 400

@app.post("/api/shout")
def shout():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        GAME.declare_shout(bool(data.get("shouted")))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except ValueError as e:
        return jsonify(error=str(e)), 400

@app.post("/api/catch")
def catch():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        GAME.catch_shout(bool(data.get("caught")))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except ValueError as e:
        return jsonify(error=str(e)), 400

@app.post("/api/quiz-answer")
def quiz_answer():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        result = GAME.quiz_answer(data.get("answer", ""))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current), result=result)
    except ValueError as e:
        return jsonify(error=str(e)), 400

@app.post("/api/quiz-target")
def quiz_target():
    if GAME is None:
        return jsonify(error="尚未開始遊戲。"), 400
    data = request.get_json(force=True)
    try:
        GAME.quiz_choose_target(data.get("target"))
        return jsonify(state=GAME.public_state(), hand=GAME.hand_state(GAME.current))
    except (ValueError, TypeError) as e:
        return jsonify(error=str(e)), 400

if __name__ == "__main__":
    app.run(debug=True)
