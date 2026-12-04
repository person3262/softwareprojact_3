"""
model/rules/artwork.py  —  [팀원 담당] 예술가 작품과 회고전 (규칙 문서: 직업별 고유 장치 › 예술가)
"""


def artwork_score(d1: int, d2: int, sense: int) -> int:
    """작품 점수 = 주사위 합 + 센스 ÷ 20. 예) 5 + 4 + 60 ÷ 20 = 12"""
    return int(d1) + int(d2) + (int(sense) // 20)


def grade_of(score: int, grades: list) -> dict:
    """6 이하 망작, 7~9 습작, 10~12 수작, 13 이상 명작 (art.json의 min 값)"""
    ordered = sorted(grades, key=lambda g: int(g.get("min", 0)), reverse=True)
    for g in ordered:
        if score >= int(g.get("min", 0)):
            return g
    return ordered[-1]


def make_artwork(player, art: dict, used_titles: set, rng) -> dict:
    """{"id", "title", "grade", "price"} — 제목은 한 판에서 다시 쓰지 않는다 (다 쓰면 다시 섞기)"""
    art_data = art.get("art", art)
    grades = art_data["grades"]
    titles = art_data["titles"]

    available = [t for t in titles if t not in used_titles]
    if not available:
        used_titles.clear()
        available = list(titles)
    title = rng.choice(available)
    used_titles.add(title)

    d1, d2 = rng.randint(1, 6), rng.randint(1, 6)
    sense = player.player_stats.get("센스", 0)
    score = artwork_score(d1, d2, sense)
    grade = grade_of(score, grades)

    return {
        "id": f"art_{len(used_titles)}_{rng.randint(1000, 9999)}",
        "title": title,
        "grade": grade["name"],
        "price": int(grade["price"]),
        "score": score,
        "text": grade.get("text", ""),
    }


def retrospective(player) -> dict:
    """노년기 회고전: 작업실 작품을 모두 판매가의 2배에 판다. 화면용 이벤트 dict(kind "artwork")"""
    artworks = list(player.artworks)
    player.artworks.clear()

    total = sum(int(a["price"]) * 2 for a in artworks)
    if total:
        player.add_money(total)

    if artworks:
        lines = [f"· {a['title']} ({a['grade']}): +{int(a['price']) * 2:,}만원" for a in artworks]
        desc = f"작품 {len(artworks)}점을 회고전에서 2배 가격에 모두 팔았습니다!"
    else:
        lines = []
        desc = "작업실에 보관된 작품이 없어 조용히 회고전을 마쳤습니다."

    return {
        "kind": "artwork",
        "name": "노년기 회고전",
        "description": desc,
        "money": total,
        "happiness": 0,
        "lines": lines,
    }