# QA-04: 새 브라우저 프로필에서 오프라인 작업 검증

컷 스튜디오 체크아웃을 열고 다음 한 줄을 실행합니다. 앱의 실제 사용 중인 프로세스, 기존 브라우저 프로필, 프로젝트 및 맥의 네트워크 설정은 건드리지 않습니다.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/check_offline_workflows.cjs
```

- 각 작업은 임시 데이터 폴더와 새 Chrome 프로필, 새 루프백 포트에서 실행합니다. 편집기 탭의 HTTP(S) 요청은 해당 로컬 앱의 정확한 오리진만 허용합니다. 같은 오리진의 Blob, 데이터 URL, 빈 페이지는 사용할 수 있습니다. 테스트 탭의 HTTP 캐시를 끄고 서비스 워커를 우회합니다. 정상 작업에서 차단 요청이 한 건이라도 발생하면 실패입니다.
- 별도 제어 프로필에서 예약된 `.invalid` 주소와 앱과 다른 루프백 포트로 이동을 시도합니다. 두 요청이 브라우저 요청 가로채기에 도달해 `ERR_BLOCKED_BY_CLIENT`로 취소된 것을 확인합니다. 이 검증용 요청은 정상 작업이나 결과에 섞이지 않습니다.
- 로그인하지 않고 키나 사용자 파일을 제공하지 않습니다. Python·Chrome·Node.js, FFmpeg 및 FFprobe(영상 출력의 H.264/AAC 지원), `puppeteer-core`가 이미 설치된 Mac이 필요합니다. 필요하면 `PYTHON`, `CHROME_PATH`, `FFMPEG`, `FFPROBE`, `CUT_STUDIO_PUPPETEER`로 도구 위치를 지정하세요. 프로젝트 패키지 보조 파일 확인은 현재 `PATH`의 Python과 기본 홈브루 FFmpeg를 사용합니다.

| 대표 프로젝트 | Mac 격리 실행 결과 (0.46.0, Chrome 159) |
|---|---|
| 영상 편집·음성·출력 | 합성 두 클립 가져오기, 자르기, 밝기 변경, 저장·재열기, 720p MP4. 디코딩한 60프레임의 색 전환과 421/733Hz 오디오 구간 일치. |
| 스틸·투명도·PSD | 실제 PNG 출력의 투명도 0과 128 일치. PSD의 별도 편집 가능 레이어에서 같은 알파와 위치 확인, 앱에서 레이어 가져오기 → 저장·재열기 → PNG 재출력으로 동일한 샘플 확인. PSD의 내장 미리보기는 RGB 합성본이므로 알파 확인에는 사용하지 않음. |
| 프로젝트 교환·재열기 | 원본 포함 ZIP을 두 번째 빈 작업 공간과 브라우저 프로필에 복원. 새 ID로 원본과 클립 참조 연결, 원본 파일 바이트 일치, 브라우저 재시작 없이 페이지 재열기 후 실제 영상·오디오 출력. |

이 결과는 **편집기 페이지 범위의 오프라인 작업**을 입증합니다. 앱 서버나 브라우저의 모든 하위 프로세스를 OS 수준에서 격리하는 방화벽 검증이 아니고, 다른 하드웨어의 무설치·무의존성 배포나 서드파티 Adobe 앱 연동도 테스트하지 않았습니다. 따라서 '의존성 없는 오프라인 신규 설치'까지 통과한 것으로 보지 않습니다.

기존 보충 범위: `CUT_STUDIO_QA_LOOPBACK_ONLY=1`로 `test_named_effect_presets_browser.cjs`(프리셋 파일과 동일한 출력) 및 `test_original_codec_matrix_browser.cjs`(ProRes·HEVC·MXF의 36프레임과 세 음성 신호)를 별도로 실행할 수 있습니다. 위 최신 3개 작업의 집계에는 포함하지 않았습니다.

## Finder launcher preflight

```sh
./컷\ 스튜디오\ 열기.command --check-dependencies
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin python3 -B -m unittest qa.test_launcher_preflight
```

The explicit read-only check uses the same executable search path as a fresh
launch. It reports Python 3.10+, FFmpeg, FFprobe, and mandatory MP4 components
(`libx264` and `aac`), then actually encodes a tiny MP4 into a memory pipe and
checks its stream types with local FFprobe. Optional install listings for HEVC
VideoToolbox, software HEVC, ProRes and PQ to SDR are not runtime certification.
A fresh server start checks tool availability and encoder listing before data
directory creation; a server already responding with this version is reused.
There is no browser/net/package-manager launch in diagnostic mode. The script
does not run the macOS Python installer stub. A missing local FFmpeg feature is
not silently downloaded or substituted; explicitly prepared tools are still
required. Diagnostic mode does not test browser render compatibility.

The negative tests substitute only temporary executables under a controlled
PATH/HOME: no tools, unlaunchable FFmpeg, absent H.264/AAC, and an encoder table
that advertises both but fails the actual encode. The positive test runs the
packaged Finder launcher under a fresh HOME with the Mac's preinstalled tools,
without an app data directory or editor server. This is not a USB/offline
dependency installer or proof on a machine with no software preinstalled.

### Separate test checkout without touching the normal session

```sh
./컷\ 스튜디오\ 열기.command --parallel-test 18768
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin python3 -B -m unittest qa.test_parallel_launcher qa.test_launcher_preflight
```

The explicit foreground test path refuses port 8768 and accepts only 1024–65535.
It tries an exclusive bind at the exact chosen `127.0.0.1` address; it never
looks up, sends a request to, kills, or reuses a conflicting listener. It ignores
an inherited ordinary data path and allocates a private empty scratch store
without demo seeding, discovery, migration, or a browser launch. The normal
launcher and dependency-only mode are unchanged. Open the printed URL yourself.
Control-C ends just that foreground test instance; temporary project and media
files remain in the printed directory, for manual removal once no longer needed.

The isolated launch regression uses two actual launcher processes and two
loopback ports, checks their version health and empty project lists, saves into
one and verifies the other has not changed. It uses an unrelated scratch store
sentinel, plus an occupied fake listener which accepts no requests from the
launcher and remains available afterwards. No normal port, browser profile,
or real project files are used. This cannot prove a fresh dependency-free
installation or full offline feature compatibility.

## Stronger fresh-launch acceptance (macOS process-local isolation)

Opt in with preinstalled Mac dependencies. This does **not** turn off Wi-Fi,
change network settings, install software, run a firewall, or use the normal
port 8768:

```sh
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin node qa/check_offline_workflows.cjs --parallel-seatbelt
```

- Runs the same three workflow checks using the **actual Finder launcher
  `--parallel-test PORT`**, with distinct fresh empty workspace, HOME,
  loopback origin and Chrome profile. The exchange workflow uses two stores.
  The default unflagged page-only check retains its existing behavior.
- The legacy macOS `sandbox-exec` profile expressly denies non-loopback IP
  networking in the launched server process tree. Before exec'ing the actual
  launcher, a harmless TCP control verifies 127.0.0.1 works and that a
  documentation-only reserved IP receives immediate EPERM/EACCES; an actual
  child process must observe the same denial. A timeout does not count as
  proof. If the legacy platform facility is absent or refuses its policy,
  the opt-in suite fails rather than silently dropping the restriction.
- Chrome keeps its own sandbox. Its fresh process gets a reject-only local
  HTTP/CONNECT proxy (no forwarding code), exact application-origin port
  bypass, host resolution and non-proxied WebRTC restrictions, and the
  existing page-specific request interception. An independent browser page
  sends a documentation-only HTTP destination to the local proxy and checks
  403. Ordinary Chrome background requests attempted through the configured
  proxy are observed and rejected. The page guard asserts no workflow-page
  request escaped the approved origin. This is **not** kernel-level
  confinement of Chrome, proof about every possible Chrome subsystem or socket
  type, or a collection of network/packet data from unrelated processes.

Verified on Mac mini M1/macOS with preinstalled Chrome 159, Python and FFmpeg
under 0.77.0: video opened from empty store, imported a local native brightness
preset, split, edited, saved/reopened and produced H.264/AAC with 60 decoded
frames and 421/733Hz tones; transparent PNG/PSD validated alpha 0/128 and
editable reimport/re-export; portable ZIP transferred exact source data to a
second empty store, refused malformed input and exported real A/V after reopen.
The workflow checks took 3.128 s, 4.287 s and 6.185 s respectively in that run
(including scoped launch and cleanup, not performance targets). The five
profiles' local deny proxy logged 6 HTTP and 77 CONNECT refusals including
negative controls and browser background; none were forwarded. A browser
close during archive upload/reopen also produced a transient localhost
connection reset traceback in the server, without loss or failed assertions.
The OS network stayed unchanged. No bare/offline machine installation without
existing dependencies or real Adobe round trip was tested.

## 준비된 별도 오프라인 실행 도구

기본 설치를 바꾸지 않고, 사용자가 이미 준비한 **Python 3.10 이상
실행 파일의 절대 경로**와 **`ffmpeg`·`ffprobe`가 함께 있는 절대 경로
폴더**를 명시할 수 있습니다. 사전 확인만 할 때:

```sh
./컷\ 스튜디오\ 열기.command --offline-toolchain-check /absolute/python3 /absolute/media-tools
```

별도의 포트와 새 빈 데이터 폴더에서 서버를 열려면:

```sh
./컷\ 스튜디오\ 열기.command --offline-workspace 18879 /absolute/python3 /absolute/media-tools
```

선택한 두 미디어 실행 파일을 검사하고 작은 H.264/AAC를 실제로
만들어 읽어봅니다. 둘 중 하나가 없거나 실행이 안 되면 다른 도구로
대체하지 않습니다. Python도 시스템 설치 도구를 자동으로 부르지
않습니다. 진단만 하면 서버를 열거나 데이터를 생성하지 않습니다.
실행 모드는 기존 기본 포트와 기존 프로젝트를 건드리지 않으며
자동으로 브라우저를 열지 않습니다. 출력된 로컬 주소를 여세요.
이 모드 자체는 시스템 네트워크나 기존 런타임을 변경하지 않습니다.

실제 Mac M1에서 앱 소스만 공백·한글이 포함된 별도 임시 위치로
옮기고, 새 HOME과 임시 작업공간으로 실행했습니다. 로컬 보유
Python 3.13과 독립 설치되어 있던 Kdenlive 번들의 FFmpeg/FFprobe
9.1을 지정했습니다. 서버 하위 프로세스는 루프백 외 네트워크와
설치된 Homebrew FFmpeg 디렉터리의 읽기·실행을 거부하는 시험
정책에서 실행했고, 별도 Chrome 프로필은 기존 전달 없는 거부
프록시를 사용했습니다. 로컬 거부 제어가 통과한 뒤 실제 영상 편집
및 H.264/AAC 파일 내보내기, 알파 PNG/편집 가능 PSD 재열기,
원본 포함 ZIP을 다른 빈 프로젝트로 복원 후 출력까지 통과했습니다.
실행 파일이 없는 지정 폴더의 사전 확인은 대체 설치 없이 실패했습니다.

이 검증에서 다른 번들의 실행 파일은 **복사, 설치, 재서명 또는
배포하지 않았습니다**. 이미 준비된 로컬 실행 도구를 선택하는 흐름이지
번들을 배포한다는 뜻이 아닙니다. 기존 Python과 브라우저는 필요하고,
옵션 기능의 전체 코덱 호환이나 아무 의존성도 없는 새 Mac에서의 설치는
미검증입니다.

```sh
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 12 \
  node qa/check_prepared_offline_workflows.cjs /absolute/python3 /absolute/media-tools
