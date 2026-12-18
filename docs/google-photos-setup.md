# 구글 포토 연결하기 (선택, 처음 한 번)

가족이 핸드폰으로 사진을 보도록, 받은 사진을 **내 구글 포토 앨범**에 올리는 설정이에요.
**각자 본인 구글 계정에서 본인 앱을 만들어요.** 다른 사람의 연결 파일을 빌려 쓰지 마세요.
15~20분 정도 걸리고, 무료예요.

> AI 에이전트에게 맡길 때: 이 문서를 그대로 주고 단계별로 진행하게 하세요.
> 비밀번호 입력과 구글 로그인은 사용자가 직접 해야 해요.
> 연결 파일(`client_secret.json`)의 내용은 채팅에 붙여 넣지 말고 파일로만 다루세요.

구글 Cloud 콘솔의 메뉴 이름은 표시 언어에 따라 달라서 영어와 한국어를 함께 적었어요. 화면 구성은 바뀔 수 있어요.

## 1. 프로젝트 만들기
1. <https://console.cloud.google.com/>에 본인 구글 계정으로 들어가요.
2. 위쪽 프로젝트 선택 → **New project / 새 프로젝트**를 눌러요. 이름은 예를 들어 `kidsnote-backup`으로 하고 **Create / 만들기**를 눌러요.
3. 만든 프로젝트가 선택되어 있는지 확인해요.

## 2. Photos Library API 켜기
1. 검색창에 `Photos Library API`를 입력하거나 **APIs & Services → Library / API 및 서비스 → 라이브러리**로 가요.
2. **Photos Library API**를 열고 **Enable / 사용**을 눌러요.

## 3. 동의 화면 만들기 (Google Auth Platform)
1. 왼쪽 메뉴에서 **Google Auth Platform**(또는 **OAuth consent screen / OAuth 동의 화면**)으로 가서 **Get started / 시작하기**를 눌러요.
2. **App information**: 앱 이름(예: `키즈노트 백업`)을 넣고, 지원 이메일은 본인 이메일로 해요.
3. **Audience / 대상**: **External / 외부**를 골라요.
4. **Contact information**: 본인 이메일을 넣어요.
5. 정책에 동의하고 **Create / 만들기**를 눌러요.

## 4. 데스크톱 클라이언트 만들기
1. **Clients / 클라이언트 → Create client / 클라이언트 만들기**를 눌러요.
2. **Application type / 애플리케이션 유형**은 **Desktop app / 데스크톱 앱**으로 해요. 이름은 아무거나 괜찮아요.
3. 만든 뒤 **Download JSON / JSON 다운로드**를 눌러요.
4. 받은 파일 이름을 `client_secret.json`으로 바꿔 아래 위치에 둬요.
   - Windows: `%USERPROFILE%\.kidsnote-backup\client_secret.json`
   - macOS / Linux: `~/.kidsnote-backup/client_secret.json` (`chmod 600`을 권장해요)

## 5. 누가 쓸 수 있는지 정하기: 둘 중 하나

### 가. 테스트 상태 (가장 간단해요, 7일마다 다시 로그인)
1. **Audience / 대상 → Test users / 테스트 사용자 → Add users**를 눌러 **본인 구글 이메일**을 추가해요.
2. 테스트 상태에서는 구글 로그인이 **7일마다 만료**돼요. 만료되면 자동 실행에서 구글 포토 단계만 실패해요. 받기와 백업은 계속 돼요. 그때 `kidsnote-backup share`를 직접 한 번 실행해 로그인하면 이어서 올라가요.

### 나. 게시 (만료 없음)
1. 게시하려면 **Branding / 브랜딩**에 다음 두 가지가 필요해요.
   - **Application home page / 애플리케이션 홈페이지**: 누구나 볼 수 있는 주소예요. 예를 들어 이 프로젝트의 GitHub 저장소 주소를 써요.
   - **Application privacy policy link / 개인정보처리방침 링크**: 예를 들어 이 저장소의 [PRIVACY.md](../PRIVACY.md) 공개 주소를 써요.
   - 위 주소의 도메인을 **Authorised domains / 승인된 도메인**에 추가해요. 구글이 그 도메인을 받아 주지 않으면, 본인 GitHub Pages(`아이디.github.io`)에 두 페이지를 올리고 그 주소를 쓰세요.
2. **Audience / 대상 → Publish app / 앱 게시 → Confirm**을 눌러 상태를 **In production / 프로덕션**으로 바꿔요.
3. 구글 심사(verification)는 **받지 않아도 돼요.** 본인만 쓰는 앱이라, 로그인할 때 "확인되지 않은 앱" 경고만 한 번 나와요.

## 6. 연결하고 올리기
```
kidsnote-backup share
```
1. 브라우저가 열리면 **4번에서 앱을 만든 그 구글 계정**으로 로그인해요.
2. "Google hasn't verified this app / 확인되지 않은 앱" 경고가 나오면 **Advanced / 고급 → Go to (앱 이름) / (앱 이름)(으)로 이동**을 눌러요. 본인이 만든 앱이라 괜찮아요.
3. 권한은 **"사진 업로드"(appendonly)** 하나만 요청해요. 이 권한으로는 기존 사진을 읽거나 지울 수 없어요.
4. 터미널에 앨범을 만들었다는 메시지가 나오고 사진이 올라가요. 로그인 정보는 `~/.kidsnote-backup/gphotos_token.json`에 저장돼요. 이 파일은 남에게 주지 마세요.

## 7. 가족과 공유 (구글 포토 앱에서 한 번)
1. 구글 포토 앱 → **컬렉션 / 앨범 → `<아이 이름> 어린이집`**을 열어요.
2. **공유 → 가족 계정 초대**를 해요.
3. 앨범 옵션에서 **공동작업은 꺼요.** 그래야 가족이 사진을 추가하거나 지우지 못해요.
4. 다른 아이들도 찍혀 있으니 **링크 공유는 쓰지 말고** 초대한 사람만 보게 하세요.

이후 `all`이나 자동 실행 때마다 새 사진이 이 앨범에 자동으로 붙어요.

## 문제 해결
| 증상 | 해결 |
|---|---|
| `구글 연결 파일이 없습니다` | 4단계의 파일 이름과 위치를 확인해요 |
| `access_denied` 또는 "앱에 액세스할 수 없음" | 테스트 상태라면 5-가의 테스트 사용자에 그 이메일을 넣었는지 확인해요 |
| `구글 로그인이 만료되었습니다` | `kidsnote-backup share`를 직접 실행해 다시 로그인해요. 반복되면 5-나(게시)를 해요 |
| 중간에 연결이 끊김 | 자동으로 다시 시도해요. 그래도 실패한 파일은 다음 실행 때 다시 올려요 |
| 연결을 끊고 싶음 | <https://myaccount.google.com/permissions>에서 앱 권한을 지우고 `gphotos_token.json`을 삭제해요 |
