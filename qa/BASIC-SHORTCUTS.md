# UI-05 · 기본 편집 단축키

| 동작 | 키 |
| --- | --- |
| 재생 / 일시 정지 | Space |
| 역재생 / 정지 / 정방향 재생 | J / K / L |
| 한 프레임 앞뒤로 이동 | ← / → |
| 재생 헤드에서 선택 클립 분할 | D |
| 선택 클립 삭제 | Delete 또는 Backspace |
| 프로젝트 저장 | ⌘S 또는 Ctrl+S |
| 실행 취소 | ⌘Z 또는 Ctrl+Z |
| 다시 실행 | ⇧⌘Z, Ctrl+Shift+Z, ⌘Y 또는 Ctrl+Y |

기존 키 배치를 유지한다. 방향키 반복으로는 프레임을 이동할 수 있지만, 키를 누르고 있을 때 분할·삭제·저장·실행 취소·재생 토글이 연속 실행되지는 않는다. 입력창, 텍스트 영역, 편집 가능한 텍스트, 네이티브 모달 및 한글 등 IME 조합 이벤트에 전역 편집 단축키를 실행하지 않는다. 버튼의 Space 활성화 및 패널 구분선의 방향키 동작은 유지한다.

`node qa/test_basic_shortcuts_browser.cjs`는 임시 데이터를 사용하는 Mac Chrome에서 실제 키보드 이벤트로 저장·재열기와 기본 편집을 검증한다. `node qa/test_jkl_shuttle_browser.cjs`와 `node qa/test_workspace_panel_sizing_browser.cjs`는 기존 재생/패널 동작 회귀검사다. 실제 한국어 조합 입력기, Safari/Firefox 및 최상위 OS 전역 단축키는 이 테스트의 범위 밖이다.
