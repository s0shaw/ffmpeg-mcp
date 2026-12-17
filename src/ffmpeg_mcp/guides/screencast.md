# Screen recordings, tutorials and demos

Software walkthroughs, dev and VR/simulator captures, slides with a cursor.

## Find the content
- `motion_analysis`: camera is usually static; `objects_pct` is the cursor, typing and UI changes.
  VR or 3D captures show camera moves when the user turns their head.
- `motion_sheet` diff shows the cursor path and which panel changed. Static panels stay dark.
- `contact_sheet` zoomed into 5-10 s ranges to read the UI text.

## Tighten
- Dead time over 1.5 s (`still` ranges, or static camera with `objects_pct` < 3): cut it, leave 0.3 s before and after.
- Typing, scrolling, waiting for a progress bar: speed 2-4x instead of cutting, so the viewer keeps context.
- Loading screens and repeated mistakes: cut.
- Aim for a result 1.5-3x shorter than the raw recording.

## Make it readable
- Small UI on a large screen: `crop` to the active region (where the diff sheet lights up) for detail parts.
- Label steps with `add_text`, position `top`, size 0.05-0.07, 2-4 s each: "1. Open settings".
- Vertical export: `smart` framing follows the cursor and changes; check that text is not cut off,
  otherwise use `blur` framing which keeps the whole screen.
