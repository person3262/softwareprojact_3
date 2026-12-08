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

    # 남을 겨냥하는 카드 (익명 제보·단톡방 박제): 대상은 Controller가 정해서 apply_target()으로 적용한다
    if card.get("target"):
        return {
            "kind": "golden_key",
            "name": f"황금열쇠: {card.get('name', '')}",
            "description": card.get("description", ""),
            "money": 0,
            "happiness": 0,
            "card": card,
            "kept": False,
            "target": card["target"],          # "leader"(1등에게 자동) / "choose"(뽑은 사람이 고른다)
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


def apply_target(player, card: dict, target, scale: dict) -> dict:
    """익명 제보(1등 돈 -적당히, 나는 행복 +조금)·단톡방 박제(고른 사람 행복 -적당히)를 적용한다.
    대상의 감소량은 대상의 단계 수치, 뽑은 사람의 효과는 뽑은 사람의 단계 수치. target이 None이면 아무 일 없음."""
    name = f"황금열쇠: {card.get('name', '')}"
    if target is None:
        return {"kind": "golden_key", "name": name, "description": "겨냥할 사람이 없어서 아무 일도 없었다.",
                "money": 0, "happiness": 0, "card": card, "kept": False, "lines": []}
    lines = []
    t_money = _resolve_amount(scale, target, "money", card.get("target_money"))
    t_happy = _resolve_amount(scale, target, "happiness", card.get("target_happiness"))
    if t_money:
        target.add_money(t_money)
        lines.append(f"{target.player_name}: 돈 {t_money:+,}만원")
    if t_happy:
        lines.append(f"{target.player_name}: 행복 {target.add_happiness(t_happy):+,}")
    my_money = _resolve_amount(scale, player, "money", card.get("money"))
    my_happy = _resolve_amount(scale, player, "happiness", card.get("happiness"))
    actual_money = player.add_money(my_money) if my_money else 0
    actual_happy = player.add_happiness(my_happy) if my_happy else 0
    if card.get("target") == "leader":
        target.note("reported")
    else:
        player.note("expose_used")
    story = card.get("story", "{target}님에게 카드를 썼다.").format(target=target.player_name)
    return {"kind": "golden_key", "name": name, "description": story, "money": actual_money,
            "happiness": actual_happy, "card": card, "kept": False, "lines": lines, "target_name": target.player_name}


def take(player, card_id: str) -> bool:
    """보관 카드를 꺼내 쓴다 (있으면 True). 행운 보상 2배·다음 투자 상승은 자동, 불운→행운은 물어보고"""
    for idx, item in enumerate(player.items):
        if item.get("id") == card_id:
            player.items.pop(idx)
            return True
    return False