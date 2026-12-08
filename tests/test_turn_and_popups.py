"""말이 멈춘 뒤 뜨는 창이 정말 보이는지, 턴을 넘기는 키(Space·Enter), NPC 최대 3명

상점·황금열쇠 칸 창이 안 보이던 원인: 말 이동 애니메이션이 끝나는 신호 안에서 바로 창(exec_)을 열어서,
그 창이 닫힐 때까지 Qt 애니메이션이 모두 멈췄다. 창은 투명(불투명도 0)에서 나타나는 연출이라 투명한 채로 남았다.
(화면 없는 테스트에서도 불투명도 값과 연출 진행 시간은 읽을 수 있다)
"""
import random
import time
import unittest

from tests.helpers import app
from PyQt5.QtCore import Qt, QTimer, QVariantAnimation
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from view import Window
from view.dialogs.event import EventDialog
from view.dialogs.setup import SetupDialog
from user_input import Input
from user_input.validators import validate_setup
from npc import NPC
from controller.game_controller import GameController
from model.data_loader import load_all
from model.game_state import GameState

CHARS = [c["id"] for c in load_all()["characters"]["characters"]]
ROWS = [{"name": "정민", "is_npc": False, "character_id": CHARS[0]},
        {"name": "알파", "is_npc": True, "character_id": CHARS[1]}]


def open_and_probe(window) -> dict:
    """이벤트 창을 열고 0.25초 뒤 '나타나기' 연출 진행(ms), 0.7초 뒤 불투명도(1.0 = 다 보임)를 잰 뒤 닫는다"""
    dlg = EventDialog({"kind": "golden_key", "name": "황금열쇠: 시험", "description": "설명"}, "정민", None, window)
    seen = {}

    def early():
        seen["entrance_ms"] = dlg._entrance.currentTime()

    def late():
        seen["opacity"] = dlg.windowOpacity()
        dlg.accept()

    QTimer.singleShot(250, early)
    QTimer.singleShot(700, late)
    dlg.exec_()
    return seen


def wait_for(result: dict, key: str, seconds: float = 5.0) -> None:
    end = time.time() + seconds
    while key not in result and time.time() < end:
        app().processEvents()
        time.sleep(0.005)


