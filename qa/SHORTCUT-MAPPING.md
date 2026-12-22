# UI-06: Search and reassign keyboard shortcuts

Open **키보드 단축키 / Keyboard shortcuts**. Search by Korean or English action name or current key. Choose Change and press one supported key. A duplicate or a modified/reserved key leaves the old mapping intact. Preferences are browser-local; settings persist across reload on the same app origin and profile but do not follow a project or sync to other browsers. Restore defaults if needed.

Playback, reverse/stop/forward shuttle, frame steps, split, and the primary delete shortcut are editable to unmodified English letters, numbers, Space, Left, Right or Delete. Standard Ctrl/Cmd save/undo/redo chords and the Backspace delete alias stay fixed. Native input controls, modal dialogs, IME events and edit repeats retain guards. No multi-key chords, non-Latin remaps, persistent cross-device profiles, or custom external commands.

Browser acceptance: `node qa/test_shortcut_mapping_browser.cjs` and `node qa/test_basic_shortcuts_browser.cjs` on Mac Chrome, each under temporary test storage.
