"""키즈노트 비공식 웹 API 클라이언트.

키즈노트 웹(www.kidsnote.com)이 쓰는 내부 JSON API를 호출한다. 공식 문서가 없어
키즈노트가 바꾸면 동작이 멈출 수 있다. 엔드포인트 정보는 byunmaster/kidsnote-downloader
(MIT)를 참고했다. 접속하는 곳은 kidsnote.com 과 그 사진 서버(kakaocdn.net)뿐이다.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://www.kidsnote.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
# 콘텐츠 종류별 목록 주소. 앞의 것이 실패하면 다음 것을 시도한다.
ENDPOINTS = {
    "report": ["/api/v1_2/children/{id}/reports/"],
    "album": ["/api/v1_3/children/{id}/albums/", "/api/v1_2/children/{id}/albums/"],
}


class KidsnoteError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 오류."""


@dataclass
class Child:
    id: int
    name: str


class KidsnoteClient:
    def __init__(self, delay: float = 0.3, timeout: float = 30.0) -> None:
        self.delay = delay
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Referer": BASE_URL + "/",
            "Origin": BASE_URL,
        })
        retry = Retry(total=4, backoff_factor=1.5,
                      status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=("GET",), respect_retry_after_header=True)
        self.s.mount("https://", HTTPAdapter(max_retries=retry))

    # ---- 인증 -----------------------------------------------------------
    def login(self, username: str, password: str) -> None:
        try:
            r = self.s.post(BASE_URL + "/api/web/login", timeout=self.timeout,
                            json={"username": username, "password": password,
                                  "remember_me": True})
        except requests.RequestException as e:
            raise KidsnoteError(f"키즈노트에 접속하지 못했습니다: {_clean(str(e))}") from e
        if r.status_code in (409, 429):
            raise KidsnoteError("로그인 시도가 많아 잠시 막혔습니다. 몇 분 뒤 다시 해 주세요.")
        if r.status_code >= 400:
            raise KidsnoteError("로그인 실패: 아이디나 비밀번호를 확인해 주세요. "
                                f"(HTTP {r.status_code})")
        try:
            sid = r.json().get("session_id")
        except ValueError:
            sid = None
        if sid and "session_id" not in self.s.cookies:
            self.s.cookies.set("session_id", sid, domain=".kidsnote.com")
        if "session_id" not in self.s.cookies:
            raise KidsnoteError("로그인 응답에 세션 정보가 없습니다. 키즈노트가 바뀌었을 수 있어요.")

    # ---- 조회 -----------------------------------------------------------
    def children(self) -> list[Child]:
        data = self._get(BASE_URL + "/api/v1/me/info")
        kids = [Child(int(c["id"]), str(c.get("name") or c["id"]))
                for c in data.get("children", []) if c.get("id")]
        if not kids:
            raise KidsnoteError("이 계정에 연결된 아이가 없습니다.")
        return kids

    def items(self, kind: str, child: Child) -> Iterator[dict]:
        """알림장(report) 또는 앨범(album) 항목을 최신순으로 모두 내보낸다."""
        last_error = None
        for tpl in ENDPOINTS[kind]:
            url = BASE_URL + tpl.format(id=child.id)
            try:
                yield from self._paginate(url)
                return
            except KidsnoteError as e:  # 다음 후보 주소로
                last_error = e
        raise last_error  # type: ignore[misc]

    def _paginate(self, url: str) -> Iterator[dict]:
        base = {"page_size": 60, "tz": "Asia/Seoul"}
        params: dict | None = dict(base)
        seen_ids: set = set()
        seen_pages: set = set()
        next_url: str | None = url
        while next_url:
            data = self._get(next_url, params)
            new = 0
            for it in data.get("results") or []:
                if it.get("id") in seen_ids:
                    continue
                seen_ids.add(it.get("id"))
                new += 1
                yield it
            nxt = data.get("next")
            if not nxt or new == 0 or str(nxt) in seen_pages:
                return
            seen_pages.add(str(nxt))
            if str(nxt).startswith("http"):
                # 다음 페이지 주소는 같은 키즈노트 서버(https)일 때만 따라간다
                if urlparse(str(nxt)).scheme != "https" or urlparse(str(nxt)).netloc != urlparse(url).netloc:
                    raise KidsnoteError(f"예상하지 못한 다음 페이지 주소: {_clean(str(nxt))}")
                next_url, params = str(nxt), None
            else:
                next_url, params = url, {**base, "page": nxt}

    # ---- 다운로드 ---------------------------------------------------------
    def download(self, url: str, dest: str) -> None:
        """임시 파일로 받은 뒤 완료되면 이름을 바꾼다(중간에 끊겨도 깨진 파일이 남지 않음)."""
        tmp = dest + ".part"
        if urlparse(url).scheme != "https":
            raise KidsnoteError(f"https 가 아닌 파일 주소라 받지 않음: {_clean(url)}")
        try:
            with self.s.get(url, stream=True, timeout=self.timeout) as r:
                if r.status_code != 200:
                    raise KidsnoteError(f"파일 다운로드 실패 (HTTP {r.status_code})")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            os.replace(tmp, dest)
        except requests.RequestException as e:
            raise KidsnoteError(f"파일 다운로드 실패: {_clean(str(e))}") from e
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # ---- 내부 -----------------------------------------------------------
    def _get(self, url: str, params: dict | None = None) -> dict:
        time.sleep(self.delay)  # 서버에 부담을 주지 않도록 천천히
        try:
            r = self.s.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as e:
            raise KidsnoteError(f"키즈노트에 접속하지 못했습니다: {_clean(str(e))}") from e
        if r.status_code in (401, 403):
            raise KidsnoteError("키즈노트 로그인이 만료되었습니다.")
        if r.status_code != 200:
            raise KidsnoteError(f"키즈노트 요청 실패 (HTTP {r.status_code}): {_clean(url)}")
        try:
            return r.json()
        except ValueError as e:
            raise KidsnoteError("키즈노트 응답을 읽지 못했습니다.") from e


def _clean(text: str) -> str:
    """로그에 남기기 전에 주소의 ?뒤(서명·토큰이 들어갈 수 있음)를 지운다."""
    return re.sub(r"\?[^\s'\"]*", "?…", text)
