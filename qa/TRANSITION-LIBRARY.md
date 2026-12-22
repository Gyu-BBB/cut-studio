# FX-03: Transition library

Select the incoming image or video that overlaps one earlier clip in the same visual track. The inspector groups wipes, pushes, slides and color dips. Enter a duration in **project frames**, then apply. No media offset, clip duration, or timeline placement changes. A shorter transition ends before the outgoing clip ends; the incoming clip is then normally composited on top. Leaving the duration at maximum on whole-frame aligned edits gives the previous full-overlap behavior. The metadata includes the original overlap when needed and stops taking effect if that overlap changes rather than silently moving the clips.

The existing two-clip, maximum eight-second overlap and transparent output/lower-layer restrictions still apply. Audio crossfades are separate. No automatic clip overlap, custom transition plugins, or arbitrary multiple-clip overlap.

Run `node qa/test_transition_library_browser.cjs` on Mac Chrome. Actual MP4 samples validate before/start/midpoint/end/after for a 12-frame wipe, 18-frame push and 24-frame black dip at 30 fps. Also checks the library grouping in English, selection persistence after reopening and rejecting a duration longer than the overlap.
