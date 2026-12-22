# Keyframed soft blur strength (MOT-08 subset)

For a visual clip, choose **Soft blur strength** from **Transform & effect keyframes**. At 0% it is off; at 100% it mixes four fixed, 4-pixel neighbor taps with the center. This is an adjustable strength control for a standalone, lightweight blur: it does not change the separate Gaussian Blur effect's X/Y radii or support arbitrary plug-in properties. It follows the visual effect stack; color controls and masks still run in their regular order. It preserves center alpha and suppresses hidden-neighbor RGB. It shares the existing keyframe normalization, split and easing model. The browser uses WebGL; when preview textures are scaled, sampling taps are rounded to the preview texture pixel grid. A bounded output budget rejects expensive runs rather than silently skipping the effect.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_soft_focus_keyframes_browser.cjs
python3 -m unittest qa.test_animated_brightness qa.test_visual_fx
```

Isolated Mac Chrome test: 0 → 100 → 0 with linear and hold; save/reopen and decode the 18-frame MP4. Edge-pixel pairs: preview (40,200), (50,190), (60,180), (60,180), (40,200); decoded output (38,198), (48,188), (56,180), (59,179), (38,198). The nonzero clip start, sharp neutral frames and monotonic edge softening are checked; the test scene is an SDR photo-to-video fixture, not an arbitrary-source quality guarantee. FFmpeg RGBA test verifies unchanged alpha and no hidden white RGB in the neighbor contribution.
