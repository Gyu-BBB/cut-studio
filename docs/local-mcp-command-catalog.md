# UI-09: local static command search

Enable `--enable-command-catalog` on the existing local stdio MCP server.
`search_native_commands` takes an exact four-field request:
```json
{
  "language": "ko",
  "query": "bloom",
  "available_controls": ["project-save", "split-clip"],
  "include_effects": true
}
```
The tool returns only fixed built-in command IDs and localized labels using
the native command palette normalization (NFKC, case-insensitive,
punctuation splitting), token matching, registry order and 40-result cap.
The same native JavaScript functions serve both the actual browser picker
and the fixed local data-only Node adapter. There is no browser connection,
no project selection or media search, no execution, and no preference
access. The caller declares availability of the eight supported controls
and whether a visual effect target is eligible; the result is not a
statement about a live editor. Dynamic media results may change native
visible order/cap in real projects and are deliberately omitted here.
The exact query is not echoed. Invalid context or unavailable fixed local
Node runtime fails closed.

Mac QA: actual accessible command picker and official MCP SDK returned
identical static rows in order for 19 Korean/English search and declared
context combinations on a synthetic project; media names remained excluded,
Escape restored focus, original project bytes were unchanged. Existing
keyboard-only picker execution test (media selection/addition, effect
application and save, Escape) also passed in an isolated synthetic store.
This is bounded MCP discovery, not remote editor control or full UI-09
agent parity.
