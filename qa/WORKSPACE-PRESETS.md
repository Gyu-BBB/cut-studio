# UI-07 Workspace presets

In the timeline toolbar, select **Editing**, **Color**, **Audio**, or **Graphics** using the **Workspace presets** selector. Color and Graphics bring the properties panel to the left; Audio gives the timeline more space. The existing boundaries still resize by pointer or keyboard and adapt to the viewport. **Save my layout** stores the current panel sizes and side placements to the single **My layout** slot. Saving again replaces only that slot. The reset button returns to Editing without deleting the saved slot.

The active choice, manual resizing, and the saved slot persist per browser profile and origin. They do not alter the timeline, actually enable new color/audio tools, or travel with a project. Narrow windows keep the existing responsive positions and temporarily hide the workspace controls when neither axis can be resized. Returning to a supported display restores the chosen arrangement.

Verification on Mac Chrome:
- `node qa/test_workspace_presets_browser.cjs`: all four positions/sizes, custom slot, keyboard boundary behavior on switched sides, reload and responsive reversion, Korean/English selectors, unchanged unsaved name/clip state and unchanged saved project data.
- `node qa/test_workspace_panel_sizing_browser.cjs`: existing pointer and keyboard adjustments, resize limits and reset continue to work.
