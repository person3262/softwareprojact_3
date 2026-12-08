"""
model/rules/gifts.py  —  [팀원 담당] 축의금·돌잔치 (규칙 문서: 이벤트 › 축의금·돌잔치)

누가 결혼하거나 아이를 낳으면, 아직 노년기를 마치지 않은 다른 사람이 모두 봉투를 낸다.
얼마 낼지는 내는 사람이 고른다 (사람은 창, NPC는 성격대로). 낸 돈은 결혼·출산한 사람에게 간다.
금액은 내는 사람의 인생 단계 수치표(조금·적당히·많이)를 쓴다.
"""
from common.constants import STAGES, GIFT_DEFAULT_CHOICE
from model.rules.scale import value as scale_value

# 이벤트 special → 봉투 종류. 선택지 순서: 조금만 / 적당히 / 넉넉히
GIFTS = {
    "marry": {
        "title": "결혼식 축의금",
        "question": "봉투에 얼마를 넣을까? 밥값은 해야 하는데…",
        "choices": [
            ("조금만 (눈치 보인다)", {"money": "-조금", "happiness": "-적당히"}),
            ("적당히", {"money": "-적당히"}),
            ("넉넉히 (인심 좋은 사람)", {"money": "-많이", "happiness": "+적당히"}),
        ],
    },
    "birth": {
        "title": "돌잔치",
        "question": "금값이 너무 올랐다. 선물은 뭘로 할까?",
        "choices": [
            ("양말 세트 (눈치 보인다)", {"money": "-조금", "happiness": "-적당히"}),
            ("내복 한 벌", {"money": "-적당히"}),
            ("돌반지 한 돈 (인심 좋은 사람)", {"money": "-많이", "happiness": "+적당히"}),
        ],
    },
}
DEFAULT_CHOICE = GIFT_DEFAULT_CHOICE          # 창을 그냥 닫으면 '적당히'


def _stage(player) -> str:
    if getattr(player, "job_state", "none") == "student":
        return "청년기"
    return STAGES[max(0, min(len(STAGES) - 1, int(player.player_age)))]


def options(payer, special: str, scale: dict) -> list:
    """낼 금액 선택지 [{"name", "money"(음수), "happiness"}] — 내는 사람 단계의 숫자로"""
    table = scale.get("scale", scale) if isinstance(scale, dict) else scale
    stage = _stage(payer)
    result = []
    for label, effects in GIFTS[special]["choices"]:
        money = scale_value(table, stage, "money", effects["money"]) if effects.get("money") else 0
        happiness = scale_value(table, stage, "happiness", effects["happiness"]) if effects.get("happiness") else 0
        result.append({"name": label, "money": money, "happiness": happiness})
    return result


def give(payer, receiver, option: dict) -> int:
    """payer가 option만큼 내고 receiver가 받는다. 옮긴 금액(양수)을 돌려준다. 칭호용 기록도 남긴다."""
    amount = -int(option.get("money", 0))
    payer.add_money(-amount)
    if option.get("happiness"):
        payer.add_happiness(int(option["happiness"]))
    receiver.add_money(amount)
    payer.note("gift_given", amount)
    receiver.note("gift_received", amount)
    return amount
