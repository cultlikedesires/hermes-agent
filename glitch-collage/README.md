# GLITCH-COLLAGE — "THE GAME / SYSTEM DECAY"

An **original** animated glitch-collage loop, generated entirely from code.

This was made in the spirit/technique of the dystopian digital-collage &
datamosh tradition, but **nothing here is traced, sampled, or copied** from any
specific artwork. Every element is procedurally drawn and every "glitch" is a
real post-processing pass, not a filter over someone else's image.

![poster](out/poster.png)

## What's in the frame

| element | how it's made |
|---|---|
| Cracked stone monolith | polygon prism (front / side / cap planes) + diagonal stone gradient through a mask, hand-seeded cracks, chips, rim-light, rust/moss streaks, pulsing cyan halo |
| Neon line-face panel | vector face (oval, eyes, brow, nose, mouth, third-eye) drawn in cyan/magenta/acid, double Gaussian **bloom**, periodic power-brownout flicker |
| Datamosh slab | low-res palette blocks upscaled nearest-neighbour, per-frame I-frame-style horizontal **smears**, seamless vertical scroll, internal scanlines |
| Perspective checkerboard | true ground-plane projection (`z ∝ 1/(y−horizon)`), depth fog, edge fade, scrolls 2 cells per loop so it tiles |
| Paint drips | tapered trails with travelling specular beads that loop |
| Decay roses | layered radial petals (dark→bright) with stem + leaf |
| Floating typography | display glyphs on closed Lissajous paths, chromatic ghosting; scrolling monospace HUD; spray-paint tally |

## Glitch post-passes (applied every frame)

`block-displacement` · `pixel-sorting` (row + column, phase-gated) ·
`RGB channel split` · `scanlines + rolling scan-band` · `cycled film grain` ·
`vignette` · `contrast + saturation grade`

## Seamless loop

Every animated quantity is a **periodic function of the phase `t ∈ [0,1)`**
(sines, modulo-wrapped scrolls, `np.roll` over a full period), so frame `0`
follows frame `N−1` with no visible seam.

## Run it

```bash
pip install numpy Pillow imageio
python generate.py                       # -> out/glitch_collage.gif + .webp + poster.png
python generate.py --poster 0.25         # single still at phase t
python generate.py --size 800 --frames 60 --fps 24 --gif-size 600
```

Fonts are loaded from `/mnt/skills/examples/canvas-design/canvas-fonts`
(open-licensed). Output is deterministic (fixed seed) — same input, same loop.

## Output

- `out/glitch_collage.gif` — 480×480, 48 frames, 20 fps
- `out/glitch_collage.webp` — 600×600, same loop, smaller file
- `out/poster.png` — single still
