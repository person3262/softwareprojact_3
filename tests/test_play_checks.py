"""플레이 점검(2026-12-07)에서 찾은 문제들

- '대회 입상'의 능력치(무작위) +적당히가 적용되지 않았다 (random_stat)
- '한 판 더!'로 다시 시작해도 지난 판 기록이 남았다
- 창 높이가 800보다 낮으면 키 안내 줄 때문에 주사위와 버튼이 겹쳤다
- 고르는 창(상점·직업·시험·투자·선택·확인·결과)에서 Space·Enter 한 번에 첫 보기가 골라졌다
- 10글자 이름이면 오른쪽 상태창 카드가 잘렸다
"""
import random
import unittest

from tests.helpers import app
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from view import Window
from view.dialogs.job import ExamDialog
from model.game_state import GameState
from model.data_loader import load_all
from model.rules.scale import value as scale_value
from common.constants import STAT_NAMES

DATA = load_all()
CHARS = [c["id"] for c in DATA["characters"]["characters"]]


def new_game(names=("정민", "알파"), seed=1):
    rows = [{"name": n, "is_npc": i > 0, "character_id": CHARS[i % len(CHARS)]} for i, n in enumerate(names)]
    return GameState(rows, rng=random.Random(seed))


class TestRandomStatEvent(unittest.TestCase):
    def test_contest_prize_raises_one_random_stat(self):
        """'대회 입상': 돈 +조금, 행복 +적당히, 능력치(무작위) +적당히 (규칙 문서 이벤트 표)"""
        event = next(e for e in DATA["events"]["events"] if e["id"] == "Y-L4")
        table = DATA["scale"]["scale"]
        expected = scale_value(table, "청년기", "stat", "+적당히")
        seen = set()
        for seed in range(12):
            g = new_game(names=("정민",), seed=seed)
            p = g.players[0]
            p.player_character = {"name": "평범이"}     # 범생이 지력 1.5배 같은 특성은 빼고 본다
            p.player_age = 1
            before = dict(p.player_stats)
            result = g.apply_event(p, event)
            raised = {s: p.player_stats[s] - before[s] for s in STAT_NAMES if p.player_stats[s] != before[s]}
            self.assertEqual(len(raised), 1, f"능력치 하나만 올라야 한다: {raised}")
            self.assertEqual(list(raised.values())[0], expected)
            self.assertEqual(result["stats"], raised)
            seen |= set(raised)
        self.assertGreater(len(seen), 1, "무작위로 골라야 한다")


class TestWindowChecks(unittest.TestCase):
    def setUp(self):
        app()
        self.w = Window()
        self.w.show()

    def tearDown(self):
        self.w.close()

    def test_new_game_clears_log(self):
        g = new_game()
        self.w.set_players(g.players)
        self.w.add_log("지난 판 기록")
        self.w.set_players(g.players)                      # '한 판 더!' → 새 판
        self.assertEqual(self.w.panel_view.log_box.toPlainText(), "")

    def test_key_hint_never_squeezes_dice(self):
        g = new_game()
        self.w.set_board(g.board_kinds)
        self.w.set_players(g.players)
        self.w.set_current_player(g.players[0])
        self.w.set_roll_enabled(True)
        dice = self.w.dice_view
        for height, hint_shown in ((900, True), (self.w.minimumHeight(), False), (900, True)):
            self.w.resize(1400, height)
            for _ in range(20):
                app().processEvents()
            self.assertGreaterEqual(dice.height(), dice.sizeHint().height(), f"창 높이 {height}에서 겹침")
            self.assertEqual(not dice.key_hint.isHidden(), hint_shown)

    def test_ten_letter_names_fit_side_panel(self):
        g = new_game(names=("가나다라마바사아자차", "WWWWWWWWWW", "알파", "아주긴이름의엔피씨다"))
        self.w.set_players(g.players)
        self.w.set_current_player(g.players[0])
        self.w.resize(1400, 900)
        for _ in range(20):
            app().processEvents()
        panel = self.w.panel_view
        self.assertLessEqual(panel.minimumSizeHint().width(), panel.parentWidget().width())
        card = panel.cards[g.players[0].player_id]
        self.assertEqual(card.name.toolTip(), "가나다라마바사아자차")   # 줄인 이름은 마우스를 올리면 다 보인다


