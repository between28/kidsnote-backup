# kidsnote-backup

키즈노트 **알림장과 앨범**의 사진, 동영상, 선생님 글을 내 컴퓨터에 모아 두는 **비공식** 개인 백업 도구예요.

- 날짜, 글, 사진을 함께 보는 **타임라인 화면**(`index.html`)을 만들어요. 인터넷 없이도 열려요.
- 사진 파일은 **이름순이 곧 시간순**이에요. 사진에 촬영일이 없으면 그날 날짜를 넣어서, 어떤 사진 앱에서든 날짜순으로 정렬돼요.
- 외장 디스크 **백업**과, 가족이 핸드폰으로 보는 **구글 포토 앨범 올리기**(선택 기능)도 할 수 있어요.
- Windows, macOS, Linux에서 돌아가요. 실제 사용은 Windows에서 확인했고, macOS와 Linux는 자동 테스트만 거쳤어요.

> **비공식 도구예요.** 키즈노트나 카카오와 관계없어요. 키즈노트 웹사이트가 내부적으로 쓰는 통로(비공식 API)를 그대로 써서, 사람이 웹에서 보는 것과 같은 자료를 받아요. 키즈노트가 바뀌면 멈출 수 있어요.
> **본인 계정으로, 본인 자녀의 기록을, 개인적으로 보관할 때만** 쓰세요. 사진에는 다른 아이들도 찍혀 있으니 공개된 곳에 올리지 마세요. 자세한 내용은 [NOTICE](NOTICE)와 [SECURITY.md](SECURITY.md)를 보세요.

## 무엇을 어디에 접속하나요
- `www.kidsnote.com`: 로그인하고 글 목록을 받아요.
- 키즈노트 사진 서버(카카오 CDN): 사진과 동영상을 받아요.
- `photoslibrary.googleapis.com`, `oauth2.googleapis.com`: 구글 포토를 연결한 경우에만 접속해요.

이 밖의 곳으로는 아무것도 보내지 않아요. 사용 통계도 수집하지 않아요.

## 결과물

```
<저장 위치>\                       기본: 내 사진 폴더\Kidsnote
├─ kidsnote.log                    실행 기록
└─ <아이 폴더>\
   ├─ index.html                   더블클릭해서 열기: 타임라인 / 사진만 보기 / 검색 / 크게 보기
   ├─ photos\                      사진과 동영상이 모두 한 폴더에 있어요. 이름순이 곧 시간순이에요
   │   2026-12-17_report-812345_01.jpg   (앨범 사진은 _album-)
   ├─ thumbs\                      화면에 쓰는 작은 사진이에요. 지워도 다시 만들어져요
   └─ data\items\                  키즈노트 원본 데이터(JSON)예요. 선생님 글이 여기 영구 보관돼요
```

폴더와 파일 이름은 영문이라 macOS와 백업 도구에서도 안전해요. 글과 "알림장/앨범" 표시는 화면에 한글로 나와요.

## 설치