def quiet(window):
    """이벤트 창을 띄우지 않고 기록만 한다"""
    shown = []
    for name in ("show_event", "show_exam_npc", "show_message", "show_warning", "show_error"):
        setattr(window.popup_view, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    return shown


class TestPopupVisible(unittest.TestCase):
    def setUp(self):
        app()
        self.w = Window()
        self.w.show()

    def tearDown(self):
        self.w.close()

    def test_dialog_after_piece_move_fades_in(self):
        """말이 멈춘 뒤(on_done)에 여는 창은 연출이 진행되어 다 보인다 (상점·황금열쇠 창이 안 보이던 문제)"""
        g = GameState([dict(r) for r in ROWS], rng=random.Random(1))
        self.w.set_board(g.board_kinds)
        self.w.set_players(g.players)
        result = {}
        self.w.move_piece(g.players[0].player_id, 0, 4, on_done=lambda: result.update(open_and_probe(self.w)))
        wait_for(result, "opacity")
        self.assertGreater(result["entrance_ms"], 0, "창의 나타나기 연출이 멈춰 있다")
        self.assertEqual(result["opacity"], 1.0)

    def test_dialog_opened_inside_animation_still_shows(self):
        """(이중 방어) 다른 애니메이션이 끝나는 신호 안에서 창을 열어 연출이 멈춰도, 창은 결국 다 보인다"""
        anim = QVariantAnimation()
        anim.setDuration(50)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        result = {}
        anim.finished.connect(lambda: result.update(open_and_probe(self.w)))
        anim.start()
        wait_for(result, "opacity")
        self.assertEqual(result["opacity"], 1.0)


class TestTurnKeys(unittest.TestCase):
    def setUp(self):
        app()
        self.w = Window()
        self.w.show()
        QApplication.setActiveWindow(self.w)
        self.input = Input(self.w)
        self.sent = []
        self.input.roll_requested.connect(lambda: self.sent.append("roll"))
        self.input.end_turn_requested.connect(lambda: self.sent.append("end"))

    def tearDown(self):
        self.w.close()

    def press(self, key) -> None:
        QTest.keyClick(self.w, key)
        QTest.qWait(200)               # 버튼이 눌리는 모습(animateClick) 뒤에 clicked가 나간다

    def test_space_rolls_and_ends_turn(self):
        self.press(Qt.Key_Space)                       # 잠겨 있으면 (NPC 차례·이동 중) 무시
        self.assertEqual(self.sent, [])
        self.input.unlock()
        self.press(Qt.Key_Space)                       # 주사위 굴리기
        self.assertEqual(self.sent, ["roll"])
        self.assertTrue(self.input.is_locked())        # 한 번 누르면 잠긴다
        self.press(Qt.Key_Space)
        self.assertEqual(self.sent, ["roll"])
        self.input.unlock_actions(False)
        self.press(Qt.Key_Return)                      # 턴 마치기
        self.assertEqual(self.sent, ["roll", "end"])

    def test_key_hint_only_when_button_is_on(self):
        hint = self.w.dice_view.key_hint
        self.assertEqual(hint.text(), "")
        self.input.unlock()
        self.assertIn("Space", hint.text())
        self.input.lock()
        self.assertEqual(hint.text(), "")


class TestHumanTurnEnd(unittest.TestCase):
    def test_human_turn_waits_for_end_turn(self):
        """사람 차례는 투자 기회가 아니어도 저절로 넘어가지 않고, '턴 마치기'(Space)를 누르면 넘어간다"""
        app()
        w = Window()
        w.show()
        QApplication.setActiveWindow(w)
        quiet(w)
        c = GameController(w, Input(w), NPC(), seed=3, fast=True)
        c.game = GameState([dict(r) for r in ROWS], rng=random.Random(3))
        w.set_board(c.game.board_kinds)
        w.set_players(c.game.players)
        me = c.game.players[0]
        turns = []
        original = c.game.next_turn
        c.game.next_turn = lambda: turns.append(1) or original()
        self.assertFalse(c.game.invest_ready(me))
        c.invest_step(me)
        QTest.qWait(500)
        self.assertEqual(turns, [], "사람 차례가 저절로 넘어갔다")
        self.assertEqual(w.dice_view.roll_button.text(), "턴 마치기")
        QTest.keyClick(w, Qt.Key_Space)
        QTest.qWait(300)
        self.assertGreaterEqual(len(turns), 1)
        w.close()


class TestShopAndNpcSetup(unittest.TestCase):
    def test_npc_shop_visit_is_shown(self):
        """NPC가 상점에서 아무것도 안 사도 '상점' 카드가 뜬다 (예전엔 아무것도 안 떴다)"""
        app()
        w = Window()
        shown = quiet(w)
        c = GameController(w, Input(w), NPC(), seed=3, fast=True)
        c.game = GameState([dict(ROWS[1]), dict(ROWS[0])], rng=random.Random(3))
        npc = c.game.players[0]
        c.npc.ask_shop = lambda *a, **k: None
        npc.player_position = c.game.board_kinds.index("shop")
        c.tile_effect(npc)
        events = [s[1][0] for s in shown if s[0] == "show_event"]
        self.assertEqual(events[-1]["kind"], "shop")
        w.close()

    def test_setup_dialog_three_npcs_get_different_names(self):
        app()
        dlg = SetupDialog(validate_setup)
        dlg.count_group.button(4).click()               # 4명
        dlg.rows[0][1].setText("정민")
        for i in (1, 2, 3):
            dlg.rows[i][2].setChecked(True)             # NPC 체크 → 빈 이름은 알파·베타·감마
        values = dlg.values()
        self.assertEqual([v["name"] for v in values], ["정민", "알파", "베타", "감마"])
        self.assertEqual(validate_setup(values), "")


if __name__ == "__main__":
    unittest.main()