```

## 소스 전용 로컬 배포 ZIP: 빈 폴더 설치 및 실제 오프라인 실행

새 배포 폴더가 필요하면 기존 체크아웃에서 앱의 **커밋된 소스만** ZIP으로
묶어 직접 점검·설치할 수 있습니다. 작업 중인 소스, 사용자 프로젝트,
키, 미디어, Git 기록, 바이너리, Python/FFmpeg/브라우저는 배포에 넣지
않습니다. 패키지는 로컬 작업용입니다. 다른 제품의 실행 파일이나
런타임을 복사·공개하지 않습니다.

```sh
/absolute/python3 -B offline_source_package.py build "$HOME/Desktop/cut-offline-source.zip"
/absolute/python3 -B offline_source_package.py check "$HOME/Desktop/cut-offline-source.zip"
/absolute/python3 -B offline_source_package.py install "$HOME/Desktop/cut-offline-source.zip" "$HOME/Desktop/Cut Studio Offline"
```

설치할 폴더는 미리 만들지 마세요. 기존 폴더에는 설치하지 않으며 원본이나
기존 프로젝트를 수정하지 않습니다. 파일 종류·크기와 앱 소스 매니페스트를
검증합니다. 매니페스트는 패키지 내부 일관성을 확인하며 출처를 보증하는
서명이 아닙니다. 신뢰하는 소스 패키지만 사용하세요. 설치된
`OFFLINE_START.md`의 명령으로 **이미 준비된** 도구를 명시해야 열리고,
기본 열기 및 일반 앱·미리보기 포트(8768/18768)는 거절합니다.

0.113 기반의 격리된 Mac M1/Chrome 시험에서 같은 커밋으로 생성한 두 ZIP
바이트가 같았고, 한글·공백 경로에 소스 252개를 설치했습니다. 변경된
내용, 기존 목적지, 누락된 지정 도구, 기본 실행과 예약 포트 시도는
거절했습니다. 설치된 폴더에서 기존 로컬 Python 3.13 및 지정한 FFmpeg/
FFprobe를 **복사하지 않고** 사용해, 기존 프로세스별 루프백 제한 및
Chrome 거부 프록시 아래 3개 작업(영상 편집/프리셋/MP4, 투명 PNG와 레이어
PSD, 원본 포함 ZIP의 새 저장소 복원/실제 AV 출력)을 모두 다시 확인했습니다.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 15   node qa/test_offline_source_bundle.cjs /absolute/python3 /absolute/media-tools
```

