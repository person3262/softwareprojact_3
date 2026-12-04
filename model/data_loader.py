"""
model/data_loader.py  —  [팀원 담당] data/*.json 읽기 (규칙 문서: 데이터 파일 형식)

JSON의 "_설명", "_출처" 키는 사람이 읽는 설명이라 무시한다.
"""
import json
import os

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
FILES = ["settings", "scale", "characters", "board", "jobs", "events", "golden_keys", "shop",
         "companies", "exam_doctor", "business", "gigs", "art"]
META_KEYS = {"_설명", "_출처"}


def _strip_meta(data):
    """사람이 읽는 설명용 키("_설명", "_출처")를 제거한다."""
    if isinstance(data, dict):
        return {k: v for k, v in data.items() if k not in META_KEYS}
    return data


def load_json(name: str) -> dict:
    """data/<name>.json을 읽는다. 파일이 없거나 깨졌으면 어떤 파일인지 알 수 있는 오류를 낸다."""
    path = os.path.join(DATA_DIR, f"{name}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError as e:
        raise FileNotFoundError(f"데이터 파일을 찾을 수 없습니다: {name}.json ({path})") from e
    except json.JSONDecodeError as e:
        raise ValueError(f"데이터 파일 형식이 깨졌습니다: {name}.json ({e})") from e
    except OSError as e:
        raise OSError(f"데이터 파일을 읽는 중 오류가 발생했습니다: {name}.json ({e})") from e

    return _strip_meta(raw)


def load_all() -> dict:
    """{"settings": ..., "jobs": [...], ...} 한 번에 읽기.
    exam_doctor.json은 읽기 실패 시 None으로 두어, 게임 시작 때 의사 선택만 막을 수 있게 한다."""
    result = {}
    for name in FILES:
        if name == "exam_doctor":
            try:
                result[name] = load_json(name)
            except (FileNotFoundError, ValueError, OSError):
                result[name] = None
        else:
            result[name] = load_json(name)
    return result