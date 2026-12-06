# AI usage rings: design spec (matches ai-usage-widget-preview.html, 1x, Pillow at S=3 then downscale)

## Disc
- DISC = 240 px, solid black (0,0,0) circle, nothing else behind it (window key colour outside).
- Ring width W = 15, pitch STEP = 17 (2 px gap). Centre-line radius of ring i (0 = cc outermost): 109.5 - 17*i
  -> 109.5, 92.5, 75.5, 58.5, 41.5, 24.5. Outer edge 117, 3 px from disc edge. Centre hole radius 17 stays empty black.
- Order outer to inner: cc, cc2, gpt, gpt2, agy, agy2. Fill runs clockwise from 12 o'clock.

## Ring colours (RGB). Track = full circle, width W, colour "track" (base x 0.24, hue-true, no brown).
| ring | fill start (12 o'clock) | fill end (tip) | track |
|---|---|---|---|
| cc   | 255,45,85   | 255,110,150 | 61,11,20 |
| cc2  | 255,140,175 | 255,190,210 | 61,34,42 |
| gpt  | 14,140,100  | 60,200,140  | 3,34,24 |
| gpt2 | 105,215,150 | 170,240,200 | 25,52,36 |
| agy  | 45,125,255  | 90,170,255  | 11,30,61 |
| agy2 | 110,185,255 | 170,220,255 | 26,44,61 |

## Fill drawing
- Colour changes along the arc: for each 1 degree d in [0, used*3.6), draw an arc segment d..d+1.6 deg (overlap hides seams),
  butt ends, colour = lerp(start, end, (d+0.5)/total_deg). Start is FLAT (butt) at 12 o'clock, no cap, no dot.
- At the fill end only: filled circle, diameter W (radius 7.5) centred on the ring centre-line at the end angle, colour = fill end.
- 0 percent: draw no fill and no end cap (track only).

## Labels (short name on its ring)
- Font Segoe UI Semibold (seguisb.ttf), 10 px (30 px at S=3), drawn per character ALONG the ring centre-line, clockwise,
  each glyph rotated by its angle. Straight text does not fit the inner rings (curvature), so do not draw it flat.
- Start 5 px of arc after 12 o'clock; advance by each glyph's width; glyph centre angle = arc_len / ring_radius.
  Baseline: glyph vertical centre on the centre-line (offset down 3.5 px in glyph space).
- Colour rule: if fill arc length >= 5 + text width + 8 + 7.5 px, text is dark (10,10,14) on the fill (contrast >= 4.9 on every start colour).
  Otherwise (short or zero fill, e.g. agy and agy2 at 0%) text uses the ring's fill-end colour on the dark track (contrast >= 7).
- Pillow: render each glyph on a small transparent RGBA image, rotate by -angle (expand=True, BICUBIC), paste centred on the point.

## Panel (open state)
- Same height as disc (240), width PANEL_W = 260, 8 px gap right of the disc, rounded rectangle radius 16,
  fill 24,24,27, 1 px outline 52,52,56 (draw outline as slightly larger rounded rect first).
- Padding: left 12, right 14, top 8. Six rows, each 33 px high, 1 px divider (44,44,48) at the bottom of rows 1-5.
- Per row, vertically centred:
  - colour pill: 4 x 22 px, radius 2, ring fill-start colour, x = 12, then 9 px gap.
  - name: Segoe UI Semibold 12 px, white (255,255,255).
  - sub line (3 px under name): Segoe UI 10 px, colour 160,160,166, text "5h N% · resets <Day D Mon h:mm am/pm>";
    gpt2 has no 5h, so only "resets ...". Never wrap (longest string fits in about 165 px).
  - weekly percent: Segoe UI Semibold 16 px, right-aligned at panel right - 14, colour = ring fill-end colour.
- Footer "Updated 9:23 am": Segoe UI 9 px, colour 130,130,136, x = panel left + 12, bottom edge 8 px above panel bottom.

## Behaviour carried over
- Click toggles panel, drag moves, 30 min refresh, no refresh UI on the ring.
- Dropped from the previous version: red dot for >= 90 percent (the user said no dot at the ring start). Ring colour alone shows high use; the
  cc ring is full-bright to the tip. If an alert is wanted later, tint the panel percent for that row, not the ring.

# Taskbar strip (Windows 11 dark taskbar, 48 px high, bg about 28,28,28)
- Strip window: borderless, topmost, height 40 (4 px above and below inside the 48 px bar), docked 8 px left of the tray chevron
  (find the tray left edge via Shell_TrayWnd/TrayNotifyWnd; re-dock on resolution or DPI change). Window bg = taskbar colour 28,28,28 (key colour not needed).
- Hover: rounded rect radius 6, white at 6% (blend onto 28,28,28 -> 40,40,40); open state 10% (-> 46,46,46). Draw into the same image, 6 px padding left/right.
- All three options use weekly % only, colours from the ring table above. Draw at S=4 supersample, then LANCZOS down.
- Only option kept: C, segmented bars (user's pick). Two columns of 3 rows, row height 13, column gap 12, strip padding 6 left/right.
  Column 1 = cc, gpt, agy; column 2 = cc2, gpt2, agy2 (a provider per row, primary account left).
- Cell (88 + 8 = 97 px wide): name Segoe UI Semibold 9 px (225,225,230) in a 26 px box; 4 px gap; bar of 10 segments, each 3 x 5 px with a 1 px gap
  (39 px total, vertically centred in the 13 px row); 4 px gap; percent Segoe UI Semibold 9 px, right-aligned in 24 px, same colour as the name.
- Segments lit = round(weekly% / 10) (97 -> 10, 82 -> 8, 27 and 26 -> 3, 0 -> 0). Lit colour = lerp(fill start, fill end, k/(lit-1)) for segment k
  (one lit segment uses fill start). Unlit colour = fill start * 0.32 + (22,22,22) per channel (the ring track colour is too dark on the 28,28,28 bar).
- Total strip width = 6 + 97 + 12 + 97 + 6 = 218 px, height 40. Draw at S=4, LANCZOS down. Bar segments are plain rectangles (no rounding).
- Checked at 1x and 3x in Chromium: readable, 9 px text is the floor; at 125% DPI scale all numbers by 1.25 and re-render (do not stretch the bitmap).

# Roll-out (click the strip)
- Card: 520 x 264, fill 30,30,33, 1 px outline 58,58,62, radius 16 (Pillow rounded_rectangle). Disc (240) at card (12,12), unchanged.
  Details list at card x 264, y 14, width 244: six rows of 33 px, divider 48,48,52, pill/name/sub/percent exactly as the panel spec above
  (percent box 46 px wide). Footer "Updated h:mm am" at x 264, bottom 10 px (Segoe UI 9 px, 130,130,136).
- Position: card right edge 12 px left of the screen's right edge (work-area right), card bottom edge 8 px above the taskbar top. Final y = taskbar_top - 8 - 264.
- Open animation: 6 steps, 30 ms apart (180 ms total), ease-out cubic e = 1-(1-i/6)^3. At step i: window y = final_y + round((1-e)*20),
  -alpha = 0.98*e. Table (i=0..6): y offset 20,12,6,3,1,0,0 and alpha 0,0.41,0.69,0.86,0.94,0.98,0.98. Create the window at step 0 with alpha 0, then set geometry
  and attributes('-alpha') each step via root.after. Render the card image once and keep it.
- Close: same table in reverse, 20 ms per step (120 ms), then withdraw. The strip shows its open (10%) highlight while the card is up.
- Closing triggers: click the strip again, click outside the card (bind FocusOut on the card, or a 100 ms poll of GetForegroundWindow), or Esc.
- Opening and closing never block the Tk loop: schedule steps with after(), do not sleep.
