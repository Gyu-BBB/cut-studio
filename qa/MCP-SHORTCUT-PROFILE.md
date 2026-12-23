# UI-06: native shortcut profile preview (bounded MCP)
`--enable-shortcut-profile` opts into `inspect_native_shortcut_profile`.
The tool reads no settings, files, projects, key events or browser state.
The input declares Korean/English, a bounded search query, either the
literal `defaults` or all eight native editable unique canonical keys,
one known action, one proposed supported or reserved key, and whether a
modifier is held. It returns matching native catalog rows, a decision
(accepted, invalid, reserved, fixed or conflict), the conflicting command
if any, and the proposed complete profile only when accepted. It never
executes, registers, saves or installs any binding. Search and validation
use the same JavaScript functions as the native settings dialog, via a
fixed local Node adapter; no injected code or arbitrary path accepted.
Only the existing eight editable and four fixed native rows are covered.
No user preference file or live browser profile is consulted.

Verification: official local MCP SDK (opt-in, typed negative cases and
unchanged private sentinel), static schema/catalog, and actual isolated
Mac Chrome. Compared all 12 native rows and bilingual filtered rows to
SDK results, rejected conflicting J and Backspace, accepted X for split,
saved/reloaded only within a new private synthetic browser profile.
Existing native keyboard mapping regression also passed, including
actual split execution, scope/focus protection, fixed undo/save, modifier
rejection, invalid stored profile recovery and default reset.
