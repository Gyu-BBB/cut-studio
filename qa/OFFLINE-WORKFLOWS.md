# QA-04: 네트워크를 쓰지 않는 새 브라우저 작업 공간 검증

맥에서 각각 빈 Chrome 프로필과 별도 작업 저장소를 사용한다. 브라우저 편집기 탭은 테스트용 로컬 앱의 정확한 오리진, 같은 오리진의 Blob, 데이터 URL 외에 접속할 수 없다. 서비스 워커와 외부 캐시를 사용하지 않으며, 차단한 요청이 하나라도 있으면 테스트가 실패한다. 로그인·클라우드 키를 넣지 않는다.

```sh
export CUT_STUDIO_QA_LOOPBACK_ONLY=1
node qa/test_named_effect_presets_browser.cjs
node qa/test_original_codec_matrix_browser.cjs
node qa/test_project_package_browser.cjs
```

1. 시각 효과가 있는 이미지 프로젝트에서 프리셋을 파일로 받아 별도 프로젝트에 불러온다. 적용 전후 미리보기와 디코딩한 MP4 픽셀을 비교한다.
2. ProRes·HEVC·MXF 원본에서 실제 구간을 편집하여 저장·재열기·MP4 출력을 수행한다. 36프레임과 세 오디오 신호를 검사한다.
3. 원본을 함께 묶은 편집 프로젝트를 또 다른 빈 작업 공간에 복원해서 출력 영상·음성을 확인한다.

이 테스트는 새 Chrome 프로필에서 편집기 페이지가 외부 서비스 없이 동작함을 검증한다. 맥 전체의 물리 네트워크를 끄거나, Python·Chrome·FFmpeg가 전혀 없는 신규 맥으로 앱을 설치하는 시험은 아니다.
