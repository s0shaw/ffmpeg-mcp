# Editing workflow

Applies to every video type. You cannot watch video; these tools are your eyes.

## 1. Understand
1. `workspace_create` with the video path, then `probe`.
2. `motion_analysis` on the whole video: cuts, camera moves, how much moves on its own (`objects_pct`),
   screen-fixed overlays. Treat it as the map.
3. `contact_sheet` of the whole video, then zoom in: a contact sheet of a 5-10 s range shows detail.
4. `motion_sheet` where you need to know what moves and where (the default `stable` mode takes camera motion out).
5. `scenes` when the video has cuts.
6. `audio_analysis` when there is sound: silences, quiet points and accents. `waveform` to see it.

## 2. Plan
Write the plan before rendering: an ordered list of segments with start, end, speed and the reason for each.
Say what the viewer should get from the edit and how long it should be.

## 3. Edit
- `cut` renders the whole plan in one pass. Avoid chains of re-encodes.
- `add_text` for titles and labels, `crop` for a fixed reframe.

## 4. Verify
- `contact_sheet` and `motion_analysis` on the output (`path="output/..."`).
- Look for flash frames at joins, cuts that land mid-action, text over important content, wrong durations.
- Fix the plan and render again from the source rather than editing the output.

## 5. Export
`export` with the platform preset. Read the warnings and check one contact sheet of the result.

## Rules of thumb
- Cut on action boundaries: the start or end of a movement, not the middle of it.
- Keep segments at least 0.7 s unless you are building a fast rhythmic montage.
- Stay at least 0.1 s away from a detected cut when trimming, or a frame of the neighbouring shot slips in.
- Dead time (`still` ranges, or camera static and `objects_pct` near 0) is the first thing to remove or speed up.
- A `still` range right before the end or a cut is often a frozen or broken frame: trim it off.
- Speed up 2-4x for necessary but slow parts; above 8x reads as a skip, so cut instead.
- Avoid cutting during a camera move; let the move finish or start the segment after it.
- With speech, put segment edges on `silences` or `quiet_points`, never mid-word.
- With music, try cuts on or just after an `accents` time near where you want them; a segment that ends mid-phrase sounds chopped.
