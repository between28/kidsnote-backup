"""저장된 원본 데이터(data/items)로 index.html 타임라인 화면을 만든다.

다운로드 없이 언제든 다시 만들 수 있다. 화면 파일(viewer.html)은 그대로 복사하고,
내용은 data.js 한 파일에 담는다(로컬 파일 보안 규칙 때문에 JSON 대신 .js로 둔다).
"""
from __future__ import annotations

import json
import os
import shutil

from .sync import LABEL, item_date, load_items, media_of, thumb_name

# 알림장 상태 값 → 한국어 (키즈노트 코드값)
STATUS = {
    "weather": ("날씨", {"sunny": "맑음", "mostly_cloudy": "구름 많음", "cloudy": "흐림",
                        "overcast": "흐림", "rain": "비", "rainy": "비", "snow": "눈"}),
    "mood_status": ("기분", {"good": "좋음", "normal": "보통", "bad": "나쁨"}),
    "health_status": ("건강", {"good": "좋음", "normal": "보통", "bad": "나쁨"}),
    "meal_status": ("식사", {"fixed": "정량", "more": "많이", "less": "적게", "none": "안 먹음"}),
    "sleep_hour": ("낮잠", {"none": "안 잠", "below_1": "1시간 미만",
                          "between_1_2": "1~2시간", "above_2": "2시간 이상"}),
    "bowel_status": ("배변", {"none": "안 함", "normal": "보통", "hard": "딱딱함", "loose": "묽음"}),
}
VIEWER = os.path.join(os.path.dirname(__file__), "viewer.html")


def author(it: dict) -> str:
    if it.get("author_name"):
        return str(it["author_name"])
    a = it.get("author")
    return str(a.get("name") or "") if isinstance(a, dict) else ""


def entry(it: dict, child_dir: str) -> dict:
    kind = it.get("_kind", "report")
    status = []
    for key, (label, names) in STATUS.items():
        v = it.get(key)
        if v not in (None, ""):
            status.append(f"{label} {names.get(str(v), str(v))}")
    media = []
    for m in media_of(kind, it):
        if not os.path.exists(os.path.join(child_dir, "photos", m.name)):
            continue  # 아직 못 받은 파일은 화면에 넣지 않는다
        th = thumb_name(m.name)
        has_th = os.path.exists(os.path.join(child_dir, "thumbs", th))
        media.append({"f": m.name, "th": th if has_th else None, "v": m.is_video})
    return {
        "k": LABEL[kind],
        "id": it["id"],
        "d": item_date(kind, it),
        "ti": (it.get("title") or "").strip(),
        "c": (it.get("content") or "").strip(),
        "a": author(it),
        "cl": it.get("class_name") or "",
        "s": status,
        "m": media,
    }


def build_entries(child_dir: str) -> list[dict]:
    es = [entry(it, child_dir) for it in load_items(child_dir)]
    es = [e for e in es if e["c"] or e["ti"] or e["m"]]
    es.sort(key=lambda e: (e["d"], e["id"]), reverse=True)
    return es


def render(child_dir: str, child_name: str) -> str:
    data = {"name": child_name, "entries": build_entries(child_dir)}
    tmp = os.path.join(child_dir, "data.js.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("window.KN=")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    os.replace(tmp, os.path.join(child_dir, "data.js"))
    shutil.copyfile(VIEWER, os.path.join(child_dir, "index.html"))
    return os.path.join(child_dir, "index.html")
