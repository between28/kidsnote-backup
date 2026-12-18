"""키즈노트·구글에 접속하지 않고 가짜 데이터로 전체 흐름을 확인한다.

    python -m pytest tests -q
"""
import io
import json
import os

import piexif
from PIL import Image

from kidsnote_backup import gphotos
from kidsnote_backup.client import Child
from kidsnote_backup.render import render
from kidsnote_backup.sync import sync_child


def jpeg_bytes(color):
    b = io.BytesIO()
    Image.new("RGB", (1200, 900), color).save(b, "JPEG")
    return b.getvalue()


REPORTS = [
    {"id": 812345, "date_written": "2026-12-17", "created": "2026-12-17T08:10:00Z",
     "content": "오늘은 눈이 와서 창밖을 보며 이야기를 나눴어요.\n낮잠도 푹 잤어요.",
     "author_name": "김하늘", "class_name": "해님반", "weather": "snow",
     "meal_status": "fixed", "sleep_hour": "between_1_2",
     "attached_images": [{"id": 1, "original": "https://kids-i.kakaocdn.net/a/1.jpg"},
                         {"id": 2, "original": "https://kids-i.kakaocdn.net/a/2.jpeg"}],
     "attached_video": {"id": 9, "high": "https://kids-v.kakaocdn.net/v/video_high.mp4"}},
    {"id": 812000, "date_written": "2026-12-16", "content": "<b>태그</b> 그대로 보여야 함",
     "attached_images": []},
]
ALBUMS = [
    {"id": 90211, "created": "2026-12-15T23:30:00Z", "title": "크리스마스 카드 만들기",
     "content": "", "attached_images": [{"id": 3, "original": "https://kids-i.kakaocdn.net/b/3.jpg"}]},
]


class FakeClient:
    def __init__(self):
        self.downloads = 0

    def items(self, kind, child):
        return [dict(x) for x in (REPORTS if kind == "report" else ALBUMS)]

    def download(self, url, dest):
        self.downloads += 1
        data = b"\x00\x00\x00\x18ftypmp42" if url.endswith(".mp4") else jpeg_bytes("orange")
        with open(dest, "wb") as f:
            f.write(data)


def test_sync_render_share(tmp_path, monkeypatch):
    c = FakeClient()
    base, st = sync_child(c, Child(1, "서연"), str(tmp_path), "Seoyeon")
    assert base.endswith("Seoyeon")
    photos = sorted(os.listdir(os.path.join(base, "photos")))
    # 앨범은 UTC 23:30 → 한국 날짜로 다음 날(12-16)
    assert photos == ["2026-12-16_album-90211_01.jpg",
                      "2026-12-17_report-812345_01.jpg",
                      "2026-12-17_report-812345_02.jpeg",
                      "2026-12-17_report-812345_03.mp4"]
    assert st.new_files == 4 and st.failed == 0
    exif = piexif.load(os.path.join(base, "photos", photos[1]))
    assert exif["Exif"][piexif.ExifIFD.DateTimeOriginal] == b"2026:12:17 17:10:00"
    assert len(os.listdir(os.path.join(base, "thumbs"))) == 3

    # 두 번째 실행: 새로 받는 것 없음
    _, st2 = sync_child(c, Child(1, "서연"), str(tmp_path), "Seoyeon")
    assert st2.new_files == 0 and c.downloads == 4

    render(base, "서연")
    js = open(os.path.join(base, "data.js"), encoding="utf-8").read()
    data = json.loads(js[len("window.KN="):-2])
    es = data["entries"]
    assert [e["d"] for e in es] == ["2026-12-17", "2026-12-16", "2026-12-16"]
    assert es[0]["s"] == ["날씨 눈", "식사 정량", "낮잠 1~2시간"]
    assert es[0]["m"][2] == {"f": "2026-12-17_report-812345_03.mp4", "th": None, "v": True}
    assert os.path.exists(os.path.join(base, "index.html"))

    # 구글 포토: 가짜 세션으로 업로드 흐름 확인
    calls = []

    class Resp:
        def __init__(self, body, text=""):
            self.status_code, self._b, self.text = 200, body, text

        def json(self):
            return self._b

    class FakeSession:
        n = 0

        def post(self, url, json=None, data=None, headers=None, timeout=None):
            calls.append(url.rsplit("/", 1)[-1])
            if url.endswith("/albums"):
                return Resp({"id": "ALB"})
            if url.endswith("/uploads"):
                FakeSession.n += 1
                return Resp(None, f"tok{FakeSession.n}")
            return Resp({"newMediaItemResults": [
                {"uploadToken": ni["simpleMediaItem"]["uploadToken"], "mediaItem": {"id": "M"}}
                for ni in json["newMediaItems"]]})

    monkeypatch.setattr(gphotos, "_session", lambda interactive=True: FakeSession())
    assert gphotos.upload_child(base, "서연") == 4
    assert calls.count("uploads") == 4 and calls.count("albums") == 1
    assert gphotos.upload_child(base, "서연") == 0  # 두 번 올리지 않음
    cap = gphotos.caption("report", REPORTS[0])
    assert cap.startswith("2026.12.17 (목) 알림장\n오늘은 눈이")


