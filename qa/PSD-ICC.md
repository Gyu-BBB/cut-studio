# XCH-17 · 제한된 sRGB ICC 유지

PSD의 ICC 리소스 헤더와 태그 목록의 길이만 검사하고, 버전·색상 공간과 보존 여부를 사용자에게 표시합니다. RGB 8비트 PSD의 포함 프로필이 이 맥의 macOS 기본 sRGB 파일과 바이트 단위로 동일할 때만 가져온 합성 PNG와 분리 레이어 PNG에 동일한 ICC를 붙입니다. 검사에서 확인되지 않은 프로필, 손상·중복 리소스와 원본이 명시적으로 프로필 적용을 끈 경우는 구분해 알리고, 외부 프로필을 해석하거나 새 색 공간으로 변환하지 않습니다. 합성 디코더로 전달하기 전에 원본 리소스는 제거합니다.

PSD 합성·레이어 내보내기에서 브라우저의 sRGB/RGBA 8비트 샘플을 사용하고, 검증된 macOS sRGB가 있는 경우 이 프로필을 내보낸 PSD에 넣습니다. 이 경우에도 작업에 섞인 모든 원본의 프로필을 각각 유지하거나, 16/32비트·광색역·CMYK·HDR·모든 혼합 모드를 보존한다는 뜻은 아닙니다. PSB 프로필 처리도 이번 범위에 포함되지 않습니다.

실제 Mac Chrome에서 직접 생성한 작은 PSD를 합성과 레이어로 가져왔으며, RGB [34,88,143] 일치, 양쪽 PNG와 내보낸 PSD의 동일 프로필 바이트, 손상 ICC 경고와 PNG에 미포함, 원본 PSD 불변을 확인했습니다. Photoshop 앱 자체 호환 검증은 별도입니다.

검증 명령: `PYTHONPATH=. python3 -B -m unittest qa.test_psd_icc`, `PYTHONPATH=. python3 -B qa/psd_import_report_check.py`, `PYTHONPATH=. python3 -B qa/psd_export_layers_check.py`, `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_psd_icc_browser.cjs`.

형식 참고: [Adobe PSD 리소스 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/), [ICC 프로필 평가](https://www.color.org/profiles/assessment/), [W3C PNG iCCP](https://www.w3.org/TR/png-3/).
