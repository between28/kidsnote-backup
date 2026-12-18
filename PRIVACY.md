# Privacy Policy / 개인정보처리방침

**kidsnote-backup** is an open-source program that each user runs on their own computer.

- The authors operate **no server** and receive **no data** from users. There is no analytics or telemetry.
- The program connects only to Kidsnote (to download the user's own records) and, if the user enables it,
  to the Google Photos Library API using the **upload-only scope** (`photoslibrary.appendonly`) to add the
  user's own files to an album the program created in the user's own Google account.
- Google credentials (OAuth tokens) and Kidsnote credentials stay on the user's computer
  (the operating system's password store and `~/.kidsnote-backup/`). They are never sent anywhere else.
- Users can revoke Google access at any time at https://myaccount.google.com/permissions .

---

**kidsnote-backup**은 사용자가 자기 컴퓨터에서 직접 실행하는 오픈소스 프로그램이에요.

- 만든 사람은 서버를 운영하지 않고, 사용자의 데이터를 받지 않아요. 사용 통계도 수집하지 않아요.
- 프로그램은 키즈노트(본인 기록 받기)에 접속해요. 사용자가 켠 경우에만 구글 포토에도 접속하는데, **업로드 전용 권한**으로 본인 계정에 프로그램이 만든 앨범에 사진을 올리기만 해요.
- 구글 로그인 정보와 키즈노트 로그인 정보는 사용자 컴퓨터(운영체제 비밀번호 저장소와 `~/.kidsnote-backup/`)에만 있어요. 다른 곳으로 보내지 않아요.
- 구글 권한은 https://myaccount.google.com/permissions 에서 언제든 끊을 수 있어요.