def test_backup_adds_never_deletes(tmp_path):
    import os
    from kidsnote_backup.backup import mark_target, run_backup
    src, dst = tmp_path / "Photos", tmp_path / "Backup"
    (src / "Kidsnote").mkdir(parents=True)
    (src / "Kidsnote" / "a.jpg").write_bytes(b"1")
    (src / "Kidsnote" / "x.part").write_bytes(b"partial")
    assert not run_backup(str(src), str(dst), "x")   # 백업 위치(디스크)가 없으면 만들지 않음
    assert not dst.exists()
    dst.mkdir()
    (dst / "old.jpg").write_bytes(b"keep")
    assert not run_backup(str(src), str(dst), "x")   # 표식이 없으면 안 씀(다른 디스크일 수 있음)
    tid = mark_target(str(dst))
    assert mark_target(str(dst)) == tid              # 다시 지정해도 같은 ID
    assert run_backup(str(src), str(dst), tid)
    assert (dst / "Kidsnote" / "a.jpg").read_bytes() == b"1"
    assert (dst / "old.jpg").exists()                # 백업 쪽 파일은 지우지 않음
    assert not (dst / "Kidsnote" / "x.part").exists()  # 받는 중인 파일은 제외
    os.remove(src / "Kidsnote" / "a.jpg")
    (src / "Kidsnote" / "b.jpg").write_bytes(b"22")
    assert run_backup(str(src), str(dst), tid)
    assert (dst / "Kidsnote" / "a.jpg").exists() and (dst / "Kidsnote" / "b.jpg").exists()
    assert not list(dst.rglob("*.bkp-tmp"))


def test_schedule_entries():
    import plistlib
    from kidsnote_backup import schedule
    cmd = ["/opt/my py/python", "-m", "kidsnote_backup", "all", "--auto"]
    line = schedule.cron_line(21, 5, "weekdays", cmd)
    assert line.startswith("5 21 * * 1,2,3,4,5 ") and "'/opt/my py/python'" in line
    assert line.endswith(schedule.CRON_TAG)
    pl = plistlib.loads(schedule.launchd_plist(21, 0, "daily", cmd, "/tmp"))
    assert pl["ProgramArguments"] == cmd and len(pl["StartCalendarInterval"]) == 7
    ps = schedule.windows_script(21, 0, "weekdays", [r"C:\it's\pythonw.exe"] + cmd[1:])
    assert "'C:\\it''s\\pythonw.exe'" in ps and "Monday,Tuesday,Wednesday,Thursday,Friday" in ps
    assert "-At '21:00'" in ps and "StartWhenAvailable" in ps


def test_upload_retries_after_dropped_connection(monkeypatch):
    import requests
    monkeypatch.setattr(gphotos.time, "sleep", lambda s: None)
    calls = {"n": 0}

    class R:
        status_code, text = 200, "tok"

    class S:
        def post(self, url, timeout=None, **kw):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise requests.exceptions.SSLError("EOF occurred in violation of protocol")
            return R()

    assert gphotos._post(S(), "u", "파일 올리기", data=b"x").text == "tok"
    assert calls["n"] == 3


def test_caption_counts_emoji_as_two():
    from kidsnote_backup.gphotos import caption, DESC_MAX
    it = {"id": 1, "date_written": "2026-12-17", "content": "😀" * 600}
    c = caption("report", it)
    assert len(c.encode("utf-16-le")) // 2 <= DESC_MAX and c.endswith("…")


def test_server_values_cannot_escape_folders(monkeypatch):
    import subprocess
    import pytest
    from kidsnote_backup import client, schedule, sync

    bad = {"id": "../../config", "date_written": "../../x/..", "attached_images": []}
    with pytest.raises(ValueError):
        sync.item_id(bad)
    assert sync.item_date("report", {"id": 1, "date_written": "../../x/.."}).count("-") == 2
    assert sync.item_date("report", {"id": 1, "date_written": "2026-12-17T09:00"}) == "2026-12-17"
    assert sync._ext("https://cdn/x/a.exe", "jpg") == "jpg"
    assert sync._ext("https://cdn/x/a.MOV?sig=1", "mp4") == "mov"
    assert client._clean("failed https://cdn/a.jpg?Signature=abc&x=1 here") == "failed https://cdn/a.jpg?… here"
    c = client.KidsnoteClient.__new__(client.KidsnoteClient)
    with pytest.raises(client.KidsnoteError):
        c.download("http://cdn/a.jpg", "unused")

    # crontab 을 읽지 못하면 빈 목록으로 덮어쓰지 않고 멈춘다
    fail = subprocess.CompletedProcess([], 1, "", "permission denied")
    monkeypatch.setattr(schedule, "_run", lambda *a, **k: fail)
    with pytest.raises(SystemExit):
        schedule._crontab()
    none = subprocess.CompletedProcess([], 1, "", "no crontab for user")
    monkeypatch.setattr(schedule, "_run", lambda *a, **k: none)
    assert schedule._crontab() == []
