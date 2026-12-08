"""
model/game_state.py  —  [팀원 담당] 게임 한 판의 상태 = Controller가 부르는 Model 창구
"""
import random

from common.constants import LAPS_PER_STAGE, STAGES, NPC_STYLES, DOUBLE_LUCK_BONUS
from model.board import Board
from model.company import Company
from model.data_loader import load_all
from model.dice import Dice
from model.player import Player
from model.rules import (
    artwork as art_rules,
    business as biz_rules,
    events as event_rules,
    exam as exam_rules,
    gifts as gift_rules,
    gig as gig_rules,
    golden_key as key_rules,
    income as income_rules,
    invest as invest_rules,
    jobs as job_rules,
    scale as scale_rules,
    score as score_rules,
    shop as shop_rules,
    titles as title_rules,
)


def _list_from(data, key: str) -> list:
    """JSON이 {"key": [...]} 형태든 [...] 리스트 형태든 안전하게 리스트를 꺼낸다."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get(key, [])
    return []


class GameState:
    def __init__(self, setup_rows: list, rng: random.Random = None, quick: bool = False):
        """setup_rows: Input.run_setup()이 돌려준 [{"name", "is_npc", "character_id"}, ...]
        quick=True면 settings의 quick_laps (발표용 빠른 모드)"""
        self.rng = rng or random.Random()
        self.data = load_all()
        # settings.json은 {"settings": {...}} 모양이라 한 겹 벗겨야 값이 읽힌다 (안 벗기면 빠른 모드가 안 된다)
        settings = self.data["settings"]
        self.settings = settings.get("settings", settings) if isinstance(settings, dict) else {}
        self.laps_per_stage = list(
            self.settings.get("quick_laps" if quick else "laps_per_stage", LAPS_PER_STAGE)
        )
        self.total_laps = sum(self.laps_per_stage)

        # 플레이어 생성
        start_money = int(self.settings.get("start_money", 100))
        start_happiness = int(self.settings.get("start_happiness", 0))
        char_map = {c["id"]: c for c in _list_from(self.data["characters"], "characters")}
        self.players = []
        for idx, row in enumerate(setup_rows):
            char_data = char_map.get(row["character_id"], {})
            self.players.append(
                Player(
                    player_id=idx,
                    name=row["name"],
                    character=char_data,
                    is_npc=bool(row.get("is_npc", False)),
                    start_money=start_money,          # Player.__init__의 인자 이름과 맞춘다
                    start_happiness=start_happiness,
                )
            )

        # NPC 성격: NPC 순서대로 모험가 → 안정형 → 행복파 (규칙 문서: NPC 규칙 › 성격)
        npc_players = [p for p in self.players if p.is_npc]
        for order, p in enumerate(npc_players):
            p.npc_style = NPC_STYLES[order % len(NPC_STYLES)]

        # 보드 · 주사위 · 회사 · 업종
        self.board_kinds = _list_from(self.data["board"], "board")
        self.board = Board(self.board_kinds)
        self.dice = Dice(self.rng)
        self.turn_index = 0
        self.round = 1

        self.businesses = _list_from(self.data["business"], "businesses")
        self.companies = [
            Company(c["id"], c["name"], c["type"], c["ratios_x10"])
            for c in _list_from(self.data["companies"], "companies")
        ]

        # 사업가 유행
        trend_rounds = int(self.settings.get("trend_rounds", biz_rules.TREND_ROUNDS))
        self.trend_manager = biz_rules.Trend(self.data["business"], rng=self.rng, rounds=trend_rounds)
        self.opening_news = self.trend_manager.start()
        self.trend = self.trend_manager.current
        self.trend_rounds_left = self.trend_manager.rounds_left

        # 황금열쇠 덱 및 중복 방지 상태
        self.golden_deck = key_rules.build_deck(self.data["golden_keys"], self.rng)
        self.used_exam_ids = set()
        self.used_art_titles = set()
        self._last_gigs = []

        # 인생 그래프: 라운드가 끝날 때마다 모두의 총점을 적는다 (0 = 시작)
        self.score_history = []
        self._snapshot(0)

    # ── 도우미 ───────────────────────────────────────────────
    def trend_label(self) -> str:
        return self.trend_manager.label()

    def job_id(self, player):
        return (player.player_job or {}).get("id")

    def business_id(self, player):
        return (player.shop_type or {}).get("id")

    def card(self, player, card_id: str):
        for item in getattr(player, "items", []):
            if item.get("id") == card_id:
                return item
        return None

    def take_card(self, player, card_id: str) -> bool:
        return key_rules.take(player, card_id)

    # ── 차례 (규칙 문서: 한 턴의 순서) ─────────────────────────
    def current_player(self):
        return self.players[self.turn_index]

    def start_turn(self, player) -> None:
        """자기 턴 시작 처리 (성년기부터 센 턴 수 +1)"""
        if player.player_age >= 2 and not player.finished:
            player.adult_turns += 1

    def roll_dice(self) -> tuple:
        return self.dice.roll()

    def roll_move(self, player) -> tuple:
        """말을 움직일 주사위. 두 수가 같으면(더블) 이번 턴 행운 칸 보상이 커진다 (규칙 문서: 더블)"""
        d1, d2 = self.roll_dice()
        player.rolled_double = d1 == d2
        if player.rolled_double:
            player.note("double")
        return d1, d2

    def luck_multiplier(self, player, used_card: bool) -> tuple:
        """행운 칸 보상 배수와 이유: '행운 보상 2배' 카드 +1, 더블 +1 → 둘 다면 3배"""
        multiplier, reasons = 1, []
        if used_card:
            multiplier += 1
            reasons.append("황금열쇠 '행운 보상 2배' 적용!")
        if getattr(player, "rolled_double", False):
            multiplier += DOUBLE_LUCK_BONUS
            reasons.append("더블 보너스! 행운 보상이 커졌다")
        return multiplier, reasons

    def _stage_for_lap(self, lap: int) -> int:
        acc = 0
        for idx, need in enumerate(self.laps_per_stage):
            acc += need
            if lap < acc:
                return idx
        return len(STAGES) - 1

    def move(self, player, steps: int) -> dict:
        """말을 옮기고 {"from", "to", "steps", "passed_start", "old_stage", "new_stage"}를 돌려준다."""
        old_pos = player.player_position
        old_stage = player.player_age
        new_pos, passed_start = self.board.move(old_pos, steps)
        player.player_position = new_pos

        if passed_start:
            player.player_lap += 1
            if player.player_lap >= self.total_laps:
                player.player_age = len(STAGES) - 1
                player.finished = True
            else:
                player.player_age = self._stage_for_lap(player.player_lap)

        return {
            "from": old_pos,
            "to": new_pos,
            "steps": steps,
            "passed_start": passed_start,
            "old_stage": old_stage,
            "new_stage": player.player_age,
        }

    def next_turn(self) -> list:
        """다음 사람으로. 라운드가 끝나 유행이 바뀌면 속보 문구 목록을 돌려준다 (없으면 [])"""
        if self.is_over():
            return []

        n = len(self.players)
        wrapped = False
        for _ in range(n):
            next_idx = (self.turn_index + 1) % n
            if next_idx <= self.turn_index:
                wrapped = True
            self.turn_index = next_idx
            if not self.players[self.turn_index].finished:
                break

        headlines = []
        if wrapped:
            self._snapshot(self.round)
            self.round += 1
            headlines = self.trend_manager.end_round()
            self.trend = self.trend_manager.current
            self.trend_rounds_left = self.trend_manager.rounds_left
        return headlines

    def is_over(self) -> bool:
        return all(p.finished for p in self.players)

    # ── 칸 효과 ──────────────────────────────────────────────
    def draw_event(self, player, kind: str) -> dict:
        return event_rules.pick_event(self.data["events"], player, kind, self.rng)

    def preview(self, player, event: dict) -> dict:
        """불운→행운 변경권 사용 여부를 묻기 전에, 플레이어 상태를 바꾸지 않고 예상 결과를 계산한다.
        "size"(가장 큰 효과 크기)는 NPC가 '적당히 이상이면 쓴다'를 판단할 때 읽는다."""
        base_m, base_h, _ = event_rules.resolve_effects(player, event_rules.effects_of(event), self.data["scale"])
        r_stat = event.get("reduce_stat") or event.get("stat") or "체력"
        r_val = int(player.player_stats.get(r_stat, 0))
        athlete = (player.player_character or {}).get("name") == "운동부"
        ins = bool(player.insurance)

        money = event_rules.reduce_damage(base_m, r_val, athlete=athlete, insurance=ins) if base_m < 0 else base_m
        happy = event_rules.reduce_damage(base_h, r_val, athlete=athlete, insurance=ins) if base_h < 0 else base_h
        ref_base = abs(base_m) if base_m < 0 else abs(base_h)
        ref_act = abs(money) if base_m < 0 else abs(happy)
        pct = ((ref_base - ref_act) * 100) // ref_base if ref_base > 0 else 0

        return {
            "kind": event.get("kind", event.get("type", "badluck")),
            "name": event.get("name", ""),
            "description": event.get("description") or event.get("text", ""),
            "money": money,
            "happiness": happy,
            "base_money": base_m,
            "base_happiness": base_h,
            "reduce_stat": r_stat,
            "reduce_value": r_val,
            "reduce_percent": pct,
            "size": event_rules.size_of(event),
        }

    def choice_options(self, player, event: dict) -> list:
        """선택 이벤트의 선택지 (화면 ChoiceDialog와 NPC가 읽는 모양)"""
        return event_rules.choice_options(player, event, self.data["scale"])

    def with_choice(self, event: dict, index: int) -> dict:
        return event_rules.with_choice(event, index)

    def apply_event(self, player, event: dict, multiplier: int = 1, reasons=None) -> dict:
        kind = event.get("kind", event.get("type"))
        if kind in ("luck", "badluck"):
            player.note(kind)                  # 인생 칭호: 파란만장·인생 2회차
        return event_rules.apply_event(player, event, self.data["scale"], multiplier=multiplier, rng=self.rng,
                                       reasons=reasons)

    # ── 축의금·돌잔치 (결혼·출산하면 다른 사람이 봉투를 낸다) ───────
    def gift_kind(self, event: dict):
        """결혼이면 "marry", 출산이면 "birth", 아니면 None"""
        special = event.get("special")
        return special if special in gift_rules.GIFTS else None

    def gift_payers(self, receiver) -> list:
        """봉투를 낼 사람: 결혼·출산한 사람을 뺀, 아직 노년기를 마치지 않은 사람"""
        return [p for p in self.players if p is not receiver and not p.finished]

    def gift_text(self, kind: str) -> tuple:
        """(제목, 질문) 예) ("결혼식 축의금", "봉투에 얼마를 넣을까? ...")"""
        info = gift_rules.GIFTS[kind]
        return info["title"], info["question"]

    def gift_options(self, payer, kind: str) -> list:
        return gift_rules.options(payer, kind, self.data["scale"])

    def give_gift(self, payer, receiver, option: dict) -> int:
        return gift_rules.give(payer, receiver, option)

    def draw_golden_key(self, player) -> dict:
        """뽑은 카드의 화면용 dict. 남을 겨냥하는 카드면 "target"이 있고 아직 적용 전이다 (apply_target_card)"""
        if not self.golden_deck:
            self.golden_deck = key_rules.build_deck(self.data["golden_keys"], self.rng)
        return key_rules.draw(player, self.golden_deck, self.data["scale"], self.rng)

    def target_candidates(self, player) -> list:
        """황금열쇠로 겨냥할 수 있는 사람: 나를 뺀, 아직 노년기를 마치지 않은 사람 (총점 높은 순)"""
        others = [p for p in self.players if p is not player and not p.finished]
        return sorted(others, key=lambda p: (p.score, p.player_money), reverse=True)

    def apply_target_card(self, player, card: dict, target) -> dict:
        return key_rules.apply_target(player, card, target, self.data["scale"])

    def shop_items(self, player) -> list:
        return shop_rules.items_for(player, self.data["shop"], self.data["scale"])

    def buy(self, player, item: dict) -> dict:
        return shop_rules.buy(player, item)

    # ── 직업과 고유 장치 ─────────────────────────────────────
    def jobs_for(self, player) -> list:
        exam_available = self.data.get("exam_doctor") is not None
        return job_rules.jobs_for(player, self.data["jobs"], exam_available=exam_available)

    def set_job(self, player, job_id: str) -> dict:
        jobs = self.jobs_for(player)
        job = next((j for j in jobs if j.get("id") == job_id), jobs[0])
        return job_rules.become(player, job)

    def set_business(self, player, business_id: str, cost: int = 0) -> None:
        biz = next((b for b in self.businesses if b["id"] == business_id), self.businesses[0])
        player.shop_type = dict(biz)
        if cost:
            player.add_money(-int(cost))

    def exam_question(self, player) -> dict:
        return exam_rules.next_question(
            self.data["exam_doctor"], player.exam_level, self.used_exam_ids, self.rng
        )

    def exam_time_limit(self, player) -> int:
        """10 + 지력 ÷ 10초 (+인강 패스 10초, +전설의 족보 5단계 보너스 5초)"""
        limit = exam_rules.time_limit(player.player_stats.get("지력", 0), player.lecture_pass)
        return limit + int(getattr(player, "exam_bonus_seconds", 0))

    def grade_exam(self, player, question: dict, answer) -> dict:
        player.exam_bonus_seconds = 0          # 족보 보너스 시간은 한 번만
        player.note("exam_tries")              # 인생 칭호: N수의 아이콘
        return exam_rules.grade(player, question, answer, scale=self.data["scale"])

    def retry_exam(self, player) -> bool:
        return exam_rules.retry(player)

    def give_up_exam(self, player) -> None:
        player.job_state = "none"
        player.player_job = None

    def gig_cards(self) -> list:
        self._last_gigs = gig_rules.draw_three(self.data["gigs"], self.rng)
        return self._last_gigs

    def take_gig(self, player, gig_id) -> None:
        if gig_id is None or gig_id == "rest":
            player.gig = "rest"
            return
        pool = self._last_gigs or _list_from(self.data["gigs"], "gigs")
        chosen = next((g for g in pool if g.get("id") == gig_id), None)
        player.gig = dict(chosen) if chosen else "rest"

    def settle_gig(self, player):
        return gig_rules.settle(player, self.roll_dice())

    def make_artwork(self, player) -> dict:
        return art_rules.make_artwork(player, self.data["art"], self.used_art_titles, self.rng)

    def place_artwork(self, player, artwork: dict, sell_id) -> dict:
        """작품을 작업실에 보관하거나(sell_id=None), 새 작품/기존 작품 중 하나를 판매한다."""
        if sell_id is None:
            player.artworks.append(artwork)
            return {
                "kind": "artwork",
                "name": f"작품 완성: {artwork['title']} ({artwork['grade']})",
                "description": f"작업실에 보관했습니다. (예상 판매가 {artwork['price']:,}만원)",
                "money": 0,
                "happiness": 0,
            }

        if sell_id == artwork["id"]:
            earned = player.add_money(int(artwork["price"]))
            return {
                "kind": "artwork",
                "name": f"작품 판매: {artwork['title']} ({artwork['grade']})",
                "description": f"새 작품을 바로 판매해 {earned:,}만원을 벌었습니다.",
                "money": earned,
                "happiness": 0,
            }

        for idx, existing in enumerate(player.artworks):
            if existing["id"] == sell_id:
                sold = player.artworks.pop(idx)
                player.artworks.append(artwork)
                earned = player.add_money(int(sold["price"]))
                return {
                    "kind": "artwork",
                    "name": f"작품 교체·판매: {sold['title']}",
                    "description": f"기존 작품을 {earned:,}만원에 팔고 '{artwork['title']}'({artwork['grade']})을 보관했습니다.",
                    "money": earned,
                    "happiness": 0,
                }

        player.artworks.append(artwork)
        return {
            "kind": "artwork",
            "name": f"작품 완성: {artwork['title']} ({artwork['grade']})",
            "description": "작업실에 보관했습니다.",
            "money": 0,
            "happiness": 0,
        }

    def retrospective(self, player) -> dict:
        return art_rules.retrospective(player)

    # ── 수입·투자 ───────────────────────────────────────────
    def apply_income(self, player, steps: int, dice_sum: int) -> dict:
        """{"money", "happiness", "event"(사업가 실적 카드 또는 None)}"""
        # 노년기: 연금
        if player.player_age >= 4:
            money, happy = income_rules.pension(player, steps, dice_sum=dice_sum)
            actual_m = player.add_money(money) if money else 0
            actual_h = player.add_happiness(happy) if happy else 0
            return {"money": actual_m, "happiness": actual_h, "event": None}

        # 사업가 실적 (성년기·중년기)
        if player.job_state == "employed" and self.job_id(player) == "business":
            biz = player.shop_type or self.businesses[0]
            perf = biz_rules.performance(biz, dice_sum, trend_id=self.trend, use_trend=True)
            perf["money"] = income_rules.with_promotion(player, perf["money"])   # 승진 +10%씩
            perf_m = player.add_money(perf["money"]) if perf["money"] else 0
            perf_h = player.add_happiness(perf["happiness"]) if perf["happiness"] else 0

            extra_m, extra_h = income_rules.turn_income(player, steps)
            m2 = player.add_money(extra_m) if extra_m else 0
            h2 = player.add_happiness(extra_h) if extra_h else 0

            event = dict(perf, money=perf_m, happiness=perf_h)
            return {"money": perf_m + m2, "happiness": perf_h + h2, "event": event}

        # 일반 직업 / 무직 / 의대생
        money, happy = income_rules.turn_income(player, steps)
        actual_m = player.add_money(money) if money else 0
        actual_h = player.add_happiness(happy) if happy else 0
        return {"money": actual_m, "happiness": actual_h, "event": None}

    def invest_ready(self, player) -> bool:
        return invest_rules.is_invest_turn(player)

    def invest(self, player, company_id: str, amount: int) -> dict:
        company = next(c for c in self.companies if c.id == company_id)
        return invest_rules.invest(player, company, amount)

    def settle_investments(self, player) -> list:
        events = []
        remaining = []
        for inv in player.investments:
            inv.turns_left -= 1
            if inv.turns_left <= 0:
                event = invest_rules.settle(player, inv, self.roll_dice(), scale=self.data["scale"])
                profit = int(event.get("profit", 0))
                if profit:
                    player.note("invest_gain" if profit > 0 else "invest_loss", abs(profit))
                events.append(event)
            else:
                remaining.append(inv)
        player.investments = remaining
        return events

    # ── 끝 ──────────────────────────────────────────────────
    def finish(self) -> None:
        """정산 안 된 투자의 원금을 돌려주고, 인생 그래프에 마지막 점수를 적는다"""
        for player in self.players:
            refund = sum(int(inv.amount) for inv in player.investments)
            if refund:
                player.add_money(refund)
            player.investments.clear()
        self._snapshot(self.round)

    # ── 결과 화면: 인생 그래프와 칭호 ──────────────────────────
    def _snapshot(self, label_round: int) -> None:
        scores = [p.score for p in self.players]
        if self.score_history and self.score_history[-1]["round"] == label_round:
            self.score_history[-1]["scores"] = scores
        else:
            self.score_history.append({"round": label_round, "scores": scores})

    def life_graph(self) -> dict:
        """결과 화면 '인생 그래프'용: {"names": [차례 순서], "rounds": [0, 1, ...], "scores": [[이름별 총점], ...]}"""
        return {"names": [p.player_name for p in self.players],
                "rounds": [h["round"] for h in self.score_history],
                "scores": [list(h["scores"]) for h in self.score_history]}

    def life_titles(self) -> dict:
        """결과 화면 '인생 칭호'용: {이름: [(칭호, 이유), ...]}"""
        return title_rules.titles(self.players)

    def ranking(self) -> list:
        """[{"name", "job", "money", "happiness", "score", "character", "is_npc"}, ...] 총점 순"""
        return score_rules.ranking(self.players)