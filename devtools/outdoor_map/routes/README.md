# Test 01 · Mondstadt to Thousand Winds Temple

[The numeric trace](mondstadt_thousand_winds.json) follows the owner's red line on an
881 × 491 map. The 52 points are approximate picture pixels, with x increasing right
and y increasing down. Checkpoints A–H are zero-based point indices. A is the first
red point east of the bridge, a little east of the blue arrow. H is the red tip
on the approach to the temple. The switchback goes through F and G before H.

**Scale 1.0 is a placeholder for inspecting the drawing.** The picture alone
cannot tell us how far these points are apart on the minimap. Keep this file
as the original trace. Calibrate a private copy before using it with a recorded
walk. The line has not been verified to be walkable.

## Measure the scale offline

1. Use a clean copy of the same map at the original zoom and a saved north-up
   minimap at fixed zoom. Measure in the **192 × 192 calibrated crop** used by
   the mapper, or in raw positions from the same saved explorer map. Display
   pixels in a resized screenshot or the rendered mosaic have a different scale.
2. Pick two distinct static features visible on both maps, such as a junction
   and a bridge end. Use the same physical points, well apart. For each map
   measure their straight-line separation with `hypot(x2 - x1, y2 - y1)`.
   Never subtract positions from two different player-centred crops.
3. Set `scale = minimap separation / original picture separation`. For example,
   if a pair spans 80 picture pixels and 120 minimap pixels, the ratio is 1.5.
   Those numbers are illustrative. Repeat on several pairs, take the median,
   and check another landmark away from the first line. If direction or scale
   disagrees, check north, zoom, crop size and tracking before accepting it.
4. Keep `frame` set to `"start"`. With position A known in the recording, the
   predicted position of point P is `A + scale * (P - points[0])` on each axis.
   Verify the bends and endpoint against a separate recorded walk. A different
   zoom requires recalibration. Only use `"map"` with points already expressed in
   the explorer's saved coordinates and scale 1.

The [practice rule](../checks/ROUTE_WALK.md) is separate. Its worlds generate
their own lines and do not validate this trace or its scale.
