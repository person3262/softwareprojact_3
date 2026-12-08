"""
controller/game_controller.py  —  [팀원 담당] 게임 진행

규칙 문서 '한 턴의 순서' 8단계를 이 순서대로 부른다.
  1 휴식 확인 → 2 주사위 → 3 국가고시(의대생) → 4 이동(출발 칸: 단계·직업·고유 장치)
  → 5 칸 효과 → 6 매 턴 수입 → 7 투자 → 8 다음 사람
"""
from __future__ import annotations

import random

from PyQt5.QtCore import QObject, QTimer

from common.constants import EXAM_LEVEL_NAMES, STAGES
from model.data_loader import load_all
from model.game_state import GameState, _list_from
from model.rules import business as biz_rules

ADULT, MIDDLE, OLD = 2, 3, 4
NPC_EVENT_MS = 1600


class GameController(QObject):
    def __init__(self, window, input_handler, npc, quick: bool = False, seed: int = None, fast: bool = False):
        super().__init__(window)
        self.window = window
        self.input = input_handler
        self.npc = npc
        self.quick = quick
        self.fast = fast
        self.rng = random.Random(seed)
        self.game = None                     # model.game_state.GameState
        self.finished_callback = None        # 자동 테스트용 콜백

        # 사용자가 먼저 누르는 버튼 (Input이 감지해서 시그널로 알려 준다)
        self.input.roll_requested.connect(self.roll)
        self.input.invest_requested.connect(self.human_invest)
        self.input.end_turn_requested.connect(self.next_player)

    # ── 도우미 ──────────────────────────────────────────────────
    def decider(self, player):
        """사람이면 Input, NPC면 NPC. 함수 이름·인자·반환값이 같아서 그대로 바꿔 끼운다."""
        return self.npc if player.is_npc else self.input

    def later(self, ms: int, fn) -> None:
        QTimer.singleShot(0 if self.fast else ms, fn)

    def show(self, player, event, keep_open: bool = False) -> None:
        """이벤트 카드 + 기록. NPC 차례 카드는 저절로 닫힌다 (keep_open이면 사람이 '확인'을 누를 때까지 둔다)."""
        if not event:
            return
        auto_close = NPC_EVENT_MS if player.is_npc and not keep_open else None
        self.window.show_event(event, player.player_name, auto_close)
        target = event.get("target_name")
        self.window.add_log(f"{player.player_name}: {event['name']}" + (f" → {target}" if target else ""))
        self.window.refresh(self.game.players)

    def hits_human(self, event: dict) -> bool:
        """남을 겨냥한 황금열쇠가 사람에게 쓰였는가 (그러면 NPC 차례라도 카드가 저절로 닫히지 않는다)"""
        name = event.get("target_name")
        return any(p.player_name == name and not p.is_npc for p in self.game.players) if name else False

    # ── 게임 시작 ───────────────────────────────────────────────
    def start(self, rows=None) -> None:
        """설정 창 → GameState 만들기 → 화면 초기화 → 첫 턴"""
        data = load_all()
        characters = _list_from(data["characters"], "characters")
        rows = rows or self.input.run_setup(characters, self.npc.choose_character)
        if rows is None:
            self.window.close()
            return

        self.game = GameState(rows, rng=random.Random(self.rng.random()), quick=self.quick)
        self.window.set_board(self.game.board_kinds)
        self.window.set_players(self.game.players)
        self.window.set_round(1)
        self.window.show_news(self.game.opening_news)
        self.window.set_trend(self.game.trend_label())
        self.later(300, self.start_turn)

    # ── 1 휴식 확인 ─────────────────────────────────────────────
    def start_turn(self) -> None:
        """1 휴식 확인. 사람이면 self.input.unlock(), NPC면 self.input.lock() 후 QTimer로 self.roll"""
        player = self.game.current_player()
        self.window.set_current_player(player)
        self.window.refresh(self.game.players)

        if player.skip_turns > 0:
            player.skip_turns -= 1
            self.window.add_log(f"{player.player_name}: 쉬는 턴 (수입 없음)")
            self.later(700, self.next_player)
            return

        self.game.start_turn(player)
        if player.is_npc:
            self.input.lock()
            self.later(self.npc.think_delay_ms(), self.roll)
        else:
            self.input.unlock()

    # ── 2 주사위 ────────────────────────────────────────────────
    def roll(self) -> None:
        """2 주사위 → self.window.show_dice(d1, d2, on_done=...) 애니메이션이 끝나면 다음 단계"""
        player = self.game.current_player()
        d1, d2 = self.game.roll_move(player)
        double = " 더블! (행운 칸이면 보상 2배)" if player.rolled_double else ""
        self.window.add_log(f"{player.player_name}: 주사위 {d1} + {d2}{double}")
        if self.fast:
            self.after_dice(d1, d2)
        else:
            self.window.show_dice(d1, d2, on_done=lambda: self.after_dice(d1, d2))

    def after_dice(self, d1: int, d2: int) -> None:
        player = self.game.current_player()
        if player.job_state == "student":
            self.exam(player)

        result = self.game.move(player, d1 + d2)
        done = lambda: self.after_move(player, result, d1 + d2)  # noqa: E731
        if self.fast:
            done()
        else:
            self.window.move_piece(player.player_id, result["from"], d1 + d2, on_done=done)

    # ── 3 국가고시 (의대생만) ───────────────────────────────────
    def exam(self, player) -> None:
        question = self.game.exam_question(player)
        level = player.exam_level
        limit = self.game.exam_time_limit(player)
        level_name = EXAM_LEVEL_NAMES[level]

        answer = self.decider(player).ask_exam_answer(player, question, limit, level_name)
        if player.is_npc:
            self.window.show_exam_npc(
                player.player_name, question, level, level_name, limit, answer, self.npc.think_delay_ms()
            )

        result = self.game.grade_exam(player, question, answer)
        self.show(player, result)
        if result["passed"]:
            return

        if level < 5 and self.decider(player).ask_retry_exam(player, level):
            self.game.retry_exam(player)
            return

        self.game.give_up_exam(player)
        self.choose_job(
            player,
            exclude=("doctor",),
            heading=f"{player.player_name}님, 의사 대신 다른 직업을 고르세요",
        )

    # ── 4 이동 뒤: 출발 칸 ──────────────────────────────────────
    def after_move(self, player, result: dict, dice_sum: int = None) -> None:
        """4 이동 뒤: 출발 칸을 지났으면 단계 상승·직업 선택·고유 장치 → 5 → 6 → 7"""
        if dice_sum is None:
            dice_sum = result["steps"]

        self.window.refresh(self.game.players)
        if result["passed_start"]:
            self.passed_start(player, result)

        if player.finished:
            self.window.add_log(f"{player.player_name}: 인생 완주! 차례에서 빠진다")
            self.later(500, self.next_player)
            return

        self.tile_effect(player)
        self.income(player, result["steps"], dice_sum)
        self.invest_step(player)

    def passed_start(self, player, result: dict) -> None:
        old, new = result["old_stage"], result["new_stage"]
        job_id = self.game.job_id(player)

        if player.finished:
            if job_id == "freelancer" and player.gig is not None:
                self.show(player, self.game.settle_gig(player))
            return

        if new != old:
            self.show(
                player,
                {
                    "kind": "info",
                    "name": f"{STAGES[new]} 진입!",
                    "description": f"{player.player_lap}바퀴째를 마쳤다.",
                },
            )

        if new == ADULT and old != ADULT:
            self.choose_job(player)
            return

        if new == MIDDLE and old != MIDDLE and player.job_state == "student":
            ev = dict(self.game.set_job(player, "freelancer"))
            ev["name"] = "국가고시 시간 초과... 프리랜서가 됐다"
            self.show(player, ev)
            self.choose_gig(player)
            return

        if new == OLD and old != OLD:
            if job_id == "freelancer":
                self.show(player, self.game.settle_gig(player))
            if job_id == "artist":
                art = self.game.make_artwork(player)
                player.artworks.append(art)
                self.show(player, self.game.retrospective(player))
            return

        if player.job_state != "employed":
            return

        if job_id == "business":
            self.switch_business(player)
        elif job_id == "freelancer":
            self.show(player, self.game.settle_gig(player))
            self.choose_gig(player)
        elif job_id == "artist":
            self.artwork(player)

    def choose_job(self, player, exclude=(), heading: str = "") -> None:
        job_id = self.decider(player).ask_job(
            player, self.game.jobs_for(player), exclude=exclude, heading=heading
        )
        self.show(player, self.game.set_job(player, job_id))
        self.after_job(player)

    def after_job(self, player) -> None:
        job_id = self.game.job_id(player)
        if job_id == "business":
            bid = self.decider(player).ask_business(
                player, self.game.businesses, self.game.trend, self.game.trend_rounds_left
            )
            self.game.set_business(player, bid)
            self.window.add_log(f"{player.player_name}: 업종 {player.shop_type['name']}")
        elif job_id == "freelancer":
            self.choose_gig(player)

    def switch_business(self, player) -> None:
        cost = int(self.game.settings.get("switch_cost", biz_rules.SWITCH_COST))
        bid = self.decider(player).ask_switch_business(
            player,
            self.game.businesses,
            self.game.business_id(player),
            self.game.trend,
            self.game.trend_rounds_left,
            cost,
        )
        if bid:
            self.game.set_business(player, bid, cost)
            self.show(
                player,
                {"kind": "business", "name": f"업종 변경: {player.shop_type['name']}", "money": -cost},
            )

    def choose_gig(self, player) -> None:
        rest_h = int(self.game.settings.get("rest_happiness", 50))
        gig_id = self.decider(player).ask_gig(player, self.game.gig_cards(), rest_h)
        self.game.take_gig(player, gig_id)
        gig_label = player.gig["name"] if isinstance(player.gig, dict) else "이번 바퀴는 쉰다"
        self.window.add_log(f"{player.player_name}: 의뢰 {gig_label}")

    def artwork(self, player) -> None:
        art = self.game.make_artwork(player)
        sell_id = self.decider(player).ask_artwork(player, art, list(player.artworks))
        self.show(player, self.game.place_artwork(player, art, sell_id))

    # ── 5 칸 효과 ───────────────────────────────────────────────
    def tile_effect(self, player) -> None:
        kind = self.game.board_kinds[player.player_position]
        if kind == "luck":
            used_card = self.game.take_card(player, "double_luck")
            event = self.resolve_choice(player, self.game.draw_event(player, "luck"))
            multiplier, reasons = self.game.luck_multiplier(player, used_card)     # 2배 카드·더블
            self.show(player, self.game.apply_event(player, event, multiplier, reasons))
            self.collect_gifts(player, event)
        elif kind == "badluck":
            template = self.game.draw_event(player, "badluck")
            card = self.game.card(player, "bad_to_good")
            if card and self.decider(player).ask_use_card(player, card, self.game.preview(player, template)):
                self.game.take_card(player, "bad_to_good")
                template = self.game.draw_event(player, "luck")
            template = self.resolve_choice(player, template)        # 불행 쪽 선택 이벤트도 고른다
            self.show(player, self.game.apply_event(player, template))
            self.collect_gifts(player, template)
        elif kind == "golden_key":
            drawn = self.game.draw_golden_key(player)
            if drawn.get("target"):                                 # 익명 제보·단톡방 박제
                drawn = self.target_card(player, drawn)
            self.show(player, drawn, keep_open=self.hits_human(drawn))   # 내가 당했으면 확인할 때까지
            self.window.refresh(self.game.players)
        elif kind == "shop":
            items = self.game.shop_items(player)
            index = self.decider(player).ask_shop(player, items, self.game.jobs_for(player))
            if index is not None:
                self.show(player, self.game.buy(player, items[index]))
            elif player.is_npc:                # NPC가 안 사도 상점에 들렀다는 걸 보여 준다 (예전엔 아무것도 안 떴다)
                self.show(player, {"kind": "shop", "name": "상점: 둘러보기만 했다",
                                   "description": "이번에는 아무것도 사지 않았어요."})
            else:
                self.window.add_log(f"{player.player_name}: 상점에서 그냥 나왔다")
        elif kind == "rest":
            player.skip_turns = 1
            self.show(
                player,
                {"kind": "info", "name": "휴식", "description": "다음 턴은 쉰다. 그 턴 수입은 없다."},
            )

    def collect_gifts(self, receiver, event: dict) -> None:
        """결혼·출산이면 다른 사람들이 봉투를 낸다 (규칙 문서: 축의금·돌잔치). 사람은 얼마 낼지 고르고 NPC는 성격대로."""
        kind = self.game.gift_kind(event)
        if kind is None:
            return
        title, question = self.game.gift_text(kind)
        title = f"{receiver.player_name}님 {title}"
        lines, total = [], 0
        for payer in self.game.gift_payers(receiver):
            options = self.game.gift_options(payer, kind)
            index = self.decider(payer).ask_gift(payer, title, question, options)
            index = max(0, min(len(options) - 1, int(index or 0)))
            amount = self.game.give_gift(payer, receiver, options[index])
            total += amount
            lines.append(f"{payer.player_name}: {options[index]['name']} {amount:,}만원")
        if lines:
            self.show(receiver, {"kind": "gift", "name": f"{title} +{total:,}만원",
                                 "description": f"봉투 {len(lines)}개가 모였다.", "money": total, "lines": lines})
            self.window.refresh(self.game.players)

    def target_card(self, player, drawn: dict) -> dict:
        """남을 겨냥하는 황금열쇠: 익명 제보는 1등에게 자동, 단톡방 박제는 누구에게 쓸지 묻는다"""
        card = drawn["card"]
        candidates = self.game.target_candidates(player)
        if not candidates:
            return self.game.apply_target_card(player, card, None)
        if drawn["target"] == "leader":
            target = candidates[0]
        else:
            index = self.decider(player).ask_target(player, drawn["name"], card.get("question", "누구에게 쓸까?"),
                                                    candidates)
            target = candidates[max(0, min(len(candidates) - 1, int(index or 0)))]
        return self.game.apply_target_card(player, card, target)

    def resolve_choice(self, player, event: dict) -> dict:
        """선택 이벤트('지갑을 주웠다')면 가진다·돌려준다 중 하나를 묻고, 고른 효과로 바꾼 이벤트를 돌려준다."""
        if not event.get("choices"):
            return event
        options = self.game.choice_options(player, event)
        index = self.decider(player).ask_choice(player, event.get("name", ""), event.get("text", ""), options)
        return self.game.with_choice(event, index)

    # ── 6 매 턴 수입 ────────────────────────────────────────────
    def income(self, player, steps: int, dice_sum: int) -> None:
        result = self.game.apply_income(player, steps, dice_sum)
        if result["event"]:
            self.show(player, result["event"])
        if result["money"] or result["happiness"]:
            self.window.show_income(player.player_id, result["money"], result["happiness"])
        self.window.refresh(self.game.players)

    # ── 7 투자 ──────────────────────────────────────────────────
    def invest_step(self, player) -> None:
        for event in self.game.settle_investments(player):
            self.show(player, event)

        can_invest = self.game.invest_ready(player)
        if player.is_npc:
            if can_invest:
                choice = self.npc.ask_invest(player, self.game.companies, self.game.players)
                if choice:
                    self.show(player, self.game.invest(player, choice["company_id"], choice["amount"]))
            self.later(400, self.next_player)
        else:
            # 사람은 결과를 본 뒤 '턴 마치기'(Space·Enter 키도 됨)를 눌러야 다음 사람에게 넘어간다.
            # 투자 기회 턴이면 '투자하기' 버튼도 함께 켜진다.
            self.input.unlock_actions(can_invest)

    def human_invest(self) -> None:
        player = self.game.current_player()
        choice = self.input.ask_invest(player, self.game.companies, self.game.players)
        if choice:
            self.show(player, self.game.invest(player, choice["company_id"], choice["amount"]))
        self.input.unlock_actions(False)

    # ── 8 다음 사람 ─────────────────────────────────────────────
    def next_player(self) -> None:
        self.input.lock()
        for headline in self.game.next_turn():
            self.window.show_news(headline)
            self.window.set_trend(self.game.trend_label())

        self.window.set_round(self.game.round)
        if self.game.is_over():
            self.game_over()
            return
        self.later(250, self.start_turn)

    def game_over(self) -> None:
        self.game.finish()
        self.window.refresh(self.game.players)
        again = self.window.show_result(self.game.ranking(), self.game.life_graph(), self.game.life_titles())
        if self.finished_callback:
            self.finished_callback(self.game)
            return
        if again:
            self.start()
        else:
            self.window.close()