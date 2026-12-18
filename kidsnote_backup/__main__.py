"""사용법: kidsnote-backup <명령> [옵션]   (또는 python -m kidsnote_backup ...)

  sync        키즈노트에서 새 사진·글을 받고 index.html을 다시 만든다
  share       받아 둔 사진을 구글 포토 앨범에 올린다(선택 기능, docs/google-photos-setup.md)
  all         sync → backup → share (자동 실행용, 설정 안 된 단계는 건너뜀)
  backup      사진 폴더를 백업 디스크로 복사한다(추가·변경만, 지우지 않음)
  render      다운로드 없이 index.html만 다시 만든다
  save-login  키즈노트 아이디·비밀번호를 운영체제 비밀번호 저장소에 저장한다(자동 실행용)
  schedule    자동 실행 등록(--time 21:00 --days weekdays|daily), 해제는 --remove
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import sys

from . import __version__
from .gphotos import CONFIG_DIR

CONFIG = os.path.join(CONFIG_DIR, "config.json")
KEYRING_SERVICE = "kidsnote-backup"
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Pictures", "Kidsnote")
log = logging.getLogger("kidsnote_backup")


def load_config() -> dict:
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(cfg: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG)


def _keyring():
    import keyring
    return keyring


def credentials(cfg: dict, interactive: bool) -> tuple[str, str]:
    user = cfg.get("username")
    pw = None
    if user:
        try:
            pw = _keyring().get_password(KEYRING_SERVICE, user)
        except Exception as e:  # 저장소를 쓸 수 없는 환경(예: 화면 없는 Linux)
            log.warning("비밀번호 저장소를 읽지 못했습니다: %s", e)
    if user and pw:
        return user, pw
    if not interactive:
        raise SystemExit("저장된 로그인 정보가 없습니다. 먼저 'save-login'을 실행해 주세요.")
    user = input(f"키즈노트 아이디{f' [{user}]' if user else ''}: ").strip() or user
    pw = getpass.getpass("키즈노트 비밀번호(화면에 안 보임): ")
    cfg["username"] = user
    save_config(cfg)
    return user, pw


def child_dirs(out: str) -> list[tuple[str, str]]:
    if not os.path.isdir(out):
        return []
    return [(os.path.join(out, d), d) for d in sorted(os.listdir(out))
            if os.path.isdir(os.path.join(out, d, "data", "items"))]


def cmd_sync(cfg: dict, out: str, interactive: bool, account: str | None = None) -> int:
    from .client import KidsnoteClient, KidsnoteError
    from .render import render
    from .sync import sync_child
    if account:  # 다른 계정에서 한 번만 받기: 아무것도 저장하지 않음
        user = account
        pw = getpass.getpass(f"{account} 키즈노트 비밀번호(화면에 안 보임): ")
    else:
        try:
            user, pw = credentials(cfg, interactive)
        except SystemExit as e:  # 받기만 실패로 남기고 백업·구글 포토는 계속
            log.error("%s", e)
            return 1
    c = KidsnoteClient()
    failed = 0
    try:
        c.login(user, pw)
        for child in c.children():
            folder = cfg.get("children", {}).get(child.name)
            if account and not folder:
                log.warning("[%s] 폴더가 정해지지 않아 건너뜁니다. 같은 아이라면 "
                            "--child-folder %s=폴더이름 을 붙여 다시 실행하세요.", child.name, child.name)
                continue
            path, st = sync_child(c, child, out, folder)
            html = render(path, child.name)
            failed += st.failed
            log.info("[%s] 항목 %d개 확인, 새 파일 %d개, 실패 %d개 → %s",
                     child.name, st.items, st.new_files, st.failed, html)
    except KidsnoteError as e:
        log.error("%s", e)
        return 1
    return 1 if failed else 0


def backup_settings(cfg: dict, out: str) -> dict | None:
    """백업 설정을 돌려준다. 예전 형식(볼륨 레이블)은 표식 파일 방식으로 한 번 옮긴다."""
    from .backup import legacy_volume_label, mark_target
    b = cfg.get("backup")
    if not b:
        return None
    if "id" not in b and b.get("label"):
        if legacy_volume_label(b["dest"]) == b["label"]:
            b = {"source": b.get("source") or os.path.dirname(out), "dest": b["dest"],
                 "id": mark_target(b["dest"])}
            cfg["backup"] = b
            save_config(cfg)
            log.info("백업 설정을 새 방식(표식 파일)으로 옮겼습니다.")
        else:
            return {"source": b.get("source") or os.path.dirname(out), "dest": b["dest"], "id": None}
    return b


def setup_logging(out: str) -> None:
    for s in (sys.stdout, sys.stderr):
        if s is not None and hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    handlers: list[logging.Handler] = [
        logging.FileHandler(os.path.join(out, "kidsnote.log"), encoding="utf-8")]
    if sys.stdout is not None:  # pythonw(창 없는 자동 실행)에서는 None
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S", handlers=handlers)
    # 구글 로그인 콜백 요청 줄(인증 코드 포함)이 로그 파일에 남지 않게 한다. 로그인 주소는 화면에 따로 출력됨.
    logging.getLogger("google_auth_oauthlib").setLevel(logging.WARNING)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kidsnote-backup", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["sync", "share", "all", "backup", "render",
                                       "save-login", "schedule"])
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--out", help=f"저장 위치 (기본: {DEFAULT_OUT}, 한 번 지정하면 기억)")
    p.add_argument("--since", help="share: 이 날짜(YYYY-MM-DD) 이후 것만 올리기(기억)")
    p.add_argument("--child-folder", metavar="이름=폴더", action="append",
                   help="아이 폴더 이름 지정, 예: 홍길동=Gildong (기억)")
    p.add_argument("--backup-to", metavar="경로", help="백업 위치 지정, 예: E:\\Photos 또는 /Volumes/Backup/Photos (기억)")
    p.add_argument("--backup-from", metavar="경로",
                   help="백업할 원본 폴더 (기본: 저장 위치, 예: 사진 전체 폴더) (기억)")
    p.add_argument("--account", metavar="아이디",
                   help="sync: 다른 키즈노트 계정으로 한 번만 받기(저장 안 함), 같은 아이 폴더에 합침")
    p.add_argument("--time", default="21:00", help="schedule: 실행 시각 HH:MM (기본 21:00)")
    p.add_argument("--days", choices=["weekdays", "daily"], default="weekdays",
                   help="schedule: 평일만 또는 매일 (기본 weekdays)")
    p.add_argument("--remove", action="store_true", help="schedule: 자동 실행 해제")
    p.add_argument("--auto", action="store_true", help="자동 실행: 아무것도 묻지 않음")
    a = p.parse_args(argv)

    cfg = load_config()
    if a.out:
        cfg["out"] = os.path.abspath(a.out)
        save_config(cfg)
    for pair in a.child_folder or []:
        name, _, folder = pair.partition("=")
        if not name.strip() or not folder.strip():
            p.error("--child-folder 는 이름=폴더 형식이어야 합니다.")
        cfg.setdefault("children", {})[name.strip()] = folder.strip()
        save_config(cfg)
    out = cfg.get("out", DEFAULT_OUT)
    if a.backup_to or a.backup_from:
        from .backup import mark_target
        b = cfg.get("backup") or {}
        if a.backup_to:
            b["dest"] = os.path.abspath(a.backup_to)
            b["id"] = mark_target(b["dest"])
            b.pop("label", None)
        if a.backup_from:
            b["source"] = os.path.abspath(a.backup_from)
        if "dest" not in b:
            p.error("--backup-from 은 --backup-to 와 함께 처음 지정해 주세요.")
        b.setdefault("source", out)
        cfg["backup"] = b
        save_config(cfg)
    os.makedirs(out, exist_ok=True)
    setup_logging(out)

    if a.command == "save-login":
        user = input("키즈노트 아이디: ").strip()
        pw = getpass.getpass("키즈노트 비밀번호(화면에 안 보임): ")
        try:
            _keyring().set_password(KEYRING_SERVICE, user, pw)
        except Exception as e:
            raise SystemExit(f"비밀번호 저장소에 저장하지 못했습니다: {e}")
        cfg["username"] = user
        save_config(cfg)
        print("저장했습니다(운영체제 비밀번호 저장소).")
        return 0
    if a.command == "schedule":
        from . import schedule
        print(schedule.remove() if a.remove else schedule.install(a.time, a.days, out))
        return 0
    if a.command == "render":
        from .render import render
        from .sync import child_name
        for path, _ in child_dirs(out):
            log.info("%s", render(path, child_name(path)))
        return 0

    # 순서: 다운로드 → 백업(로컬, 가장 중요) → 구글 포토(실패해도 앞 단계에 영향 없음)
    rc = 0
    if a.command in ("sync", "all"):
        rc = cmd_sync(cfg, out, interactive=not a.auto, account=a.account)
    if a.command in ("backup", "all"):
        from .backup import run_backup
        b = backup_settings(cfg, out)
        if not b:
            if a.command == "backup":
                log.info("백업 위치가 설정되지 않았습니다 (--backup-to 로 지정).")
        elif not run_backup(b["source"], b["dest"], b.get("id")):
            rc = rc or 2
    if a.command in ("share", "all"):
        from .gphotos import TOKEN, upload_child
        from .sync import child_name
        if a.command == "all" and not os.path.exists(TOKEN):
            pass  # 구글 포토는 선택 기능: 연결하지 않았으면 조용히 건너뜀
        else:
            try:
                if a.command == "share" and not a.auto and not os.path.exists(TOKEN):
                    # 올릴 게 없어도 직접 실행한 share 는 로그인부터 받아 둔다(자동 실행이 쓸 토큰)
                    from .gphotos import _session
                    _session(interactive=True)
                    log.info("구글 로그인 완료")
                for path, _ in child_dirs(out):
                    name = child_name(path)
                    n = upload_child(path, name, a.since or cfg.get("share_since"),
                                     interactive=not a.auto)
                    log.info("[%s] 구글 포토에 %d개 올림", name, n)
                if a.since:
                    cfg["share_since"] = a.since
                    save_config(cfg)
            except (SystemExit, Exception) as e:
                log.error("구글 포토 올리기 실패: %s", e)
                rc = rc or 3
    return rc


if __name__ == "__main__":
    sys.exit(main())
