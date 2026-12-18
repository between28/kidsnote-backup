"""받아 둔 사진·동영상을 구글 포토 앨범에 올린다(설명란에 날짜와 선생님 글).

구글 정책(2025-03)상 프로그램은 '자기가 만든 앨범'에 올리기만 할 수 있고 공유는 못 한다.
그래서 앨범 공유는 구글 포토 앱에서 한 번만 직접 하고, 그 뒤로는 새 사진이 자동으로 붙는다.
올린 기록은 <아이>/data/gphotos.json 에 남겨 같은 사진을 두 번 올리지 않는다.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
import time
from datetime import date

from .sync import LABEL, item_date, load_items, media_of

log = logging.getLogger(__name__)
API = "https://photoslibrary.googleapis.com/v1"
SCOPES = ["https://www.googleapis.com/auth/photoslibrary.appendonly"]
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".kidsnote-backup")
CLIENT_SECRET = os.path.join(CONFIG_DIR, "client_secret.json")
TOKEN = os.path.join(CONFIG_DIR, "gphotos_token.json")
BATCH = 50          # batchCreate 한 번에 올릴 수 있는 최대 개수
DESC_MAX = 1000     # 설명란 최대 글자 수
WD = "월화수목금토일"


def caption(kind: str, it: dict) -> str:
    d = item_date(kind, it)
    y, m, dd = (int(x) for x in d.split("-"))
    head = f"{y}.{m:02d}.{dd:02d} ({WD[date(y, m, dd).weekday()]}) {LABEL[kind]}"
    parts = [head]
    title, body = (it.get("title") or "").strip(), (it.get("content") or "").strip()
    if title and title != body:
        parts.append(title)
    if body:
        parts.append(body)
    text = "\n".join(parts)
    # 구글은 UTF-16 단위로 센다(이모지 1개 = 2자).
    u16 = lambda s: len(s.encode("utf-16-le")) // 2
    if u16(text) <= DESC_MAX:
        return text
    while u16(text) > DESC_MAX - 1:
        text = text[:-1]
    return text + "…"


def pending(child_dir: str, done: dict, since: str | None) -> list[tuple[str, str]]:
    """아직 안 올린 (파일 이름, 설명) 목록, 오래된 것부터."""
    out = []
    items = sorted(load_items(child_dir), key=lambda it: (item_date(it["_kind"], it), it["id"]))
    for it in items:
        kind = it["_kind"]
        if since and item_date(kind, it) < since:
            continue
        cap = caption(kind, it)
        for m in media_of(kind, it):
            if m.name not in done and os.path.exists(os.path.join(child_dir, "photos", m.name)):
                out.append((m.name, cap))
    return out


def _session(interactive: bool = True):
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(TOKEN):
        creds = Credentials.from_authorized_user_file(TOKEN, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as e:
            log.warning("구글 로그인 갱신 실패, 다시 로그인합니다: %s", e)
            creds = None
    if not creds or not creds.valid:
        if not interactive:
            # 자동 실행 중에는 브라우저 로그인을 기다릴 수 없다(구글 'Testing' 상태는 7일마다 만료)
            raise SystemExit("구글 로그인이 만료되었습니다. 'share'를 직접 한 번 실행해 다시 로그인해 주세요. "
                             "(구글 앱이 '테스트' 상태면 7일마다 만료: docs/google-photos-setup.md 의 '게시' 참고)")
        if not os.path.exists(CLIENT_SECRET):
            raise SystemExit(f"구글 연결 파일이 없습니다: {CLIENT_SECRET}\n"
                             "docs/google-photos-setup.md 를 따라 만들어 주세요.")
        flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET, SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
    os.makedirs(CONFIG_DIR, exist_ok=True)
    fd = os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # 본인만 읽기
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    return AuthorizedSession(creds)


def _post(s, url: str, what: str, tries: int = 5, **kw):
    """네트워크가 잠깐 끊기거나(SSL EOF 등) 구글이 일시 오류(429/5xx)를 내면 기다렸다 다시 시도한다."""
    import requests
    delay = 2.0
    for attempt in range(1, tries + 1):
        try:
            r = s.post(url, timeout=(15, 300), **kw)
            if r.status_code not in (429, 500, 502, 503, 504):
                return _check(r, what)
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = str(e)
        if attempt == tries:
            raise SystemExit(f"구글 포토 {what} 실패({tries}번 시도): {err}")
        log.info("  %s 재시도 %d/%d (%s)", what, attempt, tries - 1, err[:120])
        time.sleep(delay)
        delay *= 2


def _check(r, what: str):
    if r.status_code != 200:
        raise SystemExit(f"구글 포토 {what} 실패 (HTTP {r.status_code}): {r.text[:300]}")
    return r


def upload_child(child_dir: str, child_name: str, since: str | None = None,
                 interactive: bool = True) -> int:
    state_path = os.path.join(child_dir, "data", "gphotos.json")
    state = {"album_id": None, "uploaded": {}}
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as f:
            state.update(json.load(f))
    todo = pending(child_dir, state["uploaded"], since)
    if not todo:
        log.info("[%s] 구글 포토에 새로 올릴 것이 없습니다.", child_name)
        return 0

    s = _session(interactive)
    if not state["album_id"]:
        title = f"{child_name} 어린이집"
        r = _post(s, f"{API}/albums", "앨범 만들기", json={"album": {"title": title}})
        state["album_id"] = r.json()["id"]
        log.info("구글 포토 앨범을 만들었습니다: '%s'. 구글 포토 앱에서 이 앨범을 가족과 공유해 주세요.", title)

    def save():
        tmp = state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, state_path)

    save()
    total = 0
    log.info("[%s] 구글 포토에 %d개 올리는 중…", child_name, len(todo))
    for i in range(0, len(todo), BATCH):
        batch, new_items, names = todo[i:i + BATCH], [], []
        for name, cap in batch:
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
            with open(os.path.join(child_dir, "photos", name), "rb") as f:
                data = f.read()  # 다시 시도할 수 있게 메모리에 (파일당 수 MB)
            try:
                r = _post(s, f"{API}/uploads", f"파일 올리기({name})", data=data, headers={
                    "Content-type": "application/octet-stream",
                    "X-Goog-Upload-Content-Type": mime,
                    "X-Goog-Upload-Protocol": "raw"})
            except SystemExit as e:  # 이 파일만 건너뛰고 다음 실행 때 다시 시도
                log.warning("  %s", e)
                continue
            names.append(name)
            new_items.append({"description": cap,
                              "simpleMediaItem": {"uploadToken": r.text, "fileName": name}})
        if not new_items:
            continue
        r = _post(s, f"{API}/mediaItems:batchCreate", "앨범에 추가",
                  json={"albumId": state["album_id"], "newMediaItems": new_items})
        by_token = {ni["simpleMediaItem"]["uploadToken"]: name
                    for ni, name in zip(new_items, names)}
        for res in r.json().get("newMediaItemResults", []):
            name = by_token.get(res.get("uploadToken"))
            ok = res.get("mediaItem", {}).get("id")
            if name and ok:
                state["uploaded"][name] = ok
                total += 1
            elif name:  # 다음 실행 때 다시 시도한다
                log.warning("  올리기 실패 %s: %s", name, res.get("status"))
        save()  # 한 묶음마다 저장: 중간에 끊겨도 이어서 올린다
        log.info("  %d / %d", min(i + BATCH, len(todo)), len(todo))
    return total
