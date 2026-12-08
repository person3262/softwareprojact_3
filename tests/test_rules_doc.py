"""규칙 문서의 예시 숫자를 data/*.json과 Model 함수로 그대로 확인한다

data 파일의 모양(effects, stat·amount, risk·jackpot·bonus, pension_income 등)과
Model 함수가 읽는 이름이 어긋나면 여기서 바로 실패한다.
"""
import random
import unittest

from tests import helpers  # noqa: F401  (경로 준비)
from model.data_loader import load_all
from model.player import Player
from model.rules import events, gig, golden_key, income, shop

DATA = load_all()
SCALE = DATA["scale"]
EVENTS = DATA["events"]["events"]
JOBS = {j["id"]: j for j in DATA["jobs"]["jobs"]}
GIGS = {g["id"]: g for g in DATA["gigs"]["gigs"]}


def player(char="평범이", stats=None, age=0, job=None):
    p = Player(0, "가", {"name": char, "stats": dict(stats or {"지력": 40, "체력": 40, "센스": 40})})
    p.player_age = age
    if job:
        p.player_job, p.job_state = dict(JOBS[job]), "employed"
    return p


def event_named(name, **kw):
    return next(e for e in EVENTS if e["name"] == name and all(e.get(k) == v for k, v in kw.items()))


class TestGameStart(unittest.TestCase):
    def test_game_state_starts(self):
        from model.game_state import GameState
        game = GameState([{"name": "가", "is_npc": True, "character_id": "scholar"}])
        self.assertEqual(game.players[0].player_money, 100)

    def test_quick_mode_reads_settings(self):
        from model.game_state import GameState
        rows = [{"name": "가", "is_npc": True, "character_id": "scholar"}]
        self.assertEqual(GameState(rows).total_laps, 7)
        self.assertEqual(GameState(rows, quick=True).total_laps, 5)


class TestIncome(unittest.TestCase):
    def test_doctor_7_steps(self):
        """의사가 7칸 가면 돈 +770만원, 행복 +7 (칸당 110만원으로 올린 뒤)"""
        self.assertEqual(income.turn_income(player(job="doctor", age=2), 7), (770, 7))

    def test_promotion_and_family(self):
        p = player(job="civil", age=2)
        p.income_bonus, p.married, p.children = 2, True, 1
        # 공무원 70×5 = 350 → 승진 2번 +20% = 420, 아이 -50 / 행복 3×5 + 결혼 5 + 아이 5
        self.assertEqual(income.turn_income(p, 5), (370, 25))

    def test_pension(self):
        """연금 = 칸당 수입 × 칸 수 × 50% (공무원 80%), 프리랜서·예술가는 예전 수입 기준"""
        self.assertEqual(income.pension(player(job="artist", age=4), 7), (70, 31))
        self.assertEqual(income.pension(player(job="freelancer", age=4), 4), (110, 10))
        self.assertEqual(income.pension(player(job="civil", age=4), 5), (280, 12))


class TestEvents(unittest.TestCase):
    def test_effects_and_text(self):
        """유아기 '생일잔치': 행복 +많이(5), 센스 +조금(3), 설명은 text"""
        p = player(age=0)
        r = events.apply_event(p, event_named("생일잔치"), SCALE)
        self.assertEqual((r["happiness"], r["stats"]), (5, {"센스": 3}))
        self.assertTrue(r["description"])

    def test_badluck_reduction(self):
        """불행은 관련 능력치로 피해가 준다 (기본 피해 × (200 − 능력치) ÷ 200)"""
        p = player(age=0, stats={"지력": 55, "체력": 30, "센스": 35})
        r = events.apply_event(p, event_named("지폐랑 종이를 헷갈려서 돈을 태웠다"), SCALE)
        self.assertEqual((r["base_money"], r["money"], r["reduce_stat"]), (-30, -21, "지력"))

    def test_special_effects(self):
        p = player(job="civil", age=2)
        events.apply_event(p, event_named("결혼", stage="성년기"), SCALE)
        events.apply_event(p, event_named("출산", stage="성년기"), SCALE)
        events.apply_event(p, event_named("승진", stage="성년기"), SCALE)
        self.assertEqual((p.married, p.children, p.income_bonus), (True, 1, 1))
        doctor = player(job="doctor", age=3)
        r = events.apply_event(doctor, event_named("과로로 쓰러짐"), SCALE)
        self.assertEqual((doctor.skip_turns, r["skip_turns"]), (1, 1))

    def test_exam_hint(self):
        student = player(age=2)
        student.job_state = "student"
        events.apply_event(student, event_named("전설의 족보"), SCALE)
        self.assertEqual(student.exam_level, 2)

    def test_family_order(self):
        """결혼 전에는 출산이 안 나오고, 결혼한 뒤에는 결혼 자리에 출산이 나온다"""
        rng = random.Random(1)
        p = player(job="civil", age=2)
        single = {events.pick_event(DATA["events"], p, "luck", rng).get("special") for _ in range(300)}
        p.married = True
        married = {events.pick_event(DATA["events"], p, "luck", rng).get("special") for _ in range(300)}
        self.assertIn("marry", single)
        self.assertNotIn("birth", single)
        self.assertIn("birth", married)
        self.assertNotIn("marry", married)

    def test_wallet_choices(self):
        wallet = event_named("지갑을 주웠다")
        options = events.choice_options(player(age=0), wallet, SCALE)
        self.assertEqual([(o["name"], o["money"], o["happiness"]) for o in options],
                         [("가진다", 50, -1), ("돌려준다", 30, 3)])
        self.assertEqual(events.with_choice(wallet, 1)["effects"], wallet["choices"][1]["effects"])

    def test_preview_size_for_npc(self):
        """NPC는 불행 미리보기의 size가 '적당히' 이상일 때 불운→행운 변경권을 쓴다"""
        from model.game_state import GameState
        game = GameState([{"name": "가", "is_npc": True, "character_id": "scholar"}])
        bad = event_named("엄마한테 세뱃돈을 빼앗겼다")
        self.assertEqual(game.preview(game.players[0], bad)["size"], events.size_of(bad))
        self.assertEqual(events.size_of(event_named("생일잔치")), "많이")


