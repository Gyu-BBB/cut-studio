# FX-11: Chroma key and spill reduction
- Choose Chroma key in the video or image effects stack. Place the replacement background on a lower track.
- Adjust key RGB, tolerance, soft color-distance transition and green/blue spill. This multiplies source alpha and round-trips through the Cut Studio visual preset.
- FFmpeg regression tests cover green/blue keys, alpha and soft edges. macOS Chrome retained the key after reopening; the exported 720p MP4 decoded a blue background and retained the foreground patch. Layered PSD retained the keyed upper layer as a 240×280 pixel layer at (520, 220).
- Hair, transparent fabrics, uneven lighting and long 4K exports have not been evaluated.
