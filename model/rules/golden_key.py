"""
model/rules/golden_key.py  —  [팀원 담당] 황금열쇠 (규칙 문서: 이벤트 › 황금열쇠)
"""
from common.constants import STAGES
from model.rules.scale import value as scale_value

MAX_KEEP = 3
LOTTERY_WIN = 10        # 복권: 주사위 합이 이 값 이상이면 당첨


def _card_list(cards) -> list:
    if isinstance(cards, dict):
        return cards.get("golden_keys") or cards.get("cards") or []
    return list(cards)


def _resolve_amount(scale: dict, player, key: str, raw) -> int:
    if raw is None:
        return 0
    if isinstance(raw, (int, float)):
        return int(raw)
    scale_table = scale.get("scale", scale) if isinstance(scale, dict) else scale
    stage_idx = max(0, min(len(STAGES) - 1, int(player.player_age)))
    stage = "청년기" if getattr(player, "job_state", "none") == "student" else STAGES[stage_idx]
    return scale_value(scale_table, stage, key, str(raw))


def build_deck(cards: list, rng) -> list:
    """golden_keys.json의 count만큼 넣고 섞은 덱 (10장). 다 쓰면 다시 만든다."""
    deck = []
    for card in _card_list(cards):
        count = int(card.get("count", 1))
        for _ in range(count):
            deck.append(dict(card))
    rng.shuffle(deck)
    return deck


def draw(player, deck: list, scale: dict, rng) -> dict:
    """한 장 뽑기. 복권·꽝은 즉시, 보관 카드는 player.items에 (최대 3장). 화면용 이벤트 dict(kind "golden_key")"""
    if not deck:
        raise ValueError("황금열쇠 덱이 비어 있습니다. build_deck()으로 다시 채워 주세요.")

    card = deck.pop()
    is_keep = bool(card.get("keep")) or card.get("type") == "keep"

    if is_keep:
        if len(player.items) < MAX_KEEP:
            player.items.append(card)
            desc = card.get("description", "카드를 보관했습니다.")
            kept = True
        else:
            desc = f"보관함(최대 {MAX_KEEP}장)이 가득 차서 카드를 보관하지 못했습니다."
            kept = False
        return {
            "kind": "golden_key",
            "name": f"황금열쇠: {card.get('name', '')}",
            "description": desc,
            "money": 0,
            "happiness": 0,
            "card": card,
            "kept": kept,
        }

    # 즉시 발동 카드 (복권·꽝 등)
    lines = []
    if card.get("id") == "lottery":
        # 복권: 주사위 2개 합이 10 이상이면 돈 +많이 (그 단계 수치), 아니면 꽝
        d1, d2 = rng.randint(1, 6), rng.randint(1, 6)
        lines.append(f"복권 주사위 {d1} + {d2} = {d1 + d2}")
        if d1 + d2 >= LOTTERY_WIN:
            money_delta = _resolve_amount(scale, player, "money", "+많이")
            lines.append("당첨!")
        else:
            money_delta = 0
            lines.append("꽝... 종이 한 장이 남았다.")
        happy_delta = 0
    else:
        money_delta = _resolve_amount(scale, player, "money", card.get("money"))
        happy_delta = _resolve_amount(scale, player, "happiness", card.get("happiness"))

    actual_money = player.add_money(money_delta) if money_delta else 0
    actual_happy = player.add_happiness(happy_delta) if happy_delta else 0

    return {
        "kind": "golden_key",
        "name": f"황금열쇠: {card.get('name', '')}",
        "description": card.get("description", ""),
        "money": actual_money,
        "happiness": actual_happy,
        "card": card,
        "kept": False,
        "lines": lines,
    }


def take(player, card_id: str) -> bool:
    """보관 카드를 꺼내 쓴다 (있으면 True). 행운 보상 2배·다음 투자 상승은 자동, 불운→행운은 물어보고"""
    for idx, item in enumerate(player.items):
        if item.get("id") == card_id:
            player.items.pop(idx)
            return True
    return False