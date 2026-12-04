"""
model/rules/income.py  —  [팀원 담당] 매 턴 수입과 연금 (규칙 문서: 직업 5개, 노년기·연금)
"""
from model.rules import business as biz_rules

MAX_PROMOTION = 2       # 승진은 최대 2번 (매 턴 수입 +10%씩)


def _is_employed(player) -> bool:
    return player.player_job is not None and getattr(player, "job_state", "none") == "employed"


def _is_business(job: dict) -> bool:
    return job.get("id") == "business" or job.get("name") == "사업가"


def _pension_rate_pct(job: dict) -> int:
    """연금 비율(%) — jobs.json의 pension 값 (공무원 80, 나머지 50)."""
    if "pension" in job:
        return int(job["pension"])
    if "pension_rate" in job:
        rate = job["pension_rate"]
        return int(rate * 100) if isinstance(rate, float) and rate <= 1 else int(rate)
    if job.get("id") in ("civil", "civil_servant", "official") or job.get("name") == "공무원":
        return 80
    return 50


def _per_step(income) -> tuple:
    """jobs.json의 칸당 수입 {"money": 100, "happiness": 1} → (100, 1)"""
    if isinstance(income, dict):
        return int(income.get("money", 0)), int(income.get("happiness", 0))
    return int(income or 0), 0


def _pct(value: int, rate_pct: int) -> int:
    """value × rate% (정수). 음수(적자)도 절댓값 기준으로 내린다."""
    value = int(value)
    return (value * rate_pct) // 100 if value >= 0 else -((-value * rate_pct) // 100)


def with_promotion(player, money: int) -> int:
    """승진 1번마다 돈 수입 +10% (최대 2번). 손해(음수)에는 붙이지 않는다."""
    bonus = min(MAX_PROMOTION, int(getattr(player, "income_bonus", 0)))
    if bonus > 0 and money > 0:
        return (money * (100 + bonus * 10)) // 100
    return money


def lasting_effects(player) -> tuple:
    """결혼·출산 지속 효과 (한 턴의 순서 6번에서 더한다): 결혼 행복 +5, 아이 1명마다 행복 +5·돈 -50만원"""
    money = 0
    happiness = 5 if getattr(player, "married", False) else 0
    children = int(getattr(player, "children", 0))
    if children > 0:
        happiness += 5 * children
        money -= 50 * children
    return money, happiness


def turn_income(player, steps: int) -> tuple:
    """(돈, 행복) = 칸당 수입 × 이동한 칸 수 (+승진, 결혼·출산 지속 효과).
    사업가의 실적은 business.performance()로 따로 계산하고, 여기서는 지속 효과만 더한다."""
    money = 0
    happiness = 0

    if _is_employed(player):
        job = player.player_job
        if not _is_business(job):
            per_money, per_happy = _per_step(job.get("income"))
            money = with_promotion(player, per_money * int(steps))
            happiness = per_happy * int(steps)

    extra_m, extra_h = lasting_effects(player)
    return money + extra_m, happiness + extra_h


def pension(player, steps: int, dice_sum: int = None) -> tuple:
    """노년기 연금 = 칸당 수입 × 칸 수 × 연금 비율(50%, 공무원 80%). 돈과 행복 모두 받는다.
    프리랜서·예술가는 예전 칸당 수입(jobs.json의 pension_income: 55만원·행복 5 / 20만원·행복 9) 기준,
    사업가는 이번 주사위로 낸 업종 실적(유행 보정 없음)의 50%. 결혼·출산 지속 효과도 더한다."""
    extra_m, extra_h = lasting_effects(player)
    if not _is_employed(player):
        return extra_m, extra_h

    job = player.player_job
    rate_pct = _pension_rate_pct(job)

    if _is_business(job):
        if player.shop_type is None or dice_sum is None:
            return extra_m, extra_h
        perf = biz_rules.performance(player.shop_type, int(dice_sum), trend_id=None, use_trend=False)
        money = _pct(perf["money"], rate_pct)
        happiness = _pct(perf["happiness"], rate_pct)
    else:
        per_money, per_happy = _per_step(job.get("pension_income") or job.get("income"))
        money = (per_money * int(steps) * rate_pct) // 100
        happiness = (per_happy * int(steps) * rate_pct) // 100

    return with_promotion(player, money) + extra_m, happiness + extra_h
