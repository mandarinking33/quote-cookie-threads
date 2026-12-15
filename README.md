# 명언 쿠키 → Threads 자동 게시

매일 **아침 7시, 밤 9시(한국 시간)**에 명언 쿠키 카드 1장을 페이지 모습 그대로 이미지로 만들어 Threads에 올립니다.
이미 올린 카드는 `posted.json`에 명언 내용 기준으로 기록돼 다시 나가지 않습니다. 빼고 싶은 카드는 `exclude.json`에 카드 번호(예: `"q:20"`)를 넣으세요.

## 처음 한 번 준비 (약 20분)

### 1. Meta 앱 만들기
1. https://developers.facebook.com 에 Facebook 계정으로 로그인해 개발자로 등록합니다.
2. **내 앱 → 앱 만들기**를 누르고, 사용 사례에서 **Threads API 액세스(Access the Threads API)**를 고릅니다. 앱 이름은 아무거나(예: 명언쿠키) 괜찮습니다.
3. 왼쪽 **사용 사례(Use cases)** → Threads 사용 사례를 열고 `threads_content_publish` 옆 **추가(Add)**를 누릅니다. `threads_basic`은 기본으로 들어 있습니다.
4. 같은 화면의 **설정(Settings)**에서 **Threads 테스트 사용자 추가 또는 삭제**를 누르고 **사람 추가 → Threads Testers**로 본인 Threads 아이디를 넣습니다.
5. 웹 브라우저에서 https://www.threads.com/settings/website_permissions 를 열고 **초대(Invites)** 탭에서 초대를 수락합니다.
6. 앱 설정의 **기본 설정**에서 **Threads 앱 시크릿 코드**를 복사해 둡니다(아래 3단계에서 씀).

### 2. 토큰 받기
- 사용 사례 설정 화면 아래쪽 **사용자 토큰 생성기(User Token Generator)**가 보이면 본인 계정 옆 **액세스 토큰 생성**을 누릅니다.
- 없으면 **도구 → Graph API 탐색기**에서 위쪽 API를 **threads.net**으로 바꾸고 **Generate Threads Access Token**을 누릅니다.
- 나온 긴 문자열이 토큰입니다. **채팅이나 다른 곳에 붙여 넣지 마세요.** 바로 아래 3단계로 넣습니다.

### 3. 이 저장소에 비밀값 넣기
저장소 **Settings → Secrets and variables → Actions → New repository secret**에서 아래 세 개를 만듭니다.

| 이름 | 값 |
|---|---|
| `THREADS_TOKEN` | 2단계에서 받은 토큰 |
| `THREADS_APP_SECRET` | 1-6에서 복사한 앱 시크릿 코드 |
| `GH_PAT` | GitHub 토큰(아래) |

`GH_PAT` 만드는 법: GitHub **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**. 저장소는 이 저장소 하나만 고르고, 권한은 **Secrets: Read and write**만 줍니다. 만료일은 1년으로 해 두세요. 토큰을 60일마다 자동 연장해 저장하는 데 씁니다.

### 4. 저장소를 공개로 바꾸기
Threads는 공개 주소의 이미지만 가져갈 수 있어서 저장소가 공개여야 합니다. **Settings → General → 맨 아래 Danger Zone → Change visibility → Public**.

### 5. 시험해 보기
1. **Actions → Threads 토큰 연장 → Run workflow**: 토큰이 60일짜리로 바뀌어 저장됩니다.
2. **Actions → Threads 명언 카드 게시 → Run workflow**에서 `게시하지 않고 이미지만 만들어 보기`를 켜고 실행하면 실행 결과 아래 `card`에서 이미지를 받아 볼 수 있습니다.
3. 괜찮으면 체크를 끄고 한 번 더 실행해 실제로 1장 올려 봅니다. 그 뒤로는 매일 자동입니다.

## 책을 추가했을 때
`./sync-from-project.sh`로 페이지 파일(index.html, data.js, curated.js, eclipse.js)을 `site/`에 복사하고 커밋·푸시하면 새 카드가 후보에 들어갑니다.

## 참고
- GitHub 예약 실행은 몇 분에서 20분쯤 늦게 시작될 수 있어 5분 일찍 잡아 두었습니다.
- 실행이 실패하면 GitHub이 메일로 알려 줍니다.
