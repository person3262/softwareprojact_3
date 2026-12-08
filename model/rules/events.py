"""
model/rules/events.py  —  [팀원 담당] 행운·불행 이벤트 (규칙 문서: 이벤트)
"""
from common.constants import STAGES
from model.rules.income import MAX_PROMOTION
from model.rules.scale import SIZES, value as scale_value

STAT_KEYS = ("지력", "체력", "센스")


def _stage_name(player) -> str:
    """수치 계산에 쓸 인생 단계 이름. 의대생(수험생)은 청년기 수치를 쓴다."""
    if getattr(player, "job_state", "none") == "student":
        return "청년기"
    idx = max(0, min(len(STAGES) - 1, int(player.player_age)))
    return STAGES[idx]


def pick_event(events: list, player, kind: str, rng):
    """그 사람의 단계에 맞는 이벤트를 하나 뽑는다.
    유아기·청년기·노년기: 그 단계 표 / 성년기·중년기: 내 직업 3개 + 공통(승진 + 결혼 또는 출산) /
    의대생: 청년기 이벤트 + 수험생 이벤트 (청년기 수치)"""
    items = events.get("events", events) if isinstance(events, dict) else events
    same_kind = [e for e in items if e.get("kind", e.get("type")) == kind]

    is_student = getattr(player, "job_state", "none") == "student"
    stage_idx = max(0, min(len(STAGES) - 1, int(player.player_age)))
    stage = STAGES[stage_idx]
    job_id = (player.player_job or {}).get("id")
    job_name = (player.player_job or {}).get("name")

    pool = []
    for e in same_kind:
        e_stage = e.get("stage")
        e_stages = e.get("stages") or ([e_stage] if e_stage else [])
        e_job = e.get("job")

        if is_student:
            if "청년기" in e_stages or "수험생" in e_stages or e_job in ("student", "의대생"):
                pool.append(e)
        elif stage in ("유아기", "청년기", "노년기"):
            if stage in e_stages and not e_job:
                pool.append(e)
        else:
            # 성년기·중년기: 내 직업 + 공통
            stage_ok = (not e_stages) or (stage in e_stages) or ("성년기·중년기" in e_stages) or ("성인" in e_stages)
            job_ok = (e_job in (None, "", "common", "공통")) or (e_job in (job_id, job_name))
            if stage_ok and job_ok:
                pool.append(e)

    # 가족 이벤트: 결혼 전에는 출산이 나오지 않고, 결혼한 뒤에는 결혼 자리에 출산이 나온다
    married = bool(getattr(player, "married", False))
    pool = [e for e in pool
            if not (e.get("special") == "marry" and married) and not (e.get("special") == "birth" and not married)]

    candidates = pool if pool else same_kind
    return rng.choice(candidates)


def reduce_damage(base: int, stat_value: int, athlete: bool = False, insurance: bool = False) -> int:
    """불행 피해 감소. base는 음수(피해).
    실제 피해 = 기본 피해 × (200 − 능력치) ÷ 200 → 운동부 ×80÷100 → 보험 ×50÷100 (모두 정수 나눗셈)
    예) reduce_damage(-50, 34) → -41"""
    if base >= 0:
        return int(base)

    mag = abs(int(base))
    stat = max(0, min(100, int(stat_value)))
    mag = (mag * (200 - stat)) // 200
    if athlete:
        mag = (mag * 80) // 100
    if insurance:
        mag = (mag * 50) // 100
    return -mag


def _resolve_amount(scale: dict, stage: str, key: str, raw) -> int:
    if raw is None:
        return 0
    if isinstance(raw, (int, float)):
        return int(raw)
    return scale_value(scale, stage, key, str(raw))


def effects_of(event: dict) -> dict:
    """이벤트 효과 {"money": "+적당히", "happiness": "-조금", "지력": "+조금", ...}.
    events.json은 효과를 "effects" 안에 적는다. 예전처럼 최상위에 money/happiness/stats가 있어도 읽는다."""
    effects = dict(event.get("effects") or {})
    for key in ("money", "happiness") + STAT_KEYS:
        if key in event and key not in effects:
            effects[key] = event[key]
    if isinstance(event.get("stats"), dict):
        for key, val in event["stats"].items():
            effects.setdefault(key, val)
    return effects


def size_of(event: dict) -> str:
    """효과 크기 중 가장 큰 단어 ("조금"/"적당히"/"많이"). NPC가 불운→행운 변경권을 쓸지 정할 때 쓴다."""
    words = [str(v).strip().lstrip("+-").strip() for v in effects_of(event).values()]
    words = [w for w in words if w in SIZES]
    return max(words, key=lambda w: SIZES[w]) if words else ""


def resolve_effects(player, effects: dict, scale: dict, multiplier: int = 1, rng=None) -> tuple:
    """크기 단어를 그 사람 단계의 숫자로 바꾼다 → (돈, 행복, {능력치: 값}). 피해 감소는 하지 않는다.
    "random_stat"(능력치 하나를 무작위로, 예: '대회 입상')은 rng가 있을 때만 고른다 (미리보기에서는 빼고 계산)."""
    scale_table = scale.get("scale", scale) if isinstance(scale, dict) else scale
    stage = _stage_name(player)
    mult = int(multiplier)
    money = _resolve_amount(scale_table, stage, "money", effects.get("money")) * mult
    happiness = _resolve_amount(scale_table, stage, "happiness", effects.get("happiness")) * mult
    stats = {}
    for s in STAT_KEYS:
        if effects.get(s) is not None:
            stats[s] = _resolve_amount(scale_table, stage, s, effects[s]) * mult
    if effects.get("random_stat") is not None and rng is not None:
        picked = rng.choice(STAT_KEYS)
        stats[picked] = stats.get(picked, 0) + _resolve_amount(scale_table, stage, picked, effects["random_stat"]) * mult
    return money, happiness, stats


def choice_options(player, event: dict, scale: dict) -> list:
    """선택 이벤트('지갑을 주웠다')의 선택지를 화면·NPC용 dict로: [{"name", "money", "happiness", "stats"}, ...]"""
    options = []
    for choice in event.get("choices") or []:
        money, happiness, stats = resolve_effects(player, choice.get("effects") or {}, scale)
        options.append({"name": choice.get("label", "선택"), "money": money, "happiness": happiness,
                        "stats": {k: v for k, v in stats.items() if v}})
    return options


def with_choice(event: dict, index: int) -> dict:
    """고른 선택지의 효과로 바꾼 이벤트 (이름 뒤에 선택지를 붙인다)"""
    choices = event.get("choices") or []
    if not choices:
        return event
    choice = choices[max(0, min(len(choices) - 1, int(index or 0)))]
    chosen = {k: v for k, v in event.items() if k != "choices"}
    chosen["effects"] = dict(choice.get("effects") or {})
    chosen["name"] = f"{event.get('name', '')}: {choice.get('label', '')}"
    return chosen


def _apply_special(player, special: str, lines: list) -> None:
    """특수 효과 (규칙 문서: 이벤트 › 특성과 지속 효과, 수험생 이벤트)"""
    if special == "promote":
        if int(getattr(player, "income_bonus", 0)) < MAX_PROMOTION:
            player.income_bonus += 1
            lines.append(f"매 턴 수입 +10% (승진 {player.income_bonus}/{MAX_PROMOTION})")
        else:
            lines.append(f"이미 {MAX_PROMOTION}번 승진해서 수입은 그대로다.")
    elif special == "marry":
        if getattr(player, "married", False):
            lines.append("이미 결혼했다. 결혼기념일 여행을 다녀왔다.")
        else:
            player.married = True
            lines.append("지속 효과: 매 턴 행복 +5")
    elif special == "birth":
        player.children = int(getattr(player, "children", 0)) + 1
        lines.append(f"지속 효과: 매 턴 행복 +5, 돈 -50만원 (아이 {player.children}명)")
    elif special == "rest":
        player.skip_turns += 1                  # 카드에 '다음 턴 1번 쉽니다'가 따로 나온다
    elif special == "exam_hint":
        if int(getattr(player, "exam_level", 1)) < 5:
            player.exam_level += 1
            lines.append(f"다음 시험이 한 단계 쉬워졌다 ({player.exam_level}단계).")
        else:
            player.exam_bonus_seconds = 5
            lines.append("다음 시험 제한 시간 +5초")