앱 소스의 오프라인 배포/실행 경로가 실제로 확인됐지만, 이 ZIP만으로 모든
의존성을 신규 Mac에 설치할 수 있는 것은 아닙니다. 전체 머신의 네트워크를
끄거나 기존 앱을 종료하지 않았고, Adobe 호환 및 모든 선택 기능을
검증하지도 않았습니다.

### v2 소스 배포: 네이티브 헬퍼 누락 방지

기존 v1 ZIP은 루트 Python과 정적 UI에 한정되어 있어 설치한 폴더에서
고정 네이티브 이미지 작업기와 Apple 오디오 헬퍼를 준비할 때 원본
소스가 누락되는 문제가 있었습니다. 새 v2 ZIP은 앱이 소유한 C,
Swift, Python 작업기 소스와 필요한 고정 진입점을 동봉합니다.
지원되는 데이터 전용 MCP 파서 어댑터가 소스에 있을 때는 해당
스크립트와 브라우저 파서도 함께 필요합니다. 임의 native 파일,
이미 빌드한 작업기, 설치 영수증, 실행 바이너리, 외부 플러그인
번들 및 Adobe 확장 패키지는 여전히 동봉하지 않습니다.

v1 ZIP의 검사·설치는 계속 가능하나 네이티브 헬퍼 소스 포함 여부는
false로 표시합니다. v2에서는 필요한 헬퍼 중 하나가 누락된 잘못된
매니페스트 및 외부 경로·임의 native 파일을 거절합니다. 네이티브
헬퍼 소스 포함은 실행 도구의 설치 또는 실행 가능성 보증이 아닙니다.

