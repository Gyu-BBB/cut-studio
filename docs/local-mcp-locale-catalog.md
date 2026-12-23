# Local native UI locale catalog (UI-02 / UI-03)

Start the local stdio MCP server with `--enable-locale-catalog` and use
`get_native_locale` with `{"language":"ko"}` or `{"language":"en"}`.
Returns the native default Korean, selectable languages, browser-local
persistence policy, locale and 16 fixed editor labels. No current browser
preferences are read or changed. No project name, free text, files or editing
commands may be supplied, and no translation of arbitrary content is provided.
The main editor and local Node adapter share the same shipped dictionary.
English selection persists for the browser origin if local storage is available;
a missing or invalid saved preference falls back to Korean.
