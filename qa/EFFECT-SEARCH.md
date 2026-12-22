# UI-08: Effect search and favorites

Select a video or image clip and open the Effect stack in the inspector. Search by either Korean or English name regardless of UI language; examples of aliases include “bloom”, “광선”, “green-screen”, and “녹색 배경”. Select a result, then click **Add effect**. The star adds or removes the selected catalog effect from favorites; use **Favorites only** to filter. Searching and favoriting never themselves change the clip. Results and disabled actions distinguish an empty list.

Favorites are stored in the local browser profile; there is no project-file storage, remote sync, or portable favorite list. Search covers built-in visual effects available in the clip stack, not audio effects, transitions, or named effect presets.

Mac Chrome: `node qa/test_effect_search_browser.cjs` verifies both UI languages and aliases, favorites persistence after reload, no-result protection, a real glow preview, and saved effect scope. `node qa/test_highlight_glow_browser.cjs` checks that direct effect selection and existing PNG/MP4 outputs still work.
