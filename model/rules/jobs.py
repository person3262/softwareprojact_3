"""
model/rules/jobs.py  —  [팀원 담당] 직업 목록·조건·직업 정하기 (규칙 문서: 직업 5개와 직업 선택 규칙)
"""


def _job_list(jobs) -> list:
    if isinstance(jobs, dict):
        return list(jobs.get("jobs", []))
    return list(jobs)


def _is_doctor(job: dict) -> bool:
    return job.get("id") == "doctor" or job.get("name") == "의사"


def jobs_for(player, jobs: list, exam_available: bool = True) -> list:
    """화면·NPC에 넘길 직업 목록. 평범이는 모든 조건을 10씩 낮춘 사본을 만든다."""
    is_ordinary = (player.player_character or {}).get("name") == "평범이"
    result = []

    for job in _job_list(jobs):
        if not exam_available and _is_doctor(job):
            continue

        copied = dict(job)
        req_key = "requirements" if "requirements" in job else "require"
        if req_key in job and isinstance(job[req_key], dict):
            if is_ordinary:
                copied[req_key] = {k: max(0, int(v) - 10) for k, v in job[req_key].items()}
            else:
                copied[req_key] = dict(job[req_key])
        result.append(copied)

    return result


def can_choose(player, job: dict) -> bool:
    """조건을 모두 넘는지 (common.adapter.meets_requirements를 써도 된다)"""
    reqs = job.get("requirements") or job.get("require") or {}
    stats = getattr(player, "player_stats", {})
    return all(int(stats.get(stat, 0)) >= int(need) for stat, need in reqs.items())


def become(player, job: dict) -> dict:
    """직업을 정한다. 의사는 '의대생'(job_state="student", exam_level=1)이 된다.
    직업을 바꿀 때: 맡은 의뢰는 정산, 작업실 작품은 판매가에 판다."""
    money_delta = 0
    happy_delta = 0
    notes = []

    # 1. 기존 프리랜서 의뢰 정산
    if getattr(player, "gig", None) is not None:
        gig = player.gig
        player.gig = None
        if gig == "rest":
            happy_delta += player.add_happiness(50)
            notes.append("쉬던 의뢰를 마무리했습니다.")
        elif isinstance(gig, dict):
            pay = int(gig.get("pay", gig.get("money", 0)))
            if getattr(player, "gig_double", False):
                pay *= 2
                player.gig_double = False
            if pay:
                money_delta += player.add_money(pay)
            notes.append(f"기존 의뢰({gig.get('name', '프리랜서')})를 정산했습니다.")

    # 2. 기존 예술가 작업실 작품 판매 (판매가 1배)
    if getattr(player, "artworks", None):
        art_total = sum(int(a.get("price", 0)) for a in player.artworks)
        count = len(player.artworks)
        player.artworks.clear()
        if art_total:
            money_delta += player.add_money(art_total)
        notes.append(f"작업실 작품 {count}점을 {art_total:,}만원에 정리했습니다.")

    # 3. 새 직업 적용
    player.player_job = dict(job)
    if _is_doctor(job):
        player.job_state = "student"
        player.exam_level = 1
        title = "의대생 진학"
        desc = "의사가 되기 위해 의대생이 되었습니다. 국가고시에 도전하세요!"
    else:
        player.job_state = "employed"
        title = f"직업 선택: {job.get('name', '')}"
        desc = f"{job.get('name', '')}(으)로 새 출발합니다."

    if notes:
        desc = f"{desc} ({' '.join(notes)})"

    return {
        "kind": "job",
        "name": title,
        "description": desc,
        "money": money_delta,
        "happiness": happy_delta,
    }