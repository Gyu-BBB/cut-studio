# PRJ-05 — Portable native project package

In Project Open, choose **Save current project package** to download a ZIP with a snapshot of the current edit and original media. On the other computer, choose **Open project package**. Cut Studio stores it as a new project with freshly assigned media IDs without overwriting other projects or reusing original file paths. Other project data remains untouched; only the original media and recognized native edit fields are transferred. Proxies and previews are not included, and browser previews are generated again on import.

The package supports Cut Studio native version 1, up to 32 original media items and a total of 512 MiB. Unsupported dependencies (external LUTs, non-default fonts, plug-ins) are rejected instead of omitted; system fonts/FFmpeg may still differ across computers. Arbitrary ZIP files, nested archives, linked files and ZIP compression are not accepted. Only this feature's fixed manifest and numbered file layout are read. Don't publish a package as a code artifact: it contains original media and editable project content.

Mac Chrome QA uses independent app data stores. Export a fixture, open in the other store with no originals, verify byte-identical copies, render real MP4, and decode video and audio. A ZIP with an undeclared entry leaves destination data unchanged.
