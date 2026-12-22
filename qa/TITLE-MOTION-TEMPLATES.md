# GFX-19 · Editable title motion templates

Use **Motion title** in the timeline toolbar to choose Title reveal, Lower third, or Intro. Edit wording, installed font, color, and duration, and add an editable title at the playhead. Templates instantiate plain native text clips with position, scale, and/or opacity keys. All their text and animation properties remain independently editable in Properties. The lower third is a single moving, left-aligned text element, not a supplementary graphic or multi-layer title.

Save the form under a name to reuse it in another project or after a browser restart. The library stores up to 20 items in the current browser profile; it is not shared with another browser or computer. Missing fonts require choosing another installed font. Template instances remain standard native clips, so the existing player and MP4 renderer need no new dependencies. This is not Adobe MOGRT import/export or a full scene template system.

Mac Chrome check: `node qa/test_title_motion_template_browser.cjs` covers the built-in options, a named lower-third template saved then loaded in another project after reload, an editable change to text/color, the installed font, actual timeline playback, and independent pixel measurement at two frames in a short decoded MP4.