class TestKeysInDialogs(unittest.TestCase):
    """턴을 넘길 때 Space·Enter를 연타해도 고르는 창에서 아무것도 골라지지 않는다"""

    def setUp(self):
        app()
        self.w = Window()
        self.w.show()
        QApplication.setActiveWindow(self.w)
        self.pv = self.w.popup_view
        self.g = new_game()
        self.me = self.g.players[0]
        self.me.player_money = 3000
        self.me.player_age = 2

    def tearDown(self):
        self.w.close()

    def open_and_press(self, open_dialog, close_ms=900):
        """창을 열고 Space와 Enter를 (초점 받은 위젯에, 없으면 창에) 누른 뒤 닫는다 → 창이 돌려준 값"""
        def press():
            dlg = QApplication.activeModalWidget()
            if dlg is None:
                return
            for key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
                target = QApplication.focusWidget() or dlg
                QTest.keyClick(target, key)

        def close():
            dlg = QApplication.activeModalWidget()
            if dlg is not None:
                dlg.reject()
        QTimer.singleShot(400, press)
        QTimer.singleShot(close_ms, close)
        return open_dialog()

    def test_choice_dialogs_ignore_space_and_enter(self):
        g, me = self.g, self.me
        cases = {
            "상점": lambda: self.pv.ask_shop("정민", me.player_money, g.shop_items(me)),
            "직업": lambda: self.pv.ask_job("정민", g.jobs_for(me), me.player_stats),
            "업종": lambda: self.pv.ask_business("정민", DATA["business"]["businesses"]),
            "의뢰": lambda: self.pv.ask_gig("정민", g.gig_cards(), me.player_stats),
            "선택": lambda: self.pv.ask_choice("지갑을 주웠다", "어떻게 할까?",
                                              [{"name": "가진다", "money": 50}, {"name": "돌려준다", "happiness": 3}]),
            "황금열쇠 쓸까": lambda: self.pv.ask_confirm("황금열쇠", "쓸까요?", "", "쓸래요", "아껴 둘래요"),
            "국가고시": lambda: self.pv.ask_exam("정민", g.exam_question(me), 1, "기초", 30),
            "투자": lambda: self.pv.ask_invest("정민", me.player_money, g.companies, lambda c, a: ""),
            "결과": lambda: self.pv.show_result(g.ranking()),
        }
        for label, open_dialog in cases.items():
            with self.subTest(label):
                value = self.open_and_press(open_dialog)
                self.assertTrue(value is None or value is False, f"키 때문에 골라짐: {value!r}")   # 0번 보기도 잡는다

    def test_event_card_still_closes_with_enter(self):
        closed_by_key = {}

        def press():
            dlg = QApplication.activeModalWidget()
            if dlg is not None:
                QTest.keyClick(QApplication.focusWidget() or dlg, Qt.Key_Return)
                closed_by_key["v"] = QApplication.activeModalWidget() is None

        def safety():
            dlg = QApplication.activeModalWidget()
            if dlg is not None:
                dlg.reject()
        QTimer.singleShot(400, press)
        QTimer.singleShot(1500, safety)
        self.pv.show_event({"kind": "luck", "name": "행운 카드", "description": "설명"}, "정민")
        self.assertTrue(closed_by_key.get("v"), "이벤트 카드는 Enter로 닫혀야 한다")

    def test_exam_number_keys_still_work(self):
        """국가고시는 키보드 1~4로 답할 수 있다 (Space·Enter만 막았다)"""
        QTimer.singleShot(400, lambda: QTest.keyClick(QApplication.activeModalWidget(), Qt.Key_2))
        QTimer.singleShot(2500, lambda: QApplication.activeModalWidget() and QApplication.activeModalWidget().reject())
        answer = self.pv.ask_exam("정민", self.g.exam_question(self.me), 1, "기초", 30)
        self.assertEqual(answer, 2)
        self.assertGreater(ExamDialog.TICK_MS, 0)


if __name__ == "__main__":
    unittest.main()
