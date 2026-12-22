# 오프라인 AAF 스테레오 L/R

오프라인 AAF 내보내기에서 **스테레오 원본의 L/R 채널을 별도
오프라인 트랙으로 기록**을 켤 수 있습니다. 검증된 48 kHz PCM16 스테레오
WAV 원본 두 개까지 최대 네 컷, 24/25/30 fps, 효과·게인·전환 없는
기존 오프라인 타임라인만 지원합니다. 기본 AAF 내보내기는 그대로입니다.

[AMWA AS‑01 §7.8](https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf#page=15)에
따라 CompositionMob, MasterMob과 SourceMob이 물리 트랙 번호 1/2에
해당하는 두 모노 트랙을 갖습니다. SourceMob은 슬롯에 연결된 개별
PCMDescriptor를 MultipleDescriptor에 넣습니다. 파일 위치·원본 이름과
내장 미디어는 제공하지 않습니다. 좌우 컷 경계, 소스 범위, 오디오
규격과 두 트랙의 공통 소스를 확인한 경우만 각각의 등록 스테레오 WAV로
재연결하며, 한쪽의 편집점이나 연결 원본이 다르면 거절합니다. 원본의 실제
내용이 맞는지는 사용자가 직접 확인해야 합니다.

```sh
CUT_STUDIO_AAF_PYTHON=/path/to/optional-pinned/python \
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_paired_stereo_browser.cjs
# 같은 준비에서 원본 2개, 4컷도 시험:
CUT_STUDIO_AAF_PYTHON=/path/to/optional-pinned/python CUT_STUDIO_QA_AAF_MULTI_STEREO=1 \
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_paired_stereo_browser.cjs
```

Mac Chrome에서 다른 톤과 이득을 가진 좌우 채널의 원본 한 개를
두 구간으로 나눈 경우와 원본 두 개의 네 컷을 재가져오고, 저장·재열기 뒤 PCM24
출력의 19,200 / 46,080 스테레오 샘플 프레임이 원래 프로젝트 출력과 동일한지
검증합니다. 독립 pyaaf2 구조 검사 및 원본 샘플별 좌우 레벨 확인을
포함합니다. Adobe/Avid 등 외부 편집기에서의 호환성은 확인하지
않았으며 모든 스테레오 AAF의 가져오기·내보내기를 뜻하지 않습니다.
