# SDR saturation keyframes (MOT-08 subset)

Choose **Saturation** under **Transform & color keyframes** for a visual clip. The animated RGB saturation range is 0–200%; 100% is neutral. Clearing the saturation curve restores the static clip saturation without changing any brightness curve or position key. The RGB calculation uses the standard SDR luminance mix and keeps alpha. The existing pixel-frame budget now counts brightness and saturation passes separately. Other effect-stack parameters, including blur, are not animated by this feature.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_saturation_keyframes_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_brightness_keyframes_browser.cjs
python3 -m unittest qa.test_animated_brightness qa.test_visual_fx
```

Actual Mac Chrome test: a colored photo with an independent +25% brightness key animates 100 → 0 → 100% saturation (Ease in and Hold); it is saved and reopened, then rendered as 18-frame MP4. The checked RGB samples agree within 2 values on an 8-bit channel in this fixture; the grayscale pixels preserve equal RGB values. Clearing saturation restores the preset 75% saturation without losing brightness. A tiny FFmpeg fixture exercises exact alpha, both clipping bounds and source RGB at 100%.