[Python 3.10 이상](https://www.python.org/downloads/)과 [pipx](https://pipx.pypa.io/stable/installation/)가 필요해요.

```
pipx install git+https://github.com/between28/kidsnote-backup
```

설치하면 어디서든 `kidsnote-backup` 명령을 쓸 수 있어요. 업데이트는 `pipx upgrade kidsnote-backup`으로 해요.

## 처음 한 번: 받기

```
kidsnote-backup sync --out "D:\Photos\Kidsnote" --child-folder 홍길동=Gildong
```

- 키즈노트 아이디와 비밀번호를 물어요. 이때 비밀번호는 저장하지 않아요.
- 처음에는 과거 자료를 전부 받아요. 다음부터는 새로 올라온 것만 받아요. 중간에 끊겨도 다시 실행하면 이어서 받아요.
- `--out`(저장 위치)과 `--child-folder`(아이 이름을 영문 폴더 이름으로 바꾸기)는 한 번 지정하면 기억해요. 지정하지 않으면 내 사진 폴더 아래 `Kidsnote`에 아이 이름 그대로 폴더를 만들어요.
- 자녀가 여럿이면 `--child-folder`를 여러 번 쓰면 돼요.

### 다른 계정에 있는 과거 기록 받기 (한 번만)
예를 들어 예전 기록이 배우자 계정에만 있을 때 써요.

```
kidsnote-backup sync --account 배우자아이디
```

- 비밀번호는 실행할 때 한 번만 묻고, 어디에도 저장하지 않아요.
- 같은 아이 폴더에 같은 구조로 합쳐져요. 두 계정에 겹치는 글은 한 번만 받아요.
- 그 계정에서 아이 이름이 다르게 등록되어 있으면 건너뛰어요. 그때는 `--child-folder 그이름=Gildong`을 붙여 다시 실행해요.

## 백업 디스크로 복사 (권장)

```
kidsnote-backup backup --backup-to "E:\Photos" --backup-from "D:\Photos"
```

- `--backup-from` 폴더 전체를 `--backup-to`로 복사해요. 원본은 기본적으로 저장 위치이고, 사진 전체 폴더처럼 더 넓게 정할 수도 있어요.
- **새 파일과 바뀐 파일만 복사하고, 백업 쪽 파일은 절대 지우지 않아요.** 원본에서 실수로 지워도 백업에는 남아요.
- 처음 지정할 때 백업 위치에 표식 파일(`.kidsnote-backup-target`)을 만들어요. 그 뒤로는 표식이 맞을 때만 복사해요. 디스크를 빼 두었거나 다른 디스크가 같은 드라이브 문자를 받으면, 쓰지 않고 경고만 남겨요.
- macOS 예: `--backup-to /Volumes/Backup/Photos`. 외장 디스크를 Windows와 macOS에서 같이 쓰려면 exFAT으로 포맷하세요.

## 구글 포토로 가족과 공유 (선택)

가족이 핸드폰으로 보게 하려면, **각자 본인 구글 계정에 본인 앱을 만들어** 연결해요. 처음 한 번, 15~20분 정도 걸려요. 순서는 [docs/google-photos-setup.md](docs/google-photos-setup.md)에 화면 메뉴 이름 그대로 적어 두었어요. AI 에이전트에게 이 문서를 주고 함께 진행해도 돼요.

```
kidsnote-backup share
```

- `<아이 이름> 어린이집` 앨범이 생기고, 사진마다 설명란에 `2026.12.17 (목) 알림장`과 선생님 글이 들어가요.
- 구글 정책상 프로그램은 앨범을 공유할 수 없어요. **구글 포토 앱에서 한 번만 직접 공유**하세요. 공동작업은 끄고, 링크 공유 대신 가족 계정을 초대하세요.
- 올린 기록이 남아 같은 사진을 두 번 올리지 않아요. 일부 기간만 올리려면 `share --since 2026-01-01`을 써요.

## 자동 실행

```
kidsnote-backup save-login
kidsnote-backup schedule --time 21:00 --days weekdays
```

- `save-login`은 비밀번호를 **운영체제의 비밀번호 저장소**에 넣어요. Windows는 자격 증명 관리자, macOS는 키체인, Linux는 Secret Service예요.
- `schedule`은 정한 시각에 `all`(받기 → 백업 → 구글 포토)을 실행하도록 등록해요. Windows는 작업 스케줄러, macOS는 launchd, Linux는 crontab에 등록돼요. 설정하지 않은 단계는 건너뛰어요.
- 놓친 실행은 컴퓨터를 켜거나 깨우면 바로 실행돼요(Windows, macOS). 해제하려면 `schedule --remove`를 써요.
- 기록은 `<저장 위치>/kidsnote.log`에 남아요.
- Linux에서는 로그인해 있어야 cron이 비밀번호 저장소를 열 수 있어요. 서버처럼 화면 없이 쓰는 환경은 지원하지 않아요.

## 명령 요약

| 명령 | 하는 일 |
|---|---|
| `sync` | 새 글과 사진을 받고 `index.html`을 다시 만들어요 |
| `backup` | 백업 디스크로 복사해요(추가만, 지우지 않아요) |
| `share` | 구글 포토 앨범에 올려요(선택) |
| `all` | sync → backup → share (자동 실행용) |
| `render` | 다운로드 없이 화면만 다시 만들어요 |
| `save-login` | 자동 실행용으로 로그인 정보를 저장해요 |
| `schedule` | 자동 실행을 등록하거나 해제해요 |

설정은 `~/.kidsnote-backup/config.json`에 있어요(Windows는 `%USERPROFILE%\.kidsnote-backup`).

## 개발

```
git clone https://github.com/between28/kidsnote-backup && cd kidsnote-backup
python -m venv .venv && .venv/bin/pip install -e ".[test]"     # Windows: .venv\Scripts\pip
python -m pytest
```

- 구조: `client.py`(키즈노트 접속) → `sync.py`(다운로드, 파일 이름, 촬영일, 썸네일) → `render.py`와 `viewer.html`(화면) / `backup.py`(백업 디스크) / `gphotos.py`(구글 포토) / `schedule.py`(자동 실행)
- 파일 이름 규칙은 `sync.media_of()` 한 곳에서만 정해요.
- 테스트는 인터넷 없이 가짜 데이터로 돌아요. GitHub Actions에서 Windows, macOS, Linux 모두 자동으로 실행돼요.

라이선스: [MIT](LICENSE)
