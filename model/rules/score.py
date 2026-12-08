"""
model/rules/score.py  —  [팀원 담당] 총점과 순위 (규칙 문서: 노년기, 연금, 게임 끝과 결과)
"""
from common.constants import total_score   # 총점 = 돈 + 행복 × 10 (팀장·팀원 공용)


def _field(p, attr: str, alt: str, default=None):
    if isinstance(p, dict):
        return p.get(attr, p.get(alt, default))
    if hasattr(p, attr):
        return getattr(p, attr)
    return getattr(p, alt, default)


def _name_of(val, default: str = "") -> str:
    if isinstance(val, dict):
        return str(val.get("name", default))
    return str(val) if val else default


def ranking(players: list) -> list:
    """총점 높은 순, 같으면 돈 많은 순.
    [{"name", "job", "money", "happiness", "score", "character", "is_npc"}, ...] → window.show_result(...)"""
    rows = []
    for p in players:
        money = int(_field(p, "player_money", "money", 0))
        happiness = int(_field(p, "player_happiness", "happiness", 0))
        job_val = _field(p, "player_job", "job", None)
        char_val = _field(p, "player_character", "character", None)

        rows.append({
            "name": str(_field(p, "player_name", "name", "")),
            "job": _name_of(job_val, "무직"),
            "money": money,
            "happiness": happiness,
            "score": total_score(money, happiness),
            "character": _name_of(char_val, ""),
            "is_npc": bool(_field(p, "is_npc", "is_npc", False)),
            "order": int(_field(p, "player_id", "id", 0) or 0),     # 차례 순서 = 화면의 플레이어 색
        })

    rows.sort(key=lambda r: (r["score"], r["money"]), reverse=True)
    return rows