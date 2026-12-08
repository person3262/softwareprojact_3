"""재미 요소 (2026-12-08): 더블, 풍자 선택 이벤트, 축의금·돌잔치, 남을 겨냥하는 황금열쇠, NPC 성격, 인생 칭호·그래프"""
import random
import time
import unittest

from tests.helpers import app
from PyQt5.QtCore import Qt, QTimer, QPoint, QEvent
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication, QLabel

from view import Window
from view.dialogs.result import ResultDialog
from user_input import Input
from npc import NPC
import controller.game_controller as gc_module
from controller.game_controller import GameController
from model.data_loader import load_all
from model.game_state import GameState
from model.rules import titles as title_rules
from model.rules.scale import value as scale_value

DATA = load_all()
CHARS = [c["id"] for c in DATA["characters"]["characters"]]
TABLE = DATA["scale"]["scale"]
EVENTS = {e["id"]: e for e in DATA["events"]["events"]}
CARDS = {c["id"]: c for c in DATA["golden_keys"]["golden_keys"]}


def new_game(rows=None, seed=1):
    rows = rows or [("정민", False), ("알파", True), ("베타", True), ("감마", True)]
    return GameState([{"name": n, "is_npc": npc, "character_id": CHARS[i % 4]} for i, (n, npc) in enumerate(rows)],
                     rng=random.Random(seed))


