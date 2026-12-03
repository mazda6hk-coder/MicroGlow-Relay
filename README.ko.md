# MicroGlow Relay

**서드파티 모델을 Codex와 Claude Code에서 사용하기.**

Windows용 로컬 AI 모델 게이트웨이입니다. Relay는 `127.0.0.1:4141`에서 대기하며,
Codex(OpenAI Responses)와 Claude Code(Anthropic Messages)가 하나의 로컬 엔드포인트를
통해 서드파티 모델을 사용하게 합니다. 프로토콜은 충실하게 처리하고, 재시도와 채널
전환은 뒤에서 조용히 처리합니다.

[![플랫폼](https://img.shields.io/badge/platform-Windows%20x64-4a5a68?style=flat-square)](#플랫폼과-요구-사항)
[![라이선스](https://img.shields.io/badge/license-Apache--2.0-4a5a68?style=flat-square)](LICENSE)
[![언어](https://img.shields.io/badge/interface-8%20languages-4a5a68?style=flat-square)](#인터페이스)
[![버전](https://img.shields.io/badge/version-1.5-4a5a68?style=flat-square)](CHANGELOG.md)

[![Stars](https://img.shields.io/github/stars/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/stargazers)
[![다운로드](https://img.shields.io/github/downloads/mazda6hk-coder/MicroGlow-Relay/total?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases)
[![최신 릴리스](https://img.shields.io/github/v/release/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · **한국어**

<img src="docs/images/social-preview-1280x640.png" alt="MicroGlow Relay — 서드파티 모델을 Codex와 Claude Code에서 사용하기" width="100%">

## Relay를 쓰는 이유

**설정을 신경 쓰지 않아도 되는 연결.** 스위치 하나로 Codex와 Claude Code 설정을 대신
작성하고, 쓰기 전에 백업을 남기며, 외부에서 바뀐 부분을 감지하고, 종료할 때 클라이언트를
복원합니다. `~/.codex/config.toml`이나 `~/.claude/settings.json`을 직접 편집할 필요가
없습니다.

**흔들림 흡수.** 응답이 시작되기 전에 각 채널을 재시도합니다(최대 2회, HTTP 500은 최대
3회). 실패한 채널은 60초 동안 식히고, 클라이언트에 아무것도 보내지 않은 상태라면 남은
채널에서 가중치로 다시 고릅니다. 이미 시작된 스트림은 절대 다시 재생하지 않습니다.

**Trip Token.** 자동차의 트립 미터처럼 독립된 두 개의 소계. 각각 범위(전체 / Codex /
Claude)를 가지며 이름을 붙일 수 있고, 초기화는 10초 동안 되돌릴 수 있으며, 초기화 시
주행 기록에 자동으로 남습니다. 총 주행거리는 절대 초기화되지 않습니다.

## 3단계 시작

1. **Relay 설치와 실행.** Windows 설치 파일은 `C:\Program Files\MicroGlow Relay`에
   설치되며 관리자 권한이 필요합니다. 포터블 버전은 아무 폴더에서나 실행할 수 있습니다.
2. **공급자와 모델 추가.** 「모델」 페이지에서 베이스 URL과 API 키를 입력하고 모델 이름을
   추가합니다. 사전 설정된 모델은 없습니다.
3. **클라이언트 연결 켜기.** 「클라이언트 / 설정」에서 Codex 또는 Claude Code를 켜고
   클라이언트를 다시 시작합니다. 설정이 기록되고 클라이언트는
   `http://127.0.0.1:4141`을 바라봅니다.

종료할 때는 트레이 메뉴에서 Relay를 종료하세요(창을 닫는 것만으로는 종료되지 않습니다).
그래야 종료 시 클라이언트 설정이 복원됩니다.

## 동작 방식

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img alt="Codex와 Claude Code가 로컬 Relay 게이트웨이에 연결되어 프로토콜을 변환하고 클라우드 공급자, 공식 API, 로컬 모델로 전달합니다" src="docs/images/how-it-works-light.png">
</picture>

**인바운드 프로토콜**

| 엔드포인트 | 용도 |
|---|---|
| `POST /v1/responses` | OpenAI Responses (Codex 사용) |
| `POST /v1/messages` | Anthropic Messages (Claude Code 사용) |
| `POST /v1/messages/count_tokens` | 로컬 추정, 업스트림 호출 없음 |
| `GET /v1/models` | 설정된 모델 |
| `GET /health` | 상태와 버전, 토큰 불필요 |

**업스트림 프로토콜:** OpenAI Chat Completions, OpenAI Responses, Anthropic Messages.
DeepSeek, Zhipu, Moonshot, SiliconFlow, Ollama, OpenAI, Anthropic, 사용자 지정 중계를
설정할 수 있습니다.

**중요한 부분은 충실하게:** 스트리밍, 도구 호출(병렬 포함), 사고/추론 블록, 이미지 입력,
프롬프트 캐시 필드를 업스트림 능력에 따라 그대로 전달하거나 변환합니다. `count_tokens`는
로컬 추정(JSON 문자 수 / 4)이며 공급자의 카운트가 아닙니다.

## Trip Token

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/trip-token-dark.png">
  <img alt="Trip Token A / B 소계, 전체·Codex·Claude 범위, 초기화되지 않는 총 주행거리" src="docs/images/trip-token-light.png">
</picture>

- **A와 B**는 독립된 두 소계입니다. 각자 범위(전체 / Codex / Claude)를 유지하며, 범위
  전환은 보기만 바꾸고 데이터는 바꾸지 않습니다.
- 계측은 초기화 후 첫 요청부터 시작됩니다. 초기화 버튼을 누른 순간이 아닙니다. 요청이
  없으면 "아직 시작하지 않음"으로 표시됩니다.
- **초기화**는 해당 소계만 지우며 10초 동안 되돌릴 수 있습니다. 이전 값이 0이 아니었다면
  이름, 범위, 시작/종료 시각, 토큰, 요청 수, 모델별 내역이 주행 기록에 남습니다.
- **총 주행거리는 초기화되지 않습니다.** 설치 이후의 누적치이며 A / B 초기화의 영향을
  받지 않습니다.

스크린샷의 숫자는 모두 데모 데이터입니다.

## 개인정보와 보안

- **계정이 필요 없습니다.** Relay는 로컬에서 실행되며 설정과 사용 데이터는 이 컴퓨터에
  남습니다.
- **자격 증명.** API 키와 로컬 액세스 토큰은 Relay 자체 설정 안에서 Windows DPAPI로
  암호화됩니다. Codex와 Claude Code가 연결하려면 로컬 토큰이 각 클라이언트의 설정 파일에
  평문으로 기록됩니다(해당 형식이 문자 그대로의 토큰을 요구하기 때문입니다).
- **요청과 응답 본문은 저장하지 않습니다.** 로컬 사용 로그에는 메타데이터만 기록합니다:
  시각, 공급자, 모델, 상태, 소요 시간, 입출력 및 캐시 토큰 수, 채널 번호, 그리고 마스킹
  처리되어 800자로 잘린 업스트림 오류 발췌입니다.
- **추론 텍스트는 짧게 캐시됩니다.** 최대 7일, 최대 2000건. 도구 호출의 멀티턴 이어가기를
  위해서입니다. 캐시되는 것은 추론 텍스트이며 대화의 나머지 부분은 아닙니다.
- **로컬 접근.** 게이트웨이는 `127.0.0.1`에만 바인딩하고, `/health`를 제외한 모든
  엔드포인트에서 `Authorization: Bearer <token>`을 요구하며, `Origin` 헤더가 있는 요청을
  거부합니다.
- **익명 통계는 선택이며 기본값은 꺼짐.** 동의하면 정상 종료 시 하루 한 번 집계 배치를
  업로드합니다. 포함되는 것은 공급자/모델별 횟수와 토큰 합계뿐이며, 프롬프트, 응답,
  엔드포인트 URL, 파일, 키는 포함되지 않습니다. 클라이언트는 IP 필드도 국가 코드도 보내지
  않습니다. 네트워크 연결은 수신 측에 출발지 주소를 필연적으로 노출합니다. 텔레메트리
  서버는 이를 국가 추정에 일시적으로만 사용하고 원본 IP를 통계 필드로 저장하지 않습니다.
- **업데이트 확인은 기본 켜짐.** 시작 직후 한 번, 이후 각 역일마다 최대 한 번, GitHub
  릴리스 API를 확인하고 실패하면 프로젝트 웹사이트로 대체합니다. 업데이트 요청에는 설치
  ID, 모델 구성, 자격 증명, 대화 내용, 사용 통계가 포함되지 않습니다. 새 버전은 자동으로
  내려받아 체크섬을 검증하지만 설치에는 항상 사용자의 조작이 필요합니다. 업데이트 확인은
  통계 동의와 별개입니다.
- **설치 파일은 코드 서명이 없습니다.** Windows가 SmartScreen 경고를 표시할 수 있습니다.
  릴리스에 첨부된 SHA-256을 확인하세요.

전문: [개인정보 처리방침](docs/PRIVACY-POLICY.md), [사용자 계약](docs/USER-AGREEMENT.md).

## 플랫폼과 요구 사항

- **Windows x64.** 설치 파일은 64비트이며 관리자 권한이 필요하고
  `C:\Program Files\MicroGlow Relay`에 설치됩니다. Qt 6.11을 사용하므로 Windows 10
  이상이 필요합니다.
- **8가지 UI 언어:** 简体中文, 繁體中文, English, Deutsch, 日本語, ไทย, Español, 한국어.
  설치 마법사 자체는 영어와 중국어 간체만 지원합니다.
- **8가지 스킨:** 봄, 여름, 가을, 겨울 × 낮/밤. 기본값은 봄·낮입니다.
- **Linux(미리보기).** 각 릴리스에 `.deb`와 독립 ELF 빌드를 함께 제공합니다. 미리보기
  빌드이며 Windows와 동일한 회귀 테스트를 마치지 않았고, API 키를 저장하려면 시스템
  키링(Secret Service) 잠금 해제가 필요합니다. 이 저장소의 소스는 Windows 앱이며,
  Linux 빌드는 아직 공개되지 않은 별도 트리에서 만들어집니다.

## 소스에서 빌드

요구 사항: Windows, Python 3.11 이상.

```powershell
python -m venv work\venv
work\venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt
work\venv\Scripts\python.exe runapp.py
```

스모크 테스트, 단위 테스트, 패키징:

```powershell
work\venv\Scripts\python.exe runapp.py --smoke-test --data-dir work\smoke-data
work\venv\Scripts\python.exe -m unittest discover -s tests -v
.\build-app.ps1
```

`build-app.ps1`은 PyInstaller onefile로 빌드하며 파일 이름은 `src/storage.py`의
`VERSION`(유일한 버전 소스)에서 가져옵니다. `build-installer.ps1`에는 Inno Setup 6이
필요합니다.

참고: `tests/test_ui3.py`에 오래된 단정이 있어 전체 빌드 파이프라인을 멈출 수 있습니다.
이는 알려진 문제이며 여러분의 변경과는 무관합니다.

## FAQ

**Relay가 모델이나 API 키를 제공하나요?**
아니요. 직접 가진 공급자 계정이나 로컬 모델을 사용합니다.

**계정이나 구독이 필요한가요?**
Relay 자체에는 계정이 없습니다. 설정한 엔드포인트에 연결할 뿐이며, 해당 서비스 사용은
각 서비스의 약관을 따릅니다.

**첫 실행에 모델이 없는 이유는?**
사전 설정이 없기 때문입니다. 「모델」 페이지에서 공급자와 모델을 하나 이상 추가하세요.

**요청이 실패하면 무엇을 확인하나요?**
베이스 URL, API 키, 잔액, 정확한 모델 이름입니다. Claude Code용 진입점은 베이스 URL에
`/v1`을 붙이지 않고 호스트 루트를 사용합니다.

**데이터는 어디에 있나요?**
설치 버전은 `%LOCALAPPDATA%\MicroGlow Relay\data`입니다. 소스 실행 시에는 프로젝트 안의
`data`를 사용하며 `--data-dir`로 바꿀 수 있습니다.

**Windows가 설치 파일에 경고를 띄우는 이유는?**
아직 코드 서명이 없기 때문입니다. 공개된 체크섬을 확인하세요.

**Linux를 지원하나요?**
각 릴리스에 미리보기 `.deb`와 ELF 빌드를 제공하지만 Windows와 같은 회귀 수준에 이르지
못했고 Secret Service 키링 잠금 해제가 필요합니다. 여기 공개된 것은 Windows 소스이며
Linux 소스 트리는 아직 이 저장소에 없습니다.

## 로드맵

모두 계획이며 아직 출시되지 않았습니다. 계획이 기능으로 오해되지 않도록 여기에 적습니다.

- 모델을 넘나드는 세션 이어가기.
- Linux 회귀 테스트와 Linux 소스 트리의 이 저장소 공개.
- 설치 파일 코드 서명.
- LGPL 패키징 방식 재검토(`THIRD_PARTY_NOTICES.md` 참고).

## 라이선스, 상표, 아트워크

- 소스 코드: **Apache License 2.0** — [LICENSE](LICENSE), [NOTICE](NOTICE).
- 사계절 일러스트, 스킨 아트워크, 아이콘, 홍보 이미지: **CC BY-NC-ND 4.0**, 코드와 별도
  라이선스 — [ARTWORK-LICENSE.md](ARTWORK-LICENSE.md).
- 이름과 로고는 라이선스 대상이 아닙니다 — [TRADEMARKS.md](TRADEMARKS.md).
- 서드파티 구성 요소: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

MicroGlow Relay는 독립 프로젝트이며 OpenAI, Anthropic과 제휴, 보증, 후원 관계가 없습니다.
"Codex"와 "Claude Code"는 클라이언트 호환성 설명에만 사용하며 공식 로고는 사용하지
않습니다.

## 연락처

- 지원: <support@microglow.com.cn>
- 개인정보: <privacy@microglow.com.cn>
- 보안: <security@microglow.com.cn> ([SECURITY.md](SECURITY.md) 참고)
- 웹사이트: <https://www.microglow.com.cn/relay>

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · **한국어**
