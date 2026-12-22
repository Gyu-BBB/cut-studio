# FCP 7 XML: sequence point markers

FCP 7 XML import/export preserves native point marker titles and integer
frame positions on the selected top-level sequence. Export writes xmeml v5.
Import accepts v4/v5 markers with one plain name, in frame index, and
out=-1 (no Out point), at standard existing non-NTSC integer timeline rates.
Marker bounds follow the sequence duration, with at most 100 named entries.
Apple's [element catalog](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html)
and [timing guide](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Topics/Topics.html)
are the format references. Marker text is escaped as XML, never evaluated.

Range markers, nonrepresentable names/positions, and clip/source/nested
markers are omitted and counted. Point markers with comments or colors keep
their accurate name and time only; the omitted annotations are disclosed.
Native marker IDs regenerate. Imported XML is saved to a separate project;
media references remain name hints for already registered files only.
Direct .prproj import, Adobe/Premiere or Final Cut host validation, marker
ranges, NTSC or colored marker rendering are not claimed.

Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_xmeml_markers_browser.cjs
downloads XML independently checked for point names and frame indices 0/4/13.
A v4 variant with an unsupported range/comment/source marker displayed all
three loss notices. The fresh project reopened exact names and frame
offsets with original project bytes intact. FFmpeg decoded the actual
app PNG blue from precisely the original video source trim, not frame zero.
No foreign paths open. Python unit runs qa.test_exchange and
qa.test_exchange_preflight also check structure and omission reasons.
