"""
model/rules/income.py  —  [팀원 담당] 매 턴 수입과 연금 (규칙 문서: 직업 5개, 노년기·연금)
"""
from model.rules import business as biz_rules


def _is_employed(player) -> bool:
    return player.player_job is not None and getattr(player, "job_state", "none") == "employed"


def _is_business(job: dict) -> bool:
    return job.get("id") == "business" or job.get("name") == "사업가"


def _income_per_step(job: dict) -> tuple:
    """job dict에서 칸당 (돈, 행복)을 안전하게 꺼낸다. (dict 형태와 숫자 형태 모두 지원)"""
    inc = job.get("income")
    if isinstance(inc, dict):
        per_money = int(inc.get("money", 0))
        per_happy = int(inc.get("happiness", 0))
    else:
        per_money = int(inc if inc is not None else job.get("money_per_step", 0))
        per_happy = int(job.get("happiness", job.get("happiness_per_step", 0)))
    return per_money, per_happy


def _pension_rate_pct(job: dict) -> int:
    """연금 비율(%) — 공무원은 80%, 나머지는 50%."""
    for key in ("pension_rate", "pension"):
        if key in job and job[key] is not None:
            rate = job[key]
            return int(rate * 100) if isinstance(rate, float) and rate <= 1 else int(rate)
    if job.get("id") in ("civil", "civil_servant", "official") or job.get("name") == "공무원":
        return 80
    return 50


def turn_income(player, steps: int) -> tuple:
    """(돈, 행복) = 칸당 수입 × 이동한 칸 수. 승진 +10%씩, 결혼 행복 +5, 출산 행복 +5·돈 -50.
    사업가는 business.performance()로 따로 계산한다."""
    money = 0
    happiness = 0

    if _is_employed(player):
        job = player.player_job
        if not _is_business(job):
            per_money, per_happy = _income_per_step(job)
            money = per_money * int(steps)
            happiness = per_happy * int(steps)

            bonus = int(getattr(player, "income_bonus", 0))
            if bonus > 0 and money > 0:
                money = (money * (100 + bonus * 10)) // 100

    if getattr(player, "married", False):
        happiness += 5

    children = int(getattr(player, "children", 0))
    if children > 0:
        happiness += 5 * children
        money -= 50 * children

    return money, happiness


def pension(player, steps: int, dice_sum: int = None) -> tuple:
    """노년기 연금: 칸당 수입 × 칸 수 × 연금 비율(50%, 공무원 80%).
    프리랜서·예술가는 예전 칸당 수입(pension_income) 기준, 사업가는 마지막 업종 실적의 50%(유행 보정 없음)"""
    if not _is_employed(player):
        return 0, 0

    job = player.player_job
    rate_pct = _pension_rate_pct(job)

    if _is_business(job):
        if player.shop_type is None or dice_sum is None:
            return 0, 0
        perf = biz_rules.performance(player.shop_type, int(dice_sum), trend_id=None, use_trend=False)
        raw_money = int(perf["money"])
        # 음수(적자)일 때도 절댓값 기준 50% 적용
        money = (raw_money * rate_pct) // 100 if raw_money >= 0 else -((abs(raw_money) * rate_pct) // 100)
        return money, 0

    if "pension_income" in job and job["pension_income"] is not None:
        per_money = int(job["pension_income"])
        per_happy = 0
    else:
        per_money, per_happy = _income_per_step(job)

    money = (per_money * int(steps) * rate_pct) // 100
    happy = (per_happy * int(steps) * rate_pct) // 100
    return money, happy