별도 Mac 명령줄 개발 도구가 실제 준비된 경우에만, 설치된 소스
폴더에서 사용자 직접 명령으로 선택 네이티브 이미지 작업기를
빌드할 수 있습니다. 자동 빌드·도구 설치·외부 다운로드는 없습니다.

```sh
/absolute/python3 -B native_tone.py --build
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin python3 -B -m unittest qa.test_offline_source_package
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 15 \
  node qa/test_offline_native_source_bundle.cjs /absolute/python3 /absolute/media-tools
```

마지막 검사는 커밋된 소스를 실제 v2 ZIP으로 묶어 빈 경로에 설치하고,
원래 로컬 도구를 명시한 격리된 Finder 실행과 Chrome의 이미지 작업
기능을 시험합니다. 빌드는 편집기 요청에서 하는 것이 아니라 별도의
명령으로 수행되며, 테스트 프로세스의 비루프백 거부 정책을 상속합니다.
기존 브라우저 프로필·일반 포트·사용자 프로젝트와 네트워크 설정은
변경하지 않습니다. 모든 Apple 오디오·서드파티 선택 기능 및
독립 새 Mac에 대한 무의존성 배포는 이 검사의 범위 밖입니다.


실제 Mac mini M1에서 v2 ZIP을 새 공백·한글 경로로 설치해 고정
네이티브 소스 5개의 매니페스트 SHA-256과 파일 모드를 확인했습니다.
기존 설치 Python 3.13, Kdenlive 번들에 이미 있는 로컬 FFmpeg/FFprobe,
이미 준비된 Apple 명령줄 개발 도구만 사용했습니다. 다른 제품의
실행 파일은 복사하거나 배포하지 않았습니다. 네이티브 작업기가 없는
초기 상태와 손상된 영수증에서는 UI/서버가 거절했고, 명시적 로컬
빌드 뒤 Chrome에서 만든 neutral/mono/contrast 파생 이미지의 RGBA가
독립 기준과 완전히 일치했습니다. 원본 PNG 바이트는 변하지 않았고,
저장·재열기 후 생성 이미지를 타임라인에 넣었습니다. 정상 앱 포트나
데이터 폴더를 사용하지 않았으며, 테스트가 만든 작업기와 임시 데이터는
제거했습니다. 이는 소스 누락을 해결한 실제 설치 검증이며 다른
Mac에 컴파일러·미디어 도구·브라우저 없이 배포하는 검증은 아닙니다.

