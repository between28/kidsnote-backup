"""정해진 시각에 'all --auto'를 자동 실행하도록 운영체제에 등록한다.

- Windows: 작업 스케줄러(놓친 실행은 PC를 켜면 바로 실행)
- macOS:   launchd 사용자 에이전트(잠자기 중 놓친 실행은 깨어나면 실행)
- Linux:   사용자 crontab
"""
from __future__ import annotations

import os
import plistlib
import shlex
import subprocess
import sys

NAME = "KidsnoteBackup"
LABEL = "io.github.kidsnote-backup"
CRON_TAG = "# kidsnote-backup"
DAYS = {"weekdays": [1, 2, 3, 4, 5], "daily": [0, 1, 2, 3, 4, 5, 6]}  # 0=일요일
WIN_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def parse_time(s: str) -> tuple[int, int]:
    h, _, m = s.partition(":")
    hh, mm = int(h), int(m or 0)
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError(s)
    return hh, mm


def command(python: str | None = None) -> list[str]:
    py = python or sys.executable
    if os.name == "nt":  # 창 없이 실행(기록은 kidsnote.log 에 남는다)
        w = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = w if os.path.exists(w) else py
    return [py, "-m", "kidsnote_backup", "all", "--auto"]


def cron_line(hh: int, mm: int, days: str, cmd: list[str]) -> str:
    dow = "*" if days == "daily" else ",".join(map(str, DAYS[days]))
    # cron 에는 로그인 세션 정보가 없어 비밀번호 저장소(Secret Service)에 닿도록 버스 주소를 넘긴다.
    env = f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{os.getuid()}/bus " if hasattr(os, "getuid") else ""
    return f"{mm} {hh} * * {dow} {env}{shlex.join(cmd)} {CRON_TAG}"


def launchd_plist(hh: int, mm: int, days: str, cmd: list[str], log_dir: str) -> bytes:
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": cmd,
        "StartCalendarInterval": [{"Weekday": d, "Hour": hh, "Minute": mm} for d in DAYS[days]],
        "StandardOutPath": os.path.join(log_dir, "schedule.out.log"),
        "StandardErrorPath": os.path.join(log_dir, "schedule.err.log"),
    })


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def windows_script(hh: int, mm: int, days: str, cmd: list[str]) -> str:
    args = subprocess.list2cmdline(cmd[1:])
    trig = ("New-ScheduledTaskTrigger -Daily" if days == "daily" else
            "New-ScheduledTaskTrigger -Weekly -DaysOfWeek " + ",".join(WIN_DAYS[d] for d in DAYS[days]))
    return (
        f"$a = New-ScheduledTaskAction -Execute {_ps_quote(cmd[0])} -Argument {_ps_quote(args)} "
        f"-WorkingDirectory {_ps_quote(os.path.expanduser('~'))}; "
        f"$t = {trig} -At '{hh:02d}:{mm:02d}'; "
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 3); "
        f"Register-ScheduledTask -TaskName {_ps_quote(NAME)} -Action $a -Trigger $t -Settings $s "
        "-Description 'kidsnote-backup: sync, backup, share' -Force | Out-Null"
    )


def _run(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, **kw)


def install(time: str = "21:00", days: str = "weekdays", log_dir: str | None = None) -> str:
    hh, mm = parse_time(time)
    cmd = command()
    when = f"{'평일' if days == 'weekdays' else '매일'} {hh:02d}:{mm:02d}"
    if sys.platform == "win32":
        r = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                  windows_script(hh, mm, days, cmd)])
        if r.returncode:
            raise SystemExit(f"작업 스케줄러 등록 실패: {r.stderr.strip()[:400]}")
        return f"작업 스케줄러에 '{NAME}' 등록: {when}"
    if sys.platform == "darwin":
        path = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        log_dir = log_dir or os.path.expanduser("~/Library/Logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(path, "wb") as f:
            f.write(launchd_plist(hh, mm, days, cmd, log_dir))
        domain = f"gui/{os.getuid()}"
        _run(["launchctl", "bootout", domain, path])
        r = _run(["launchctl", "bootstrap", domain, path])
        if r.returncode:
            raise SystemExit(f"launchd 등록 실패: {r.stderr.strip()[:400]}")
        return f"launchd 에 '{LABEL}' 등록: {when} ({path})"
    lines = [l for l in _crontab() if CRON_TAG not in l]
    lines.append(cron_line(hh, mm, days, cmd))
    _write_crontab(lines)
    return f"crontab 에 등록: {when}"


def remove() -> str:
    if sys.platform == "win32":
        r = _run(["schtasks", "/Delete", "/TN", NAME, "/F"])
        return "작업 스케줄러에서 지웠습니다." if r.returncode == 0 else "등록된 작업이 없습니다."
    if sys.platform == "darwin":
        path = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
        _run(["launchctl", "bootout", f"gui/{os.getuid()}", path])
        if os.path.exists(path):
            os.remove(path)
            return "launchd 에서 지웠습니다."
        return "등록된 작업이 없습니다."
    lines = _crontab()
    kept = [l for l in lines if CRON_TAG not in l]
    if len(kept) == len(lines):
        return "등록된 작업이 없습니다."
    _write_crontab(kept)
    return "crontab 에서 지웠습니다."


def _crontab() -> list[str]:
    r = _run(["crontab", "-l"])
    if r.returncode == 0:
        return r.stdout.splitlines()
    if "no crontab" in (r.stderr or "").lower():
        return []
    # 읽지 못했는데 빈 것으로 치고 쓰면 사용자의 다른 cron 작업이 지워진다
    raise SystemExit(f"crontab 을 읽지 못했습니다: {(r.stderr or '').strip()[:400]}")


def _write_crontab(lines: list[str]) -> None:
    r = _run(["crontab", "-"], input="\n".join(lines) + "\n")
    if r.returncode:
        raise SystemExit(f"crontab 등록 실패: {r.stderr.strip()[:400]}")
