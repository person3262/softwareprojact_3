"""
model/rules/gig.py  —  [팀원 담당] 프리랜서 의뢰 게시판 (규칙 문서: 직업별 고유 장치 › 프리랜서)
"""
from model.rules.events import reduce_damage


def draw_three(gigs: list, rng) -> list:
    """의뢰 카드 3장 (펼친 3장은 고른 것까지 모두 다시 섞어 넣는다)"""
    items = gigs.get("gigs", gigs) if isinstance(gigs, dict) else list(gigs)
    return rng.sample(items, min(3, len(items)))


def _in_range(total: int, spec, default_fn) -> bool:
    """JSON의 주사위 조건(int, [min, max], None)을 판정한다."""
    if spec is None:
        return default_fn(total)
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        return int(spec[0]) <= total <= int(spec[1])
    if isinstance(spec, int):
        return total == spec
    return default_fn(total)


def settle(player, dice: tuple) -> dict:
    """맡은 의뢰 정산: 보수(gig_double이면 2배) + 정산 주사위로 사고(피해 감소 공식)·대박.
    '쉰다'(player.gig == "rest")였으면 행복 +적당히(+50). 화면용 이벤트 dict(kind "gig")를 돌려준다."""
    gig = player.gig
    player.gig = None

    if gig is None:
        return None

    if gig == "rest":
        actual_happy = player.add_happiness(50)
        return {
            "kind": "gig",
            "name": "프리랜서 휴식",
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
    result_extra = {}

    accident = gig.get("accident") if isinstance(gig.get("accident"), dict) else None
    jackpot = gig.get("jackpot") if isinstance(gig.get("jackpot"), dict) else None

    is_accident = _in_range(
        total,
        accident.get("range") if accident else gig.get("accident_range"),
        lambda t: t <= 4,
    )
    is_jackpot = _in_range(
        total,
        jackpot.get("range") if jackpot else gig.get("jackpot_range"),
        lambda t: t >= 11,
    )

    if is_accident:
        outcome = "사고"
        base_m = int((accident or {}).get("money", gig.get("accident_money", -(pay // 2))))
        base_h = int((accident or {}).get("happiness", gig.get("accident_happiness", -30)))
        reduce_stat = (accident or {}).get("stat") or gig.get("reduce_stat") or "체력"
        stat_val = int(player.player_stats.get(reduce_stat, 0))
        athlete = (player.player_character or {}).get("name") == "운동부"
        use_ins = bool(getattr(player, "insurance", False))

        actual_m = reduce_damage(base_m, stat_val, athlete=athlete, insurance=use_ins) if base_m < 0 else base_m
        actual_h = reduce_damage(base_h, stat_val, athlete=athlete, insurance=use_ins) if base_h < 0 else base_h
        if (base_m < 0 or base_h < 0) and use_ins:
            player.insurance = False

        extra_money = actual_m
        extra_happy = actual_h

        ref_base = abs(base_m) if base_m < 0 else abs(base_h)
        ref_actual = abs(actual_m) if base_m < 0 else abs(actual_h)
        reduce_pct = ((ref_base - ref_actual) * 100) // ref_base if ref_base > 0 else 0
        result_extra.update({
            "base_money": base_m,
            "base_happiness": base_h,
            "reduce_stat": reduce_stat,
            "reduce_value": stat_val,
            "reduce_percent": reduce_pct,
        })
    elif is_jackpot:
        outcome = "대박"
        extra_money = int((jackpot or {}).get("money", gig.get("jackpot_money", pay // 2)))
        extra_happy = int((jackpot or {}).get("happiness", gig.get("jackpot_happiness", 20)))

    total_money = player.add_money(pay + extra_money) if (pay + extra_money) else 0
    total_happy = player.add_happiness(happiness + extra_happy) if (happiness + extra_happy) else 0

    double_note = " (보수 2배)" if doubled else ""
    desc = f"{gig.get('name', '의뢰')} 정산 — 주사위 합 {total} ({outcome}){double_note}"

    res = {
        "kind": "gig",
        "name": f"의뢰 정산: {gig.get('name', '프리랜서')}",
        "description": desc,
        "money": total_money,
        "happiness": total_happy,
        "outcome": outcome,
    }
    res.update(result_extra)
    return res