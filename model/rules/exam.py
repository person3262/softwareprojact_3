"""
model/rules/exam.py  —  [팀원 담당] 의사 국가고시 (규칙 문서: 직업별 고유 장치 › 의사: 국가고시)
"""
from common.constants import STAGES
from model.rules.scale import value as scale_value

RETRY_NAMES = {2: "재수", 3: "삼수", 4: "사수", 5: "오수"}      # 합격 문구 'N수 끝에 ...'


def time_limit(intellect: int, lecture_pass: bool = False) -> int:
    """제한 시간(초) = 10 + 지력 ÷ 10 (+10초 인강 패스). 지력 60 → 16초"""
    return 10 + (int(intellect) // 10) + (10 if lecture_pass else 0)


def _question_key(q: dict):
    return q.get("id", q.get("question"))


def next_question(questions: list, level: int, used: set, rng) -> dict:
    """그 단계에서 아직 안 나온 문제 하나. 다 썼으면 그 단계 문제를 다시 섞는다."""
    items = questions.get("questions", questions) if isinstance(questions, dict) else questions
    level_pool = [q for q in items if int(q.get("level", level)) == int(level)]
    if not level_pool:
        level_pool = list(items)

    available = [q for q in level_pool if _question_key(q) not in used]
    if not available:
        for q in level_pool:
            used.discard(_question_key(q))
        available = list(level_pool)

    chosen = rng.choice(available)
    used.add(_question_key(chosen))
    return chosen


def grade(player, question: dict, answer, scale: dict = None) -> dict:
    """맞히면 합격(의사 확정, 1단계 행복 +많이 / 2~5단계 +조금), 틀리거나 None(시간 초과)이면 불합격.
    반환 이벤트 dict에 "passed": True/False"""
    if getattr(player, "lecture_pass", False):
        player.lecture_pass = False

    correct = question.get("answer")
    passed = (answer is not None) and (answer == correct)

    if passed:
        player.job_state = "employed"
        word = "+많이" if int(player.exam_level) == 1 else "+조금"
        if scale is not None:
            scale_table = scale.get("scale", scale) if isinstance(scale, dict) else scale
            stage = STAGES[max(0, min(len(STAGES) - 1, int(player.player_age)))]
            happy_delta = scale_value(scale_table, stage, "happiness", word)
        else:
            happy_delta = 30 if int(player.exam_level) == 1 else 10

        actual_happy = player.add_happiness(happy_delta)
        if int(player.exam_level) == 1:
            text = "한 번에 합격! 부모님이 동네에 현수막을 거셨다."
        else:
            text = f"{RETRY_NAMES.get(int(player.exam_level), 'N수')} 끝에 드디어 흰 가운을 입었다."
        return {
            "kind": "exam",
            "name": "의사 국가고시 합격!",
            "description": text,
            "money": 0,
            "happiness": actual_happy,
            "passed": True,
        }

    reason = "시간 초과! 내년을 기약하자..." if answer is None else f"정답은 {correct}번이었다."
    return {
        "kind": "exam",
        "name": f"{player.exam_level}단계 불합격",
        "description": reason,
        "money": 0,
        "happiness": 0,
        "passed": False,
    }


def retry(player) -> bool:
    """재수: exam_level + 1. 5단계에서 떨어졌으면 False (불합격 확정 → 다른 직업)"""
    if int(player.exam_level) >= 5:
        return False
    player.exam_level += 1
    return True