def quiet_window():
    """모달 창이 테스트를 멈추지 않게 show_* 창을 기록만 하는 가짜로 바꾼 Window"""
    w = Window()
    shown = []
    for name in ("show_event", "show_exam_npc", "show_message", "show_warning", "show_error"):
        setattr(w.popup_view, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    w.popup_view.show_result = lambda ranking, *rest, **kw: False
    return w, shown


def quiet_controller(game):
    """창은 띄우지 않고 기록만 하는 Controller (fast)"""
    w, shown = quiet_window()
    c = GameController(w, Input(w), NPC(random.Random(3)), seed=3, fast=True)
    c.game = game
    w.set_board(game.board_kinds)
    w.set_players(game.players)
    return c, w, shown


def plain(player, age=2):
    """특성(범생이 지력 1.5배, 감성러 행복 1.1배)을 빼고 계산하려고 평범이로"""
    player.player_character = {"name": "평범이"}
    player.player_age = age
    return player


class TestDouble(unittest.TestCase):
    def test_double_makes_luck_bigger(self):
        g = new_game()
        p = plain(g.players[0], age=0)
        g.roll_dice = lambda: (3, 3)
        self.assertEqual(g.roll_move(p), (3, 3))
        self.assertTrue(p.rolled_double)
        self.assertEqual(p.record["double"], 1)
        self.assertEqual(g.luck_multiplier(p, used_card=False)[0], 2)
        self.assertEqual(g.luck_multiplier(p, used_card=True)[0], 3)        # '행운 보상 2배' 카드와 겹치면 3배
        coin = EVENTS["K-L5"]                                                 # 돈 +조금 (유아기 10만원)
        mult, reasons = g.luck_multiplier(p, used_card=False)
        result = g.apply_event(p, coin, mult, reasons)
        self.assertEqual(result["money"], 2 * scale_value(TABLE, "유아기", "money", "+조금"))
        self.assertIn("더블 보너스! 행운 보상이 커졌다", result["lines"])

    def test_not_double(self):
        g = new_game()
        p = g.players[0]
        g.roll_dice = lambda: (2, 5)
        g.roll_move(p)
        self.assertFalse(p.rolled_double)
        self.assertEqual(g.luck_multiplier(p, used_card=False), (1, []))


class TestChoiceEvents(unittest.TestCase):
    def test_new_choice_events(self):
        chosen = [e for e in DATA["events"]["events"] if e.get("choices")]
        self.assertEqual(len(chosen), 11)                                    # 지갑 + 풍자 10개
        stages = {e["stage"] for e in chosen}
        self.assertEqual(stages, {"유아기", "청년기", "성년기", "중년기", "노년기"})
        g = new_game()
        for e in chosen:
            p = g.players[0]
            p.player_age = ["유아기", "청년기", "성년기", "중년기", "노년기"].index(e["stage"])
            options = g.choice_options(p, e)
            self.assertEqual(len(options), 2, e["id"])
            self.assertTrue(all(o["money"] or o["happiness"] or o["stats"] for o in options), e["id"])

    def test_happy_npc_chooses_differently(self):
        """부장님의 주말 등산: 보통은 '따라간다'(돈), 행복파는 '선약이 있다'(행복)"""
        g = new_game()
        event = EVENTS["X-A-C1"]
        npc = NPC(random.Random(1))
        p = plain(g.players[1])
        options = g.choice_options(p, event)
        p.npc_style = ""
        self.assertEqual(npc.ask_choice(p, event["name"], event["text"], options), 0)
        p.npc_style = "행복파"
        self.assertEqual(npc.ask_choice(p, event["name"], event["text"], options), 1)

    def test_badluck_choice_is_asked(self):
        """불행 칸의 선택 이벤트도 고르게 한다 (예전에는 불행 칸에서 선택지를 묻지 않았다)"""
        g = new_game([("알파", True), ("베타", True)])
        c, w, shown = quiet_controller(g)
        p = plain(g.players[0])
        p.player_position = g.board_kinds.index("badluck")
        g.draw_event = lambda player, kind: EVENTS["X-A-C2"]
        asked = []
        c.npc.ask_choice = lambda *a, **k: asked.append(a[1]) or 1           # '차단한다'
        c.tile_effect(p)
        self.assertEqual(asked, ["코인 리딩방 초대 문자"])
        events = [s[1][0] for s in shown if s[0] == "show_event"]
        self.assertEqual(events[-1]["name"], "코인 리딩방 초대 문자: 차단한다")
        w.close()


class TestGifts(unittest.TestCase):
    def test_wedding_gifts_by_style(self):
        """정민 결혼 → 알파(모험가) 조금만, 베타(안정형) 적당히, 감마(행복파) 넉넉히 → 정민 +1,700만원 (성년기)"""
        g = new_game()
        c, w, shown = quiet_controller(g)
        for p in g.players:
            plain(p)
        me = g.players[0]
        before = {p.player_name: (p.player_money, p.player_happiness) for p in g.players}
        c.collect_gifts(me, EVENTS["X-A-L2"])                               # 결혼
        small, middle, big = (scale_value(TABLE, "성년기", "money", w_) for w_ in ("-조금", "-적당히", "-많이"))
        self.assertEqual(me.player_money - before["정민"][0], -(small + middle + big))
        self.assertEqual(g.players[1].player_money - before["알파"][0], small)
        self.assertEqual(g.players[2].player_money - before["베타"][0], middle)
        self.assertEqual(g.players[3].player_money - before["감마"][0], big)
        self.assertLess(g.players[1].player_happiness, before["알파"][1])     # 조금만 내면 눈치
        self.assertGreater(g.players[3].player_happiness, before["감마"][1])  # 넉넉히 내면 뿌듯
        event = [s[1][0] for s in shown if s[0] == "show_event"][-1]
        self.assertEqual(event["kind"], "gift")
        self.assertEqual(me.record["gift_received"], -(small + middle + big))
        w.close()

    def test_human_payer_is_asked_and_finished_players_skip(self):
        g = new_game([("알파", True), ("정민", False), ("베타", True)])
        c, w, shown = quiet_controller(g)
        w.popup_view.ask_choice = lambda title, question, options, **kw: 2     # 사람: 넉넉히
        g.players[2].finished = True                                          # 노년기를 마친 사람은 안 낸다
        bride = g.players[0]
        before = (g.players[1].player_money, g.players[2].player_money)
        c.collect_gifts(bride, EVENTS["X-M-L3"])                              # 출산 → 돌잔치
        self.assertLess(g.players[1].player_money, before[0])
        self.assertEqual(g.players[2].player_money, before[1])
        w.close()


class TestTargetCards(unittest.TestCase):
    def test_anonymous_report_hits_leader(self):
        g = new_game()
        c, w, shown = quiet_controller(g)
        for p in g.players:
            plain(p)
        me, leader = g.players[0], g.players[2]
        leader.player_money = 9000
        g.golden_deck = [dict(CARDS["anon_report"])]
        me.player_position = g.board_kinds.index("golden_key")
        happy = me.player_happiness
        c.tile_effect(me)
        self.assertEqual(leader.player_money, 9000 + scale_value(TABLE, "성년기", "money", "-적당히"))
        self.assertGreater(me.player_happiness, happy)
        self.assertEqual(leader.record["reported"], 1)
        event = [s[1][0] for s in shown if s[0] == "show_event"][-1]
        self.assertIn("베타", event["description"])
        w.close()

    def test_chat_expose_human_chooses_target(self):
        g = new_game()
        c, w, shown = quiet_controller(g)
        for p in g.players:
            plain(p)
            p.player_happiness = 300                                          # 0 밑으로 안 내려가게 넉넉히
        me = g.players[0]
        g.golden_deck = [dict(CARDS["chat_expose"])]
        me.player_position = g.board_kinds.index("golden_key")
        candidates = g.target_candidates(me)
        w.popup_view.ask_choice = lambda title, question, options, **kw: 1     # 두 번째 사람
        target = candidates[1]
        before = target.player_happiness
        c.tile_effect(me)
        self.assertEqual(target.player_happiness, before + scale_value(TABLE, "성년기", "happiness", "-적당히"))
        self.assertEqual(me.record["expose_used"], 1)
        w.close()

    def test_card_aimed_at_human_waits_for_ok(self):
        """NPC가 사람에게 단톡방 박제를 쓰면 카드가 저절로 닫히지 않고, 기록에 누구에게 썼는지 남는다"""
        g = new_game([("알파", True), ("정민", False), ("베타", True)])
        c, w, shown = quiet_controller(g)
        logs = []
        w.add_log = logs.append
        npc_player, human = g.players[0], g.players[1]
        human.player_money = 9000                                             # 총점 1등 → NPC가 고른다
        npc_player.player_position = g.board_kinds.index("golden_key")
        g.golden_deck = [dict(CARDS["chat_expose"]), dict(CARDS["anon_report"])]
        c.tile_effect(npc_player)                                             # 덱 맨 뒤(익명 제보)부터
        c.tile_effect(npc_player)
        cards = [s[1] for s in shown if s[0] == "show_event"]
        self.assertEqual([a[0]["target_name"] for a in cards], ["정민", "정민"])
        self.assertEqual([a[2] for a in cards], [None, None])                 # 둘 다 사람이 '확인'을 눌러야 닫힌다
        self.assertTrue(all("→ 정민" in line for line in logs if "황금열쇠" in line))
        g.players[2].player_money = 99999                                     # 이번엔 NPC가 당하면 저절로 닫힌다
        g.golden_deck = [dict(CARDS["anon_report"])]
        c.tile_effect(npc_player)
        self.assertEqual([s[1] for s in shown if s[0] == "show_event"][-1][2], gc_module.NPC_EVENT_MS)
        w.close()

    def test_gift_dialog_names_the_payer(self):
        """여럿이 한 컴퓨터로 할 때: 봉투 창 질문 앞에 내는 사람 이름"""
        w = Window()
        asked = []
        w.popup_view.ask_choice = lambda title, question, options, **kw: asked.append((title, question, kw)) or None
        g = new_game([("정민", False), ("하늘", False)])
        index = Input(w).ask_gift(g.players[1], "정민님 결혼식 축의금", "봉투에 얼마를 넣을까?",
                                  g.gift_options(g.players[1], "marry"))
        self.assertEqual(index, 1)                                            # 그냥 닫으면 적당히
        self.assertEqual(asked, [("정민님 결혼식 축의금", "하늘님, 봉투에 얼마를 넣을까?", {"primary": 1})])   # 노란 버튼도 적당히
        w.close()

    def test_npc_targets_top_score_and_nobody_left(self):
        g = new_game([("알파", True), ("베타", True), ("감마", True)])
        npc = NPC(random.Random(1))
        g.players[2].player_money = 50000
        candidates = g.target_candidates(g.players[0])
        self.assertIs(candidates[npc.ask_target(g.players[0], "", "", candidates)], g.players[2])
        for p in g.players[1:]:
            p.finished = True
        result = g.apply_target_card(g.players[0], CARDS["chat_expose"], None)
        self.assertEqual((result["money"], result["happiness"]), (0, 0))


class TestNpcStyles(unittest.TestCase):
    def test_styles_given_in_order_to_npcs_only(self):
        g = new_game()
        self.assertEqual([p.npc_style for p in g.players], ["", "모험가", "안정형", "행복파"])

    def test_invest_gift_and_insurance_by_style(self):
        g = new_game()
        npc = NPC(random.Random(1))
        adventurer, steady, happy = g.players[1], g.players[2], g.players[3]
        for p in (adventurer, steady, happy):
            plain(p)
            p.player_money = 5200
            p.job_state = "employed"
        bet = npc.ask_invest(adventurer, g.companies, g.players)
        safe = npc.ask_invest(steady, g.companies, g.players)
        self.assertEqual(bet["amount"], (5200 - 200) * 50 // 100 // 10 * 10)        # 모험가: 비상금 200, 절반을 코인에
        self.assertEqual(next(c for c in g.companies if c.id == bet["company_id"]).type, "gamble")
        self.assertEqual(safe["amount"], (5200 - 1000) * 20 // 100 // 10 * 10)       # 안정형: 비상금 1,000, 20%만
        self.assertEqual(next(c for c in g.companies if c.id == safe["company_id"]).type, "stable")
        options = [{"name": "조금만"}, {"name": "적당히"}, {"name": "넉넉히"}]
        self.assertEqual([npc.ask_gift(p, "", "", options) for p in (adventurer, steady, happy)], [0, 1, 2])
        items = g.shop_items(adventurer)
        self.assertIsNone(npc.ask_shop(adventurer, items))                    # 모험가는 보험을 안 든다
        self.assertIsNotNone(npc.ask_shop(steady, items))

    def test_happy_style_prefers_artist(self):
        g = new_game()
        npc = NPC(random.Random(1))
        p = g.players[3]
        p.player_stats = {"지력": 70, "체력": 40, "센스": 70}                # 의사·예술가 둘 다 된다
        jobs = DATA["jobs"]["jobs"]
        chosen = {}
        for style in ("", "모험가", "안정형", "행복파"):
            p.npc_style = style
            chosen[style] = npc.ask_job(p, jobs)
        self.assertEqual(chosen, {"": "doctor", "모험가": "doctor", "안정형": "doctor", "행복파": "artist"})


class TestTitlesAndGraph(unittest.TestCase):
    def test_titles(self):
        g = new_game()
        for p in g.players:                     # 돈·행복이 같으면 '돈은 많은데…' 같은 칭호는 없다
            p.player_money, p.player_happiness = 1000, 50
        a, b, c, d = g.players
        a.record.update(badluck=5, exam_tries=3)
        b.record.update(badluck=2, gift_given=1200)
        c.children = 3
        c.married = True
        titles = title_rules.titles(g.players)
        self.assertEqual([t for t, _ in titles["정민"]], ["삼수의 아이콘", "파란만장"])
        self.assertIn("인싸 하객", [t for t, _ in titles["알파"]])
        self.assertIn("다둥이 부모", [t for t, _ in titles["베타"]])
        self.assertEqual(titles["감마"], [title_rules.DEFAULT_TITLE])

    def test_graph_follows_rounds_to_final_scores(self):
        app()
        w, shown = quiet_window()
        c = GameController(w, Input(w), NPC(random.Random(3)), quick=True, seed=5, fast=True)
        done = {}
        c.finished_callback = lambda game: done.setdefault("game", game)
        c.start([{"name": n, "is_npc": True, "character_id": CHARS[i]} for i, n in enumerate(("알파", "베타"))])
        end = time.time() + 30
        while "game" not in done and time.time() < end:
            app().processEvents()
        self.assertIn("game", done, "게임이 끝나지 않았다")
        g = done["game"]
        graph = g.life_graph()
        self.assertEqual(graph["rounds"][0], 0)
        self.assertEqual(graph["rounds"], sorted(set(graph["rounds"])))
        self.assertEqual(graph["scores"][-1], [p.score for p in g.players])
        w.close()

    def test_result_tabs_and_hover(self):
        app()
        graph = {"names": ["정민", "알파"], "rounds": [0, 1, 2, 3], "scores": [[100, 100], [300, 250], [900, 400], [1200, 1500]]}
        titles = {"정민": [("파란만장", "불행 카드 5장")], "알파": [title_rules.DEFAULT_TITLE]}
        ranking = new_game([("정민", False), ("알파", True)]).ranking()
        dlg = ResultDialog(ranking, graph=graph, titles=titles)
        self.assertEqual([b.text() for b in dlg.tab_buttons], ["순위", "인생 그래프", "인생 칭호"])
        dlg.show()
        dlg.show_page(1)
        for _ in range(5):
            app().processEvents()
        rect = dlg.graph._plot_rect()
        pos = QPoint(int(rect.right()) - 2, int(rect.center().y()))
        app().sendEvent(dlg.graph, QMouseEvent(QEvent.MouseMove, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        self.assertEqual(dlg.graph.hover, 3)                                  # 가장 가까운 라운드에 붙는다
        dlg.close()
        plain_dlg = ResultDialog(ranking)                                     # 데이터가 없으면 탭 없이 예전 모양
        self.assertEqual(plain_dlg.tab_buttons, [])


class TestPanelWidth(unittest.TestCase):
    def test_npc_card_fits_when_scrollbar_shows(self):
        """NPC 성격·긴 이름·'내 차례'가 한꺼번에 있어도 카드가 상태창(400px, 4명이라 세로 스크롤바가 생기면 390px)을
        넘지 않는다. 예전에는 10글자 NPC의 차례에 420px, 'NPC 모험가'를 첫 줄에 넣었을 때 398px이 되어 가로 스크롤바가 생겼다."""
        app()
        from view.panel_view import PanelView
        g = new_game([("가나다라마바사아자차", True), ("WWWWWWWWWW", True), ("김철수영희민수", True), ("정민", False)])
        panel = PanelView()
        panel.set_players(g.players)
        jobs = [None] + DATA["jobs"]["jobs"]
        worst = 0
        for (money, happy), job in [(m, j) for m in ((-5432, -84), (81234, 2345), (4873, 544)) for j in jobs]:
            for age, finished in ((0, False), (2, False), (3, False), (4, True)):
                for p in g.players:
                    p.player_job = dict(job) if job else None
                    p.player_age, p.finished = age, finished
                    p.player_money, p.player_happiness = money, happy      # 빚 5천만원 ~ 8억 1,234만원
                for current in g.players:
                    panel.update_players(g.players)
                    panel.set_current_player(current)
                    worst = max(worst, panel.minimumSizeHint().width())
        self.assertLessEqual(worst, 390, f"가장 넓을 때 {worst}px")
        self.assertEqual([c.style_chip.text() for c in panel.cards.values()][:3], ["모험가", "안정형", "행복파"])


class TestLongQuestion(unittest.TestCase):
    def test_wrapped_question_is_not_cut(self):
        """두 줄로 꺾이는 질문(풍자 선택 이벤트의 설명)이 반쯤 가려지지 않는다"""
        app()
        w = Window()
        w.show()
        question = EVENTS["X-A-C2"]["text"]
        seen = {}

        def check():
            dlg = QApplication.activeModalWidget()
            label = next(x for x in dlg.findChildren(QLabel) if x.text() == question)
            seen["ok"] = label.height() >= label.heightForWidth(label.width())
            dlg.reject()
        QTimer.singleShot(600, check)
        w.popup_view.ask_choice("코인 리딩방 초대 문자", question, [{"name": "들어가 본다", "money": -500},
                                                               {"name": "차단한다", "happiness": -20}])
        self.assertTrue(seen.get("ok"))
        w.close()


if __name__ == "__main__":
    unittest.main()
