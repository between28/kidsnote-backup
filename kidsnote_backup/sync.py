"""키즈노트 → 로컬 폴더 동기화.

저장 구조 (아이 한 명당):
    <아이이름>/photos/2026-12-17_알림장-812345_01.jpg   사진·동영상 전부, 한 폴더
    <아이이름>/thumbs/...                               화면용 작은 사진(지워도 다시 만들어짐)
    <아이이름>/data/items/report-812345.json            키즈노트 원본 데이터(진짜 원본)

몇 번을 실행해도 결과가 같다: 이미 있는 파일은 건너뛰고 새 것만 받는다.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from PIL import Image, ImageOps
import piexif

from .client import Child, KidsnoteClient, KidsnoteError

log = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))
LABEL = {"report": "알림장", "album": "앨범"}      # 화면·설명란 표시용
FILE_TAG = {"report": "report", "album": "album"}  # 파일 이름용(영문: Mac·백업 도구와 호환)
THUMB_SIZE = 480
_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_EXTS = {"jpg", "jpeg", "png", "gif", "heic", "heif", "webp", "bmp", "mp4", "mov", "m4v", "3gp"}


@dataclass
class Media:
    url: str
    name: str      # photos/ 안의 파일 이름
    is_video: bool


def safe_name(s: str) -> str:
    return _BAD.sub("_", s).strip(" .") or "이름없음"


def item_date(kind: str, it: dict) -> str:
    """항목의 한국 날짜 YYYY-MM-DD. 알림장은 작성일, 앨범은 등록 시각 기준."""
    d = str(it.get("date_written") or "")[:10]
    if kind == "report" and _DATE.fullmatch(d):  # 서버 값을 파일 이름에 쓰므로 형식을 확인한다
        return d
    return item_time(it).strftime("%Y-%m-%d")


def item_id(it: dict) -> str:
    """항목 번호. 파일 이름에 쓰이므로 숫자만 허용한다(이상한 값으로 다른 폴더에 쓰는 것을 막음)."""
    v = it.get("id")
    if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
        return str(v)
    if isinstance(v, str) and v.isascii() and v.isdigit():
        return v
    raise ValueError(f"알 수 없는 항목 번호: {v!r}")


def item_time(it: dict) -> datetime:
    """사진에 기록할 시각(한국 시간). 정확한 시각이 없으면 그날 정오."""
    for key in ("created", "modified"):
        v = it.get(key)
        if isinstance(v, str) and len(v) >= 19:
            try:
                dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
                if dt.tzinfo:
                    return dt.astimezone(KST)
            except ValueError:
                pass
    d = str(it.get("date_written") or "")[:10]
    try:
        return datetime.strptime(d, "%Y-%m-%d").replace(hour=12, tzinfo=KST)
    except ValueError:
        return datetime.now(KST)


def _ext(url: str, default: str) -> str:
    ext = os.path.splitext(urlparse(url).path)[1].lower().lstrip(".")
    return ext if ext in _EXTS else default


def media_of(kind: str, it: dict) -> list[Media]:
    """항목 하나의 사진·동영상 목록과 저장할 파일 이름. 이름 규칙은 여기 한 곳에서만 정한다."""
    prefix = f"{item_date(kind, it)}_{FILE_TAG[kind]}-{item_id(it)}"
    out: list[Media] = []
    urls: list[tuple[str, bool]] = []
    for img in it.get("attached_images") or []:
        u = img.get("original") or img.get("large_thumbnail") or img.get("high")
        if u:
            urls.append((u, False))
    videos = [it["attached_video"]] if isinstance(it.get("attached_video"), dict) else []
    videos += [v for v in it.get("attached_videos") or [] if isinstance(v, dict)]
    for v in videos:
        u = v.get("high") or v.get("low") or v.get("original") or v.get("source")
        if u:
            urls.append((u, True))
    for i, (u, vid) in enumerate(urls, 1):
        out.append(Media(u, f"{prefix}_{i:02d}.{_ext(u, 'mp4' if vid else 'jpg')}", vid))
    return out


def thumb_name(media_name: str) -> str:
    return os.path.splitext(media_name)[0] + ".jpg"


# ---------------------------------------------------------------------------
def _write_json(path: str, obj) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _stamp_photo(path: str, when: datetime) -> None:
    """JPEG에 촬영일이 없으면 항목 날짜를 넣는다(카메라 원래 촬영일이 있으면 그대로 둔다)."""
    try:
        exif = piexif.load(path)
    except Exception:
        return  # JPEG가 아니거나 읽을 수 없는 형식
    if exif["Exif"].get(piexif.ExifIFD.DateTimeOriginal):
        return
    stamp = when.strftime("%Y:%m:%d %H:%M:%S").encode()
    exif["Exif"][piexif.ExifIFD.DateTimeOriginal] = stamp
    exif["Exif"][piexif.ExifIFD.DateTimeDigitized] = stamp
    exif["0th"][piexif.ImageIFD.DateTime] = stamp
    exif.pop("thumbnail", None)
    exif["1st"] = {}
    try:
        piexif.insert(piexif.dump(exif), path)
    except Exception as e:  # 깨진 EXIF 등: 사진 자체는 그대로 둔다
        log.debug("촬영일 기록 실패 %s: %s", path, e)


def make_thumb(src: str, dest: str) -> None:
    tmp = dest + ".tmp"
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((THUMB_SIZE, THUMB_SIZE))
        im.convert("RGB").save(tmp, "JPEG", quality=80)
    os.replace(tmp, dest)


@dataclass
class Stats:
    items: int = 0
    new_files: int = 0
    failed: int = 0


def sync_child(client: KidsnoteClient, child: Child, out_root: str, folder: str | None = None,
               kinds=("report", "album")) -> tuple[str, Stats]:
    """folder: 아이 폴더 이름(예: Gildong). 없으면 키즈노트 이름 그대로."""
    base = os.path.join(out_root, safe_name(folder or child.name))
    photos, thumbs, items_dir = (os.path.join(base, d) for d in ("photos", "thumbs", "data/items"))
    for d in (photos, thumbs, items_dir):
        os.makedirs(d, exist_ok=True)
    _write_json(os.path.join(base, "data", "child.json"), {"id": child.id, "name": child.name})
    st = Stats()
    for kind in kinds:
        log.info("[%s] %s 목록 받는 중…", child.name, LABEL[kind])
        for it in client.items(kind, child):
            try:
                iid = item_id(it)
            except ValueError as e:
                log.warning("  건너뜀: %s", e)
                continue
            st.items += 1
            it["_kind"] = kind
            _write_json(os.path.join(items_dir, f"{kind}-{iid}.json"), it)
            when = item_time(it)
            for m in media_of(kind, it):
                dest = os.path.join(photos, m.name)
                if not os.path.exists(dest):
                    try:
                        tmp = dest + ".dl"
                        client.download(m.url, tmp)
                        if not m.is_video:
                            _stamp_photo(tmp, when)
                        os.replace(tmp, dest)
                        ts = when.timestamp()
                        os.utime(dest, (ts, ts))
                        st.new_files += 1
                        log.info("  받음 %s", m.name)
                    except (KidsnoteError, OSError) as e:
                        st.failed += 1
                        log.warning("  실패 %s: %s", m.name, e)
                        continue
                if not m.is_video:
                    tdest = os.path.join(thumbs, thumb_name(m.name))
                    if not os.path.exists(tdest):
                        try:
                            make_thumb(dest, tdest)
                        except Exception as e:
                            log.warning("  썸네일 실패 %s: %s", m.name, e)
    return base, st


def child_name(child_dir: str) -> str:
    """폴더에 기록된 아이 이름(한글). 없으면 폴더 이름."""
    p = os.path.join(child_dir, "data", "child.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f).get("name") or os.path.basename(child_dir)
    return os.path.basename(child_dir)


def load_items(child_dir: str) -> list[dict]:
    d = os.path.join(child_dir, "data", "items")
    if not os.path.isdir(d):
        return []
    out = []
    for fn in os.listdir(d):
        if fn.endswith(".json"):
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                out.append(json.load(f))
    return out
