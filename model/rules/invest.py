"""
model/rules/invest.py  —  [팀원 담당] 투자 (규칙 문서: 투자)
"""
from common.constants import STAGES
from model.company import Investment
from model.rules.scale import value as scale_value

INVEST_EVERY = 5        # 성년기부터 자기 턴 5번마다 기회
INVEST_WAIT = 5         # 5턴 뒤 정산


def is_invest_turn(player) -> bool:
    """성년기부터 자기 턴 5번마다 투자 기회"""
    return (
        not getattr(player, "finished", False)
        and int(player.player_age) >= 2
        and int(player.adult_turns) > 0
        and int(player.adult_turns) % INVEST_EVERY == 0
    )


def invest(player, company, amount: int) -> dict:
    """돈을 빼고 Investment를 player.investments에 넣는다. 화면용 이벤트 dict(kind "invest")"""
    amt = int(amount)
    player.add_money(-amt)
    inv = Investment(company, amt, turns_left=INVEST_WAIT)
    player.investments.append(inv)
    return {
        "kind": "invest",
        "name": f"투자: {company.name}",
        "description": f"{company.name}에 {amt:,}만원을 투자했습니다. ({INVEST_WAIT}턴 뒤 정산)",
        "money": -amt,
        "happiness": 0,
    }


def _consume_invest_boost(player) -> bool:
    """보관 중인 '다음 투자 상승' 황금열쇠가 있으면 꺼내 쓰고 True를 돌려준다."""
    for idx, item in enumerate(getattr(player, "items", [])):
        item_id = str(item.get("id", ""))
        item_name = str(item.get("name", ""))
        if item_id in ("invest_up", "invest_boost", "stock_up") or "투자" in item_name:
            player.items.pop(idx)
            return True
    return False


def settle(player, investment, dice: tuple, scale: dict = None) -> dict:
    """금액 × 배율 ÷ 10 (정수). 다음 투자 상승 카드가 있으면 배율 +5(= +0.5).
    수익이면 행복 +조금, 손실이면 -조금"""
    dice_sum = int(dice[0]) + int(dice[1])
    ratio_x10 = int(investment.company.ratio_x10(dice_sum))

    boosted = _consume_invest_boost(player)
    if boosted:
        ratio_x10 += 5

    payout = (int(investment.amount) * ratio_x10) // 10
    profit = payout - int(investment.amount)
    player.add_money(payout)

    happy_delta = 0
    if profit != 0:
        word = "+조금" if profit > 0 else "-조금"
        if scale is not None:
            scale_table = scale.get("scale", scale) if isinstance(scale, dict) else scale
            stage = STAGES[max(0, min(len(STAGES) - 1, int(player.player_age)))]
            happy_delta = scale_value(scale_table, stage, "happiness", word)
        else:
            happy_delta = 10 if profit > 0 else -10

    actual_happy = player.add_happiness(happy_delta) if happy_delta else 0

    boost_note = " (투자 상승 카드 +0.5배)" if boosted else ""
    sign = "+" if profit >= 0 else ""
    desc = (
        f"{investment.company.name} 정산 — 주사위 합 {dice_sum}, "
        f"배율 {ratio_x10 / 10:.1f}배{boost_note} → {payout:,}만원 ({sign}{profit:,}만원)"
    )

    return {
        "kind": "invest",
        "name": f"투자 정산: {investment.company.name}",
        "description": desc,
        "money": payout,
        "profit": profit,
        "happiness": actual_happy,
        "ratio_x10": ratio_x10,
    }