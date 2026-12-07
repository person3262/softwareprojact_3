"""
model/rules/shop.py  —  [팀원 담당] 상점 (규칙 문서: 상점)
"""
from common.constants import STAGES
from model.rules.scale import value as scale_value

STAT_KEYS = ("지력", "체력", "센스")


def _stage_name(player) -> str:
    if getattr(player, "job_state", "none") == "student":
        return "청년기"
    idx = max(0, min(len(STAGES) - 1, int(player.player_age)))
    return STAGES[idx]


def _resolve_amount(scale: dict, stage: str, key: str, raw) -> int:
    if raw is None:
        return 0
    if isinstance(raw, (int, float)):
        return int(raw)
    table = scale.get("scale", scale) if isinstance(scale, dict) else scale
    lookup_key = "stat" if key in STAT_KEYS else key
    return scale_value(table, stage, lookup_key, str(raw))


def _is_lecture_pass(item: dict) -> bool:
    item_id = str(item.get("id", ""))
    effect = str(item.get("effect", ""))
    name = str(item.get("name", ""))
    return (
        bool(item.get("student_only"))
        or item_id == "lecture_pass"
        or effect == "lecture_pass"
        or "인강" in name
    )


def _is_insurance(item: dict) -> bool:
    item_id = str(item.get("id", ""))
    effect = str(item.get("effect", ""))
    name = str(item.get("name", ""))
    return item_id == "insurance" or effect == "insurance" or "보험" in name


def items_for(player, shop: list, scale: dict) -> list:
    """그 단계 가격·효과를 숫자로 바꾼 상품 목록. 인강 패스는 의대생에게만.
    화면(ShopDialog)은 name, price, stats, description을 읽는다."""
    raw_items = shop.get("shop", shop.get("items", [])) if isinstance(shop, dict) else shop
    stage = _stage_name(player)
    is_student = getattr(player, "job_state", "none") == "student"

    result = []
    for item in raw_items:
        if _is_lecture_pass(item) and not is_student:
            continue

        copied = dict(item)
        copied["price"] = abs(_resolve_amount(scale, stage, "money", item.get("price", 0)))

        # stats dict, 최상위 능력치 키, 그리고 {"stat": "지력", "amount": "적당히"} 형태 모두 대응
        stats = {}
        if isinstance(item.get("stats"), dict):
            for k, v in item["stats"].items():
                val = _resolve_amount(scale, stage, k, v)
                if val:
                    stats[k] = val
        if item.get("stat") and item.get("amount") is not None:
            stat_name = item["stat"]
            val = _resolve_amount(scale, stage, "stat", item["amount"])
            if val:
                stats[stat_name] = val
        for k in STAT_KEYS:
            if k in item and k not in stats:
                val = _resolve_amount(scale, stage, k, item[k])
                if val:
                    stats[k] = val
        copied["stats"] = stats

        if "happiness" in item:
            copied["happiness"] = _resolve_amount(scale, stage, "happiness", item["happiness"])

        if not copied.get("description") and stats:
            copied["description"] = ", ".join(f"{k} +{v}" for k, v in stats.items())

        result.append(copied)

    return result


def buy(player, item: dict) -> dict:
    """돈을 빼고 효과 적용 (보험 → player.insurance, 인강 패스 → player.lecture_pass). 화면용 이벤트 dict"""
    price = int(item.get("price", 0))
    actual_money = player.add_money(-price) if price else 0

    happy_delta = int(item.get("happiness", 0))
    actual_happy = player.add_happiness(happy_delta) if happy_delta else 0

    actual_stats = {}
    for k, v in (item.get("stats") or {}).items():
        if v:
            actual_stats[k] = player.add_stat(k, int(v))

    if _is_insurance(item):
        player.insurance = True
    if _is_lecture_pass(item):
        player.lecture_pass = True

    return {
        "kind": "shop",
        "name": f"상점 구매: {item.get('name', '')}",
        "description": item.get("description", f"{item.get('name', '상품')}을(를) 구매했습니다."),
        "money": actual_money,
        "happiness": actual_happy,
        "stats": actual_stats,
    }