def apply_event(player, event: dict, scale: dict, multiplier: int = 1, rng=None, reasons=None) -> dict:
    """이벤트를 적용하고 화면용 dict를 돌려준다.
    효과는 events.json의 "effects"(크기 단어)를 그 단계 숫자로 바꿔 쓰고, 설명은 "text"를 쓴다.
    불행이면 base_money/base_happiness(줄기 전), reduce_stat, reduce_value, reduce_percent도 넣는다
    → 화면에 '행복 -50 → -41, 체력 34 덕분에 18% 덜 아팠어요'가 나온다.
    special(승진·결혼·출산·과로·족보)은 지속 효과를 남기고 lines에 설명을 붙인다."""
    kind = event.get("kind", event.get("type", "luck"))
    base_money, base_happiness, raw_stats = resolve_effects(player, effects_of(event), scale, multiplier, rng=rng)
    lines = []
    if reasons:                                 # 배수가 붙은 이유 (더블 보너스, '행운 보상 2배' 카드)
        lines.extend(reasons)
    elif int(multiplier) > 1:
        lines.append("황금열쇠 '행운 보상 2배' 적용!")

    money_delta = base_money
    happy_delta = base_happiness
    reduce_stat = None
    reduce_value = 0
    reduce_percent = 0

    if kind == "badluck":
        reduce_stat = event.get("reduce_stat") or event.get("stat") or "체력"
        reduce_value = int(player.player_stats.get(reduce_stat, 0))
        athlete = (player.player_character or {}).get("name") == "운동부"
        use_insurance = bool(getattr(player, "insurance", False))

        has_damage = (base_money < 0) or (base_happiness < 0)
        if base_money < 0:
            money_delta = reduce_damage(base_money, reduce_value, athlete=athlete, insurance=use_insurance)
        if base_happiness < 0:
            happy_delta = reduce_damage(base_happiness, reduce_value, athlete=athlete, insurance=use_insurance)
        if has_damage and use_insurance:
            player.insurance = False
            lines.append("보험 덕분에 피해가 절반으로 줄었다.")

        # 화면 표시용 감소율(%) 계산
        ref_base = abs(base_money) if base_money < 0 else abs(base_happiness)
        ref_actual = abs(money_delta) if base_money < 0 else abs(happy_delta)
        if ref_base > 0:
            reduce_percent = ((ref_base - ref_actual) * 100) // ref_base

    actual_money = player.add_money(money_delta) if money_delta else 0
    actual_happiness = player.add_happiness(happy_delta) if happy_delta else 0
    actual_stats = {}
    for s, amt in raw_stats.items():
        if amt:
            actual_stats[s] = player.add_stat(s, amt)

    # 특수 효과 (쉬는 턴 등)
    skip_before = player.skip_turns
    skip = int(event.get("skip_turns", 0))
    if skip > 0:
        player.skip_turns += skip
    if event.get("special"):
        _apply_special(player, event["special"], lines)
    skip = player.skip_turns - skip_before

    result = {
        "kind": kind,
        "name": event.get("name", ""),
        "description": event.get("description") or event.get("text", ""),
        "money": actual_money,
        "happiness": actual_happiness,
        "stats": actual_stats,
        "lines": lines,
        "size": size_of(event),
    }
    if skip > 0:
        result["skip_turns"] = skip

    if kind == "badluck":
        result["base_money"] = base_money
        result["base_happiness"] = base_happiness
        result["reduce_stat"] = reduce_stat
        result["reduce_value"] = reduce_value
        result["reduce_percent"] = reduce_percent

    return result
