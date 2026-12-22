# RGB brightness keyframes (MOT-08 subset)

Select a photo or video clip and open **Transform & brightness keyframes** in the inspector. Choose **Brightness**. Add keys at the playhead, then edit values within −50% to +50%. A brightness curve overrides static brightness; clearing the curve restores the static value. Timeline normalization, splitting and Linear/Ease in/Ease out/Ease in/out/Hold use the existing keyframe model.

The video renderer applies a per-frame RGB multiplier without changing alpha. A bounded pixel-frame budget rejects expensive projects explicitly. Blur, saturation, other individual effect knobs, and title/audio effect keyframes are outside this subset.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_brightness_keyframes_browser.cjs
python3 -m unittest qa.test_animated_brightness
```

The Mac browser test configures 0 → +50 → 0 with Ease in and Hold, on a photo clip starting three frames into the timeline; it verifies the displayed transition, save/reopen, and decoded H.264. The standalone RGBA test checks signed gain and exact alpha at three nonzero timeline timestamps.
