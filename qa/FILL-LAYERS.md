# GFX-14 · Editable native fill layers

Add **Fill layer** from the timeline. Choose a solid, linear two-color gradient with angle, or generated checker pattern with cell size. Fill alpha is independent of the clip's regular opacity. A native image clip stores its recipe and a bounded PNG snapshot, up to 1920 px on each side. Select it and choose **Edit fill layer** to change the recipe. The standard compositing controls remain available: position, blend where supported, opacity, and shape masks. Applying a recipe edit creates a fresh raster while retaining masks and other clip properties. Hide/show the track or use Undo without altering original media.

This covers the fill-layer portion of GFX-14. A fill is an authored graphic above other layers, not a nondestructive adjustment routed to selected lower tracks. Targeted adjustment layers, arbitrary pattern files, additional gradient stops, and Adobe editable fill layers are not implemented here.

`node qa/test_fill_layer_browser.cjs` checks solid, gradient, checker, retained masks after project save/reopen and a recipe edit, hide/show restoration, and exact red/blue checker and untouched green background pixels in a downloaded real frame PNG.