### 독립 Mac 실행 도구 후보: 직접 의존성 사전 점검

소스 ZIP의 실행 시험을 통과해도 기존 시스템의 동적 라이브러리를
몰래 필요로 할 수 있습니다. 새로 준비한 신뢰할 수 있는 Python/
FFmpeg/FFprobe 후보에 대해 직접 Mach-O 로드 선언과 ARM64 슬라이스,
미디어 도구 빌드 플래그를 읽는 별도 로컬 진단을 제공합니다.

```sh
/absolute/python3 -B offline_dependency_audit.py /absolute/media-tools
```

Apple 개발자 검사 도구가 이미 준비되어 있어야 하며, 지정된 후보는
설치·복사·재서명하지 않습니다. FFmpeg/FFprobe 버전을 읽기 위해
신뢰하는 실행 파일만 명시하세요. 결과는 경로 대신 직접 선언 개수와
차단 사유를 제공합니다. 절대 외부 의존성, 상대 로더 의존성(별도
Frameworks 등이 필요할 수 있음), ARM64 누락 및 nonfree 플래그를
표시합니다. 직접 선언만 깨끗해도 전이 의존성·Python 표준 라이브러리·
브라우저·라이선스·새 Mac 실제 실행은 별도 검증 대상입니다. 종료
코드 1은 알려진 직접 차단 사유, 2는 검사 실패, 0은 추가 독립
검증 필요 상태이지 배포 허가나 독립 실행 인증이 아닙니다.

기존 Mac에서 Python 3.13 실행 파일의 Homebrew framework 절대
참조, Kdenlive 번들의 FFmpeg/FFprobe 9.1의 상대 Frameworks
참조와 nonfree 빌드 플래그를 각각 확인했습니다. 해당 FFmpeg의
자체 라이선스 출력도 재배포할 수 없음을 명시합니다. 이 번들
바이너리를 배포하지 않으며, 기존 로컬 실행 성공만으로 QA-04를
완료 처리하지 않습니다.

## Portable source archive manifest and HTML dependency floor

The source-only v1/v2 archive integrity checker and builder now reject names
which collide after Unicode normalization and case-folding, even on a
case-sensitive build volume (commonly case-insensitive target macOS volumes
otherwise disagree). This occurs before creating a destination or archive. ZIP
member names which the ZIP parser truncates (e.g. embedded NUL) are also
refused. The manifest parser rejects duplicate keys at every JSON nesting
level, and the revision must be an actual lowercase hexadecimal string, not
a numeric value coerced into one. No archive format identifier or existing
valid source digest has changed; this is a fail-closed integrity check, not a
publisher signature or authentication of the source.

For v2, actual local script `src` and stylesheet `link href` dependencies
declared in each included static HTML page must have matching exact packaged
members. The checker parses source HTML without loading a browser or executing
any script. Absolute local `/...`, page-relative `./...` and plain local names
are supported; query/fragment cache hints don't change the required member.
External, traversal/unsupported paths, missing or ambiguous script/stylesheet
references refuse. This closes the specific case where a missing JS/CSS was
removed and the remaining archive digests recomputed, yet `check`/`install`
previously treated the archive as complete. v1 remains readable without this
new page-closure floor. The check is deliberately limited to actual HTML
references, not every optional server route name, dynamic JavaScript import,
CSS URL, package import, runtime dependency or full UI behavior. At .180,
`icon.svg` and `timeline.css` are stale optional server allowlist entries not
referenced by any included HTML, and are not used to invent a missing asset.
All seven committed static HTML pages pass the new source-only lint.

Nine synthetic source-package unit tests passed, including valid v1/v2,
rehashed missing required assets, duplicate top-level/nested manifest keys,
case-equivalent names at check/install/build, embedded NUL aliases, invalid
revision type, nonlocal/ambiguous HTML references, and existing native helper
scope. These tests create only tiny synthetic source archive fixtures in their
own temporary directories; no private offline package, runtime, application,
SDK, browser or media execution/installation occurred. QA-04 remains partial:
clean-Mac installation, actual independent interactive runtime, SDK import and
redistributable license provenance are separate unresolved acceptance gates.

A follow-up closes a static URL-resolution ambiguity: any authored HTML
`<base href>` is now refused, even if the value is relative, empty, bare,
duplicated, or appears after a script declaration. Otherwise a local-looking
`src="main.js"` could resolve against an external or different base despite
the matching packaged file. `<base target>` without `href` does not override
URL resolution and remains allowed. The current committed HTML uses no authored
base href. Ten pure synthetic tests now pass, including rehashed external/local
base overrides refusing check, install and build before writing a destination.
