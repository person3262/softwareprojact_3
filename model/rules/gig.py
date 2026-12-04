"""
model/rules/gig.py  —  [팀원 담당] 프리랜서 의뢰 게시판 (규칙 문서: 직업별 고유 장치 › 프리랜서)
"""
from model.rules.events import reduce_damage

REST_HAPPINESS = 50     # '이번 바퀴는 쉰다'를 고르면 정산 때 행복 +50 (한 바퀴 안식월)


def draw_three(gigs: list, rng) -> list:
    """의뢰 카드 3장 (펼친 3장은 고른 것까지 모두 다시 섞어 넣는다)"""
    items = gigs.get("gigs", gigs) if isinstance(gigs, dict) else list(gigs)
    return rng.sample(items, min(3, len(items)))


def _range(spec):
    """주사위 범위 [2, 5] → (2, 5). {"range": [...]} 모양도 읽는다. 없으면 None"""
    if isinstance(spec, dict):
        spec = spec.get("range")
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        return int(spec[0]), int(spec[1])
    return None


def settle(player, dice: tuple) -> dict:
    """맡은 의뢰 정산 (규칙 문서: 프리랜서 › 정산).
    보수(입소문이면 2배)를 받고, 정산 주사위 합이 그 카드의 risk 범위면 사고(카드의 stat으로 피해 감소),
    jackpot 범위면 bonus(돈·행복·다음 의뢰 2배)를 받는다. 카드에 범위가 없으면 사고·대박도 없다.
    카드의 stats(무료 의뢰 센스 +3)는 정산 때 더한다. '쉰다'였으면 행복 +50.
    화면용 이벤트 dict(kind "gig")를 돌려준다."""
    gig = player.gig
    player.gig = None

    if gig is None:
        return None

    if gig == "rest":
        actual_happy = player.add_happiness(REST_HAPPINESS)
        return {
            "kind": "gig",
            "name": "한 바퀴 안식월",
            "description": "의뢰를 쉬며 재충전했습니다.",
            "money": 0,
            "happiness": actual_happy,
        }

    d1, d2 = int(dice[0]), int(dice[1])
    total = d1 + d2

    pay = int(gig.get("pay", gig.get("money", 0)))
    doubled = bool(getattr(player, "gig_double", False))
    if doubled:
        pay *= 2
        player.gig_double = False

    happiness = int(gig.get("happiness", 0))
    extra_money = 0
    extra_happy = 0
    outcome = "보통"
    lines = [f"보수 {pay:,}만원" + (" (입소문 덕분에 2배!)" if doubled else ""),
             f"정산 주사위 {d1} + {d2} = {total}"]

    accident = gig.get("accident") if isinstance(gig.get("accident"), dict) else {}
    bonus = gig.get("bonus") if isinstance(gig.get("bonus"), dict) else {}
    if not bonus and isinstance(gig.get("jackpot"), dict):
        bonus = gig["jackpot"]
    risk = _range(gig.get("risk")) or _range(accident) or _range(gig.get("accident_range"))
    jackpot = _range(gig.get("jackpot")) or _range(gig.get("jackpot_range"))

    if risk and risk[0] <= total <= risk[1]:
        outcome = "사고"
        base_m = int(accident.get("money", 0))
        base_h = int(accident.get("happiness", 0))
        reduce_stat = gig.get("stat") or accident.get("stat") or gig.get("reduce_stat") or "체력"
        stat_val = int(player.player_stats.get(reduce_stat, 0))
        athlete = (player.player_character or {}).get("name") == "운동부"
        use_ins = bool(getattr(player, "insurance", False))

        extra_money = reduce_damage(base_m, stat_val, athlete=athlete, insurance=use_ins) if base_m < 0 else base_m
        extra_happy = reduce_damage(base_h, stat_val, athlete=athlete, insurance=use_ins) if base_h < 0 else base_h
        if (base_m < 0 or base_h < 0) and use_ins:
            player.insurance = False

        before, after = (base_m, extra_money) if base_m else (base_h, extra_happy)
        unit = "만원" if base_m else ""
        label = "돈" if base_m else "행복"
        pct = ((abs(before) - abs(after)) * 100) // abs(before) if before else 0
        lines.append(f"사고: {accident.get('text', '')}")
        lines.append(f"{label} {before:,}{unit} → {after:,}{unit} ({reduce_stat} {stat_val} 덕분에 {pct}% 덜 아팠어요)")
    elif jackpot and jackpot[0] <= total <= jackpot[1]:
        outcome = "대박"
        extra_money = int(bonus.get("money", 0))
        extra_happy = int(bonus.get("happiness", 0))
        if bonus.get("double_next") or bonus.get("next_double"):
            player.gig_double = True
        lines.append(f"대박: {bonus.get('text', '')}")

    total_money = player.add_money(pay + extra_money) if (pay + extra_money) else 0
    total_happy = player.add_happiness(happiness + extra_happy) if (happiness + extra_happy) else 0
    actual_stats = {}
    for stat, value in (gig.get("stats") or {}).items():
        if value:
            actual_stats[stat] = player.add_stat(stat, int(value))

    return {
        "kind": "gig",
        "name": f"의뢰 정산: {gig.get('name', '프리랜서')}",
        "description": gig.get("quote", ""),
        "money": total_money,
        "happiness": total_happy,
        "stats": actual_stats,
        "lines": lines,
        "outcome": outcome,
    }
