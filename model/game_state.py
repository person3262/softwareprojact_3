"""
model/game_state.py  —  [팀원 담당] 게임 한 판의 상태 = Controller가 부르는 Model 창구

Controller는 이 객체의 함수만 부르고, 규칙 계산은 rules/ 의 함수에 맡긴다.
함수 이름은 dev_stub/fake_model.py(FakeGame)와 비슷하게 맞춰 두었다 → 대역과 바꿔 끼우기 쉽다.
돌려주는 '이벤트 dict'는 그대로 window.show_event(event)에 넘긴다. (역할 분담 문서 › 함수 약속)
"""
import random

from common.constants import LAPS_PER_STAGE, STAGES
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
    gig as gig_rules,
    golden_key as key_rules,
    income as income_rules,
    invest as invest_rules,
    jobs as job_rules,
    score as score_rules,
    shop as shop_rules,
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
        self.settings = self.data["settings"]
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
                    money=start_money,
                    happiness=start_happiness,
                )
            )

        # 보드 · 주사위 · 기본 회사
        board_kinds = _list_from(self.data["board"], "board")
        self.board = Board(board_kinds)
        self.dice = Dice(self.rng)
        self.turn_index = 0
        self.round = 1

        self.companies = [
            Company(c["id"], c["name"], c["type"], c["ratios_x10"])
            for c in _list_from(self.data["companies"], "companies")
        ]

        # 사업가 유행
        trend_rounds = int(self.settings.get("trend_rounds", biz_rules.TREND_ROUNDS))
        self.trend_manager = biz_rules.Trend(self.data["business"], rng=self.rng, rounds=trend_rounds)
        self.trend_headline = self.trend_manager.start()
        self.trend = self.trend_manager.current
        self.trend_rounds_left = self.trend_manager.rounds_left

        # 판 전체에서 중복 방지용 상태 (국가고시 문제, 예술가 작품 제목)
        self.used_exam_ids = set()
        self.used_art_titles = set()

    # ── 차례 (규칙 문서: 한 턴의 순서) ─────────────────────────
    def current_player(self):
        return self.players[self.turn_index]

    def start_turn(self, player) -> None:
        """자기 턴 시작 처리 (성년기부터 센 턴 수 +1 등)"""
        if player.stage >= 2 and not player.finished:
            player.adult_turns = getattr(player, "adult_turns", 0) + 1

    def roll_dice(self) -> tuple:
        return self.dice.roll()

    def _stage_for_lap(self, lap: int) -> int:
        acc = 0
        for idx, need in enumerate(self.laps_per_stage):
            acc += need
            if lap < acc:
                return idx
        return len(STAGES) - 1

    def move(self, player, steps: int) -> dict:
        """말을 옮기고 {"from", "steps", "passed_start", "old_stage", "new_stage"}를 돌려준다.
        출발 칸을 지나면 바퀴 수 +1, 단계 상승, 노년기를 마치면 player.finished = True"""
        old_pos = player.position
        old_stage = player.stage
        new_pos, passed_start = self.board.move(old_pos, steps)
        player.position = new_pos

        if passed_start:
            player.lap += 1
            if player.lap >= self.total_laps:
                player.stage = len(STAGES) - 1
                player.finished = True
            else:
                player.stage = self._stage_for_lap(player.lap)

        return {
            "from": old_pos,
            "to": new_pos,
            "steps": steps,
            "passed_start": passed_start,
            "old_stage": old_stage,
            "new_stage": player.stage,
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
            self.round += 1
            headlines = self.trend_manager.end_round()
            self.trend = self.trend_manager.current
            self.trend_rounds_left = self.trend_manager.rounds_left
        return headlines

    def is_over(self) -> bool:
        return all(p.finished for p in self.players)

    # ── 칸 효과 ──────────────────────────────────────────────
    def land(self, player) -> dict:
        """지금 칸의 효과 (board.tile_at(...).on_land). 상점·카드 사용처럼 물어볼 것이 있으면
        Controller가 먼저 묻고 아래 함수들을 부른다."""
        tile = self.board.tile_at(player.position)
        return tile.on_land(player, self)

    def draw_event(self, player, kind: str) -> dict:
        """행운/불행 이벤트를 하나 뽑는다 (아직 적용 전). rules/events.py"""
        return event_rules.draw_event(
            player, kind, self.data["events"], self.data["scale"], rng=self.rng
        )

    def apply_event(self, player, event: dict, multiplier: int = 1) -> dict:
        """이벤트를 적용하고 화면용 이벤트 dict를 돌려준다 (불행이면 base_money, reduce_percent 등 포함)"""
        return event_rules.apply_event(
            player, event, self.data["scale"], multiplier=multiplier, rng=self.rng
        )

    def draw_golden_key(self, player) -> dict:
        return key_rules.draw_card(
            player, self.data["golden_keys"], self.data["scale"], self.dice, rng=self.rng
        )

    def shop_items(self, player) -> list:
        return shop_rules.items_for(player, self.data["shop"], self.data["scale"])

    def buy(self, player, item: dict) -> dict:
        return shop_rules.buy(player, item)

    # ── 직업과 고유 장치 ─────────────────────────────────────
    def jobs_for(self, player) -> list:
        """직업 목록 (평범이는 조건 -10을 적용해서). Input/NPC ask_job에 그대로 넘긴다."""
        exam_available = self.data.get("exam_doctor") is not None
        return job_rules.jobs_for(player, self.data["jobs"], exam_available=exam_available)

    def set_job(self, player, job_id: str) -> dict:
        return job_rules.set_job(player, job_id, self.data["jobs"])

    def exam_question(self, player) -> dict:
        return exam_rules.draw_question(
            player, self.data["exam_doctor"], self.used_exam_ids, rng=self.rng
        )

    def exam_time_limit(self, player) -> int:
        return exam_rules.time_limit(player)

    def grade_exam(self, player, question: dict, answer) -> dict:
        """answer: 1~4 또는 None(시간 초과). 반환 이벤트 dict에 "passed": True/False"""
        return exam_rules.grade(player, question, answer)

    def business_result(self, player, dice_sum: int) -> dict:
        biz_list = _list_from(self.data["business"], "businesses")
        biz = next((b for b in biz_list if b["id"] == player.business), biz_list[0])
        use_trend = player.stage < 4  # 노년기 연금은 유행 보정 없음
        return biz_rules.performance(biz, dice_sum, trend_id=self.trend, use_trend=use_trend)

    def gig_cards(self) -> list:
        return gig_rules.draw_cards(self.data["gigs"], rng=self.rng)

    def settle_gig(self, player) -> dict:
        return gig_rules.settle(player, self.dice)

    def make_artwork(self, player) -> dict:
        return art_rules.create_artwork(
            player, self.data["art"], self.dice, self.used_art_titles, rng=self.rng
        )

    def place_artwork(self, player, artwork: dict, sell_id) -> dict:
        return art_rules.place_artwork(player, artwork, sell_id)

    # ── 수입·투자 ───────────────────────────────────────────
    def apply_income(self, player, steps: int, dice_sum: int) -> dict:
        """{"money", "happiness", "event"(사업가 실적 카드 또는 None)}"""
        return income_rules.apply_income(
            player, steps, dice_sum, self.data["business"], trend_id=self.trend
        )

    def invest_ready(self, player) -> bool:
        interval = int(self.settings.get("invest_interval", 5))
        return invest_rules.is_ready(player, interval=interval)

    def invest(self, player, company_id: str, amount: int) -> dict:
        company = next(c for c in self.companies if c.id == company_id)
        turns = int(self.settings.get("invest_turns", 5))
        return invest_rules.invest(player, company, amount, turns_left=turns)

    def settle_investments(self, player) -> list:
        return invest_rules.settle(player, self.dice, self.data["scale"])

    # ── 끝 ──────────────────────────────────────────────────
    def finish(self) -> None:
        """정산 안 된 투자의 원금을 돌려준다"""
        for player in self.players:
            invest_rules.refund_all(player)

    def ranking(self) -> list:
        """[{"name", "job", "money", "happiness", "score", "character", "is_npc"}, ...] 총점 순"""
        return score_rules.ranking(self.players)