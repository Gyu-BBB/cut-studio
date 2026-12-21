# OUT-10 subset: transparent PNG still
- **Frame PNG** in the program monitor exports the current composited frame at the project resolution as 8-bit RGBA, not a screenshot or a layered file. Empty frames are rejected.
- macOS Chrome exported a 1280×720 composite. With the blue background track visible, its sample pixel was (0,0,253,255). With that track hidden, the sample was (0,0,0,0) and the foreground stayed opaque. Both files were independently decoded with FFmpeg. The English UI label was also checked.
- TIFF/JPEG and numbered frame ranges are not provided by this control.
