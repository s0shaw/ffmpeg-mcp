# Turning horizontal video into Shorts, Reels or TikTok

## Pick
- 1-3 strongest moments, total 15-60 s.
- The first 1-2 s must already show the payoff or a question; cut setup and intros.

## Frame
- `smart`: people, one subject, or one area of activity that moves around. It aims at faces first.
  Read its warnings: shots where people don't fit, or where it fell back to following motion, need a look.
- `crop` with `focus_x`: you know where the subject is and it stays there.
- `blur`: the whole width matters (UI, wide shots, gameplay overview, subtitles or lyrics burned in across the frame).
  `blur_zoom` 1.2-1.4 makes the picture bigger; the export warns if that trims burned-in text.
- Check with a `contact_sheet` of the output; faces and text must not be cut at the edge.

## Text
- Hook text in the first 3 s, position `top` or `center`, size 0.07-0.09. Pass it as `export`'s `text` so it is
  drawn on the final frame: no extra encode, and the crop cannot cut it.
- Platform buttons and captions cover the bottom fifth and the right edge: keep text out of them.

## Export
`shorts`, `reels` or `tiktok` preset. Reels caps at 30 fps; Shorts allows up to 180 s.
