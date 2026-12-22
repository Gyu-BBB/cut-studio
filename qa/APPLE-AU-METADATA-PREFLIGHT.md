# Apple Audio Unit 시스템 메타데이터 검사 (AUD-10 전 단계)

```sh
python3 -I -B apple_au_preflight.py
python3 -B qa/test_apple_au_preflight.py
```

인자를 받지 않는 읽기 전용 CLI입니다. macOS의 한 시스템 파일
(`CoreAudio.component/Contents/Info.plist`)만 열어 공개 SDK에 정의된
`aufx` / `appl` 효과 식별자 5개를 확인합니다. 각 행은
`declared`(예상한 선언 확인), `not-listed`(이 파일에 없음),
`unexpected`(예상한 이름·버전 형태가 아님) 중 하나이고, macOS가
아니거나 시스템 파일이 예상과 다르면 검색 범위를 넓히지 않습니다.
버전은 런타임 호출 결과가 아니라 선언의 정수값입니다.

Apple의 [Audio Components 개요](https://developer.apple.com/documentation/audiotoolbox/audio-components)
는 번들 선언 방식과 시스템 검색 경로를 설명합니다.
[효과 및 악기 연동 예제](https://developer.apple.com/documentation/audiotoolbox/incorporating-audio-effects-and-instruments)
에서 검색과 인스턴스 생성은 각각 별도 단계입니다. 이 검사는 그 검색
API조차 호출하지 않습니다. 사용자·공용 플러그인 경로, AUv3 앱 확장,
플러그인 설정 또는 실행 파일을 읽지 않습니다. 레지스트리 조회, 서브프로세스,
네트워크, AudioToolbox 로딩, 오디오 장치 사용이나 플러그인 실행·생성도 하지 않습니다.

맥 미니에서 EQ(`nbeq`), 다이내믹스(`dcmp`), 피크 리미터(`lmtr`),
딜레이(`dely`), 리버브(`rvb2`)의 정확한 선언을 모두 확인했습니다.
실기 테스트는 새 임시 폴더에서, 프로그램이 연 경로가 시스템 선언 하나뿐인지
Python 감사 이벤트로 확인하고 폴더에 파일이 남지 않는지도 검사합니다.
이 결과는 이후 별도로 격리된 호스트에서 확인할 후보 ID 목록으로만
사용합니다. 실행 가능 여부, 오디오 처리, 프로젝트 저장/복원,
타사 Audio Unit·VST3 지원은 전혀 검증하지 않았습니다.
