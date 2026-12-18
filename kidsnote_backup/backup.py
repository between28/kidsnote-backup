"""사진 폴더를 백업 디스크로 복사한다(Windows·macOS·Linux 공통, 순수 Python).

- 새 파일과 바뀐 파일만 복사하고, 백업 쪽 파일은 절대 지우지 않는다
  (원본에서 실수로 지워도 백업엔 남는다).
- 백업 위치에 표식 파일(.kidsnote-backup-target)을 두고 그 안의 ID가 설정과 같을 때만 쓴다.
  디스크를 빼 두었거나 다른 디스크가 같은 드라이브 문자·마운트 경로를 받아도 거기엔 쓰지 않고,
  디스크가 없을 때 빈 마운트 경로(예: /Volumes/Backup)에 폴더를 만들어 시스템 디스크를 채우지도 않는다.
- 파일마다 임시 이름으로 복사한 뒤 바꿔 달아, 중간에 끊겨도 반쪽 파일이 남지 않는다.
"""
from __future__ import annotations

import fnmatch
import logging
import os
import shutil
import uuid

log = logging.getLogger(__name__)
MARKER = ".kidsnote-backup-target"
SKIP = ("*.part", "*.dl", "*.tmp", "*.bkp-tmp", MARKER)
MTIME_SLACK = 2.0  # FAT/exFAT 시각 해상도(2초)


def read_marker(dest: str) -> str | None:
    try:
        with open(os.path.join(dest, MARKER), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def mark_target(dest: str) -> str:
    """백업 위치로 지정: 폴더를 만들고 표식 파일을 둔다. 이미 표식이 있으면 그 ID를 쓴다."""
    os.makedirs(dest, exist_ok=True)
    tid = read_marker(dest)
    if not tid:
        tid = uuid.uuid4().hex
        with open(os.path.join(dest, MARKER), "w", encoding="utf-8") as f:
            f.write(tid + "\n")
    return tid


def _needs_copy(src: os.stat_result, dst_path: str) -> bool:
    try:
        d = os.stat(dst_path)
    except FileNotFoundError:
        return True
    return d.st_size != src.st_size or src.st_mtime > d.st_mtime + MTIME_SLACK


def run_backup(source: str, dest: str, target_id: str | None) -> bool:
    """성공하면 True. 백업 디스크가 없거나 표식이 다르면 경고만 남기고 False."""
    source, dest = os.path.abspath(source), os.path.abspath(dest)
    if not os.path.isdir(source):
        log.warning("백업 건너뜀: 원본 폴더가 없습니다 (%s)", source)
        return False
    if not os.path.isdir(dest):
        log.warning("백업 건너뜀: 백업 위치가 없습니다. 디스크가 연결되어 있나요? (%s)", dest)
        return False
    found = read_marker(dest)
    if not target_id or found != target_id:
        log.warning("백업 건너뜀: %s 는 지정한 백업 위치가 아닙니다(표식이 다르거나 없음). "
                    "다른 디스크일 수 있어요. 맞다면 --backup-to 로 다시 지정하세요.", dest)
        return False
    try:
        inside = os.path.commonpath([source, dest]) == source
    except ValueError:  # 서로 다른 드라이브
        inside = False
    if inside:
        log.error("백업 건너뜀: 백업 위치가 원본 폴더 안에 있습니다 (%s)", dest)
        return False

    log.info("백업 중: %s → %s", source, dest)
    copied = skipped = failed = 0
    for root, dirs, files in os.walk(source):
        dirs.sort()
        rel = os.path.relpath(root, source)
        out_dir = dest if rel == "." else os.path.join(dest, rel)
        for name in sorted(files):
            if any(fnmatch.fnmatch(name, p) for p in SKIP):
                continue
            src_path, dst_path = os.path.join(root, name), os.path.join(out_dir, name)
            try:
                st = os.stat(src_path)
                if not _needs_copy(st, dst_path):
                    skipped += 1
                    continue
                os.makedirs(out_dir, exist_ok=True)
                tmp = dst_path + ".bkp-tmp"
                shutil.copy2(src_path, tmp)
                os.replace(tmp, dst_path)
                copied += 1
            except OSError as e:
                failed += 1
                log.error("  백업 실패: %s (%s)", src_path, e)
    log.info("백업 %s: 복사 %d개, 그대로 %d개, 실패 %d개",
             "완료" if not failed else "일부 실패", copied, skipped, failed)
    return failed == 0


def legacy_volume_label(path: str) -> str | None:
    """예전 설정(볼륨 레이블 확인)을 옮길 때만 쓴다. Windows에서만 값이 있다."""
    if os.name != "nt":
        return None
    import ctypes
    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    buf = ctypes.create_unicode_buffer(261)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(root), buf, 261, None, None, None, None, 0)
    return buf.value if ok else None
