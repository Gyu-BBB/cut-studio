# PRJ-02 — Unsaved change warning

Reproduce on Mac Chrome: `node qa/test_unsaved_change_browser.cjs`. The browser harness starts an isolated app with a temporary project store and Chrome profile. If needed, point `CUT_STUDIO_PUPPETEER` at the existing Puppeteer Core install and `CHROME_PATH` at Chrome. No real projects are used or touched.

- Clean Open and New and clean reload: no confirmation.
- Dirty Open and New: real confirm dialogs appear. Cancel retains the original project name and edits; accepting allows switching or creating a blank project. Korean and English confirmation strings checked.
- Chrome's native `beforeunload` dialog on dirty reload and tab close: cancel retains edits; accepting reload restores the saved project, and accepting close closes the tab.
- Reproduced baseline gap: a title still focused after typing was uncommitted on native reload; the browser did not warn. Before the dirty check, the app now uses the same blur/change commit path for a focused title or clip inspector editor. Checked for both title and clip text, including cancel retaining typed values. No Chrome page errors.

Chrome controls wording and when it is willing to display a native unload prompt, including prior interaction requirements. Hard process termination and other browsers were not tested. The warning is not itself a guarantee of draft persistence; explicit project Save is distinct from auto-recovery.