class TestShopAndKeys(unittest.TestCase):
    def test_academy_by_stage(self):
        """유아기 학원은 30만원에 지력 +5, 성년기 학원은 500만원에 지력 +3"""
        for age, price, gain in ((0, 30, 5), (2, 500, 3)):
            item = next(i for i in shop.items_for(player(age=age), DATA["shop"], SCALE) if i["id"] == "academy")
            self.assertEqual((item["price"], item["stats"]), (price, {"지력": gain}))

    def test_tax_refund(self):
        """직업 변경권 대신 들어간 '연말정산 환급': 바로 돈 +적당히 (성년기 500만원)"""
        ids = [c["id"] for c in DATA["golden_keys"]["golden_keys"]]
        self.assertNotIn("job_change", ids)
        self.assertEqual(sum(c["count"] for c in DATA["golden_keys"]["golden_keys"]), 12)   # 익명 제보·단톡방 박제 추가
        card = next(c for c in DATA["golden_keys"]["golden_keys"] if c["id"] == "tax_refund")
        p = player(age=2)
        r = golden_key.draw(p, [dict(card)], SCALE, random.Random(1))
        self.assertEqual((r["money"], p.items), (500, []))

    def test_lottery(self):
        """복권: 주사위 합 10 이상이면 돈 +많이(성년기 1,000만원), 아니면 꽝"""
        card = next(c for c in DATA["golden_keys"]["golden_keys"] if c["id"] == "lottery")
        results = set()
        for seed in range(60):
            p = player(age=2)
            golden_key.draw(p, [dict(card)], SCALE, random.Random(seed))
            results.add(p.player_money - 100)
        self.assertEqual(results, {0, 1000})


class TestGigSettle(unittest.TestCase):
    def settle(self, gid, dice):
        p = player(job="freelancer", age=2)
        p.gig = dict(GIGS[gid])
        r = gig.settle(p, dice)
        return p, r

    def test_jerk_accident_and_no_jackpot(self):
        """진상 클라이언트: 2~8이면 잠수(-700을 지력 40으로 줄여 -560), 12는 보수만"""
        self.assertEqual(self.settle("jerk", (3, 4))[1]["money"], 840)
        self.assertEqual(self.settle("jerk", (6, 6))[1]["money"], 1400)

    def test_startup_jackpot(self):
        self.assertEqual(self.settle("startup", (6, 6))[1]["money"], 3200)
        self.assertEqual(self.settle("startup", (3, 4))[1]["money"], 200)

    def test_free_gig(self):
        """무료 의뢰: 센스 +3, 10~12면 다음 의뢰 보수 2배"""
        p, _ = self.settle("free", (5, 5))
        self.assertEqual((p.player_stats["센스"], p.gig_double), (43, True))
        p.gig = dict(GIGS["corp"])
        self.assertEqual(gig.settle(p, (6, 6))["money"], 2000)


class TestRanking(unittest.TestCase):
    def test_tie_breaks_by_money(self):
        from model.rules.score import ranking
        a, b = player(), player()
        a.player_name, b.player_name = "가", "나"
        a.player_money, a.player_happiness = 100, 50       # 600점
        b.player_money, b.player_happiness = 500, 10       # 600점, 돈이 더 많다
        self.assertEqual([r["name"] for r in ranking([a, b])], ["나", "가"])


if __name__ == "__main__":
    unittest.main()
