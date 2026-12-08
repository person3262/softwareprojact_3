"""
model/rules/titles.py  —  [팀원 담당] 인생 칭호 (규칙 문서: 게임 끝과 결과 › 인생 칭호)

게임 동안 Player.record에 모은 기록으로 결과 화면에 붙일 칭호를 정한다.
위에서부터 차례로 붙이고 한 사람에게 최대 2개. 하나도 없으면 '무난한 인생'.
같은 값이면 함께 받는다.
"""
from model.rules.exam import RETRY_NAMES

MAX_TITLES = 2
DEFAULT_TITLE = ("무난한 인생", "큰 사건 없이 무사히 노년까지")

# (기록 이름, 최소 값, 칭호 만드는 함수) — 기록 값이 가장 큰 사람이 받는다
RECORD_TITLES = [
    ("exam_tries", 2, lambda n: (f"{RETRY_NAMES.get(n, f'{n}수')}의 아이콘", f"국가고시 {n}번 도전")),
    ("badluck", 3, lambda n: ("파란만장", f"불행 카드 {n}장")),
    ("luck", 3, lambda n: ("인생 2회차", f"행운 카드 {n}장")),
    ("double", 3, lambda n: ("더블의 신", f"더블 {n}번")),
    ("invest_gain", 1, lambda n: ("투자의 신", f"투자로 {n:,}만원 벌었다")),
    ("invest_loss", 1, lambda n: ("개미 투자자", f"투자로 {n:,}만원 잃었다")),
    ("gift_given", 1, lambda n: ("인싸 하객", f"축의금·돌잔치로 {n:,}만원 냈다")),
    ("gift_received", 1, lambda n: ("축의금 부자", f"축의금·돌잔치로 {n:,}만원 받았다")),
    ("expose_used", 1, lambda n: ("단톡방 빌런", f"단톡방 박제 {n}번")),
    ("reported", 1, lambda n: ("세무서 단골", f"익명 제보를 {n}번 당했다")),
]


def _record(player, key: str) -> int:
    if key == "children":
        return int(getattr(player, "children", 0))
    return int(getattr(player, "record", {}).get(key, 0))


def titles(players: list) -> dict:
    """{이름: [(칭호, 이유), ...]}"""
    result = {p.player_name: [] for p in players}

    def give(player, title: str, reason: str) -> None:
        if len(result[player.player_name]) < MAX_TITLES:
            result[player.player_name].append((title, reason))

    # 돈과 행복이 엇갈린 인생 (2명 이상일 때)
    if len(players) >= 2:
        by_money = sorted(players, key=lambda p: p.player_money, reverse=True)
        by_happy = sorted(players, key=lambda p: p.player_happiness, reverse=True)
        richest, poorest = by_money[0], by_money[-1]
        happiest, saddest = by_happy[0], by_happy[-1]
        if richest is saddest and richest.player_money > by_money[1].player_money:
            give(richest, "돈은 많은데…", "돈은 1등, 행복은 꼴찌")
        if happiest is poorest and happiest.player_happiness > by_happy[1].player_happiness:
            give(happiest, "행복 부자 통장 거지", "행복은 1등, 돈은 꼴찌")

    rules = RECORD_TITLES + [("children", 2, lambda n: ("다둥이 부모", f"아이 {n}명"))]
    for key, minimum, make in rules:
        best = max((_record(p, key) for p in players), default=0)
        if best < minimum:
            continue
        title, reason = make(best)
        for p in players:
            if _record(p, key) == best:
                give(p, title, reason)

    for p in players:
        if not result[p.player_name]:
            result[p.player_name].append(DEFAULT_TITLE)
    return result
