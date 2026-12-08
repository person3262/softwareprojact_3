"""진짜 Controller·Model로 한 판을 끝까지 자동 진행 (화면 없이)

test_stub_game.py는 가짜 Model(dev_stub)로 화면 쪽만 확인한다. 이 파일은 팀원의 GameController와
GameState를 그대로 써서, python main.py와 같은 조합이 처음부터 결과 화면까지 오류 없이 가는지 본다.
"""
import random
import sys
import time
import traceback
import unittest

from tests.helpers import app
from PyQt5.QtCore import QTimer
from view import Window
from user_input import Input
from npc import NPC
from controller.game_controller import GameController
from model.data_loader import load_all
from model.game_state import GameState

CHARS = [c["id"] for c in load_all()["characters"]["characters"]]
NPC_ROWS = [{"name": n, "is_npc": True, "character_id": c} for n, c in zip("가나다라", CHARS)]


def quiet_window():
    """모달 창이 테스트를 멈추지 않게 show_* 창을 가짜로 바꾼 Window"""
    w = Window()
    shown = []
    for name in ("show_event", "show_exam_npc", "show_message", "show_warning", "show_error"):
        setattr(w.popup_view, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    w.popup_view.show_result = lambda ranking, *rest, **kw: False
    return w, shown


class RealGameCase(unittest.TestCase):
    def setUp(self):
        app()
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda t, v, tb: self.errors.append("".join(traceback.format_exception(t, v, tb)))

    def tearDown(self):
        sys.excepthook = self._hook

    def play(self, controller, rows, limit=60):
        done = {}
        controller.finished_callback = lambda game: done.setdefault("game", game)
        controller.start([dict(r) for r in rows])
        end = time.time() + limit
        while "game" not in done and time.time() < end and not self.errors:
            app().processEvents()
        self.assertEqual(self.errors, [], "게임 중 오류:\n" + "\n".join(self.errors[:1]))
        self.assertIn("game", done, "게임이 끝나지 않았다")
        return done["game"]


class TestRealGame(RealGameCase):
    def test_npc_games_finish(self):
        for seed, quick in ((1, True), (2, False), (3, False)):
            with self.subTest(seed=seed, quick=quick):
                w, shown = quiet_window()
                game = self.play(GameController(w, Input(w), NPC(), quick=quick, seed=seed, fast=True), NPC_ROWS)
                w.close()
                self.assertTrue(all(p.finished for p in game.players))
                self.assertEqual({p.player_lap for p in game.players}, {5 if quick else 7})
                self.assertTrue(all(p.job_state == "employed" for p in game.players))
                ranking = game.ranking()
                self.assertEqual(len(ranking), 4)
                self.assertTrue(all(r["score"] == r["money"] + r["happiness"] * 10 for r in ranking))
                events = [s[1][0] for s in shown if s[0] == "show_event"]
                self.assertGreater(len(events), 50)
                luck = [e for e in events if e.get("kind") in ("luck", "badluck")]
                self.assertTrue(any(e["money"] or e["happiness"] or e["stats"] for e in luck),
                                "행운·불행 이벤트의 효과가 하나도 적용되지 않았다")

    def test_human_player_clicks_through(self):
        """사람 1명 + NPC 3명: 사람 차례에는 버튼을 '누르고' 창에는 정해진 답을 한다"""
        w, _ = quiet_window()
        popup = w.popup_view
        popup.ask_job = lambda *a, **k: None
        popup.ask_exam = lambda name, q, *a: q["answer"]
        popup.ask_confirm = lambda *a, **k: True
        popup.ask_business = lambda *a, **k: None
        popup.ask_switch_business = lambda *a, **k: None
        popup.ask_gig = lambda name, cards, *a: cards[0]["id"]
        popup.ask_artwork = lambda *a, **k: None
        popup.ask_shop = lambda *a, **k: None
        popup.ask_invest = lambda *a, **k: None
        popup.ask_choice = lambda *a, **k: 0
        c = GameController(w, Input(w), NPC(), quick=True, seed=11, fast=True)
        dice = w.dice_view
        clicks = {"roll": 0, "end": 0}
        original_unlock, original_actions = c.input.unlock, c.input.unlock_actions

        def unlock():
            original_unlock()
            clicks["roll"] += 1
            QTimer.singleShot(0, dice.roll_button.click)

        def unlock_actions(can_invest=False):
            original_actions(can_invest)
            clicks["end"] += 1
            QTimer.singleShot(0, dice.roll_button.click)       # '턴 마치기'

        c.input.unlock, c.input.unlock_actions = unlock, unlock_actions
        rows = [{"name": "정민", "is_npc": False, "character_id": CHARS[0]}] + NPC_ROWS[1:]
        game = self.play(c, rows)
        w.close()
        me = game.players[0]
        self.assertTrue(me.finished)
        self.assertGreater(clicks["roll"], 5)
        self.assertIsNotNone(me.player_job)

    def test_wallet_choice_is_asked(self):
        """선택 이벤트 '지갑을 주웠다': 선택지를 묻고 고른 효과가 들어간다"""
        w, shown = quiet_window()
        c = GameController(w, Input(w), NPC(), seed=5, fast=True)
        c.game = GameState([dict(r) for r in NPC_ROWS], rng=random.Random(5))   # 턴 타이머 없이 상태만 만든다
        w.set_board(c.game.board_kinds)
        w.set_players(c.game.players)
        p = c.game.players[0]
        wallet = next(e for e in c.game.data["events"]["events"] if e.get("choices"))
        asked = []
        c.npc.ask_choice = lambda player, title, question, options: asked.append(options) or 0   # '가진다'
        c.game.draw_event = lambda player, kind: dict(wallet)
        p.player_position = c.game.board_kinds.index("luck")
        money = p.player_money
        c.tile_effect(p)
        w.close()
        self.assertEqual([o["name"] for o in asked[0]], ["가진다", "돌려준다"])
        self.assertEqual(p.player_money - money, asked[0][0]["money"])          # 유아기 '많이' = 50만원
        self.assertIn("가진다", shown[-1][1][0]["name"])


if __name__ == "__main__":
    unittest.main()
