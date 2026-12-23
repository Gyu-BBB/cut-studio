# UI-05 default keyboard routing preview

Opt in with `--enable-shortcut-route`. `preview_native_shortcut_route` uses
the native editor's keyboard routing with the default shortcut bindings only.
Supply a fixed key event (key, modifier booleans, composing/repeat/defaultPrevented
and keyCode 0 or 229) and explicit context booleans (textEntry, dialogOpen,
nativeSpace, nativeArrows, selected). Space uses the token `Space`.

Reports the globally routed action, whether the editor prevents native behavior,
and whether the action is invoked (repeated mutation shortcuts are suppressed).
This is a routing preview, not execution or validation of project-edit eligibility.
No live preferences, focus, keyboard events, project, media or browser state are
read or changed. A focused native button can still activate independently even
when the global routing result is null. Custom binding validation remains UI-06.
