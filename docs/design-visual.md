# Visual identity: the sketchbook

Status: in the code on the `redesign` branch (2026-11-30). Source: the owner's brief,
`docs/design/brief-sketchbook.png`.

## Direction

A page of a sketchbook: cream paper, warm ink, one orange, and a drawn crew (a bunny
with ear protectors, a frog, a chick and a cat with goggles, all with toy blasters)
shooting at orange targets. The crew is the one loud thing; cards, stats and tabs
stay quiet: white cards with a thin warm line, no gradients, no heavy shadows.

| Token | Value | Use |
|---|---|---|
| `--bg` | `#fdfaf7` | paper; the art's own cream, so the cut-outs have no seam |
| `--panel` | `#ffffff` | cards |
| `--sunk` | `#f7f2eb` | fields, wells |
| `--line` / `--line-strong` | `#eae2d7` / `#d9cdbd` | borders, grid |
| `--text` | `#221c16` | ink |
| `--muted` | `#6f655a` | secondary text |
| `--accent` / `--accent-deep` | `#f26b1d` / `#d9560c` | the brief's orange; hover |
| `--ok` | `#5f8f2a` | the frog's green, as text |

Type: **DM Serif Display** for headings (the italic orange second line of the hero is
the brief's own treatment), **DM Sans** for text, **Caveat** for the hand-written
"Aim higher!" at the foot (text, so it translates).

## The art

The illustrations are cut out of the brief itself, not redrawn:
`web/scripts/cut-art.py` crops the hero scene, the three card pets, the doodles and the
star mark into transparent PNGs in `web/public/art/`. Only the paper connected to a
crop's border becomes transparent (the white fur inside the outlines stays opaque),
and 1–2 px gaps in the pencil outline are sealed first.

```powershell
backend\.venv\Scripts\python.exe web\scripts\cut-art.py docs\design\brief-sketchbook.png web\public\art
```

## Where the crew appears

- Home: the hero scene; the bunny (coach), the frog (drills from your matches) and the
  cat (KovaaK's maps) on the three feature cards; the doodles at the foot.
- The coach's read: the bunny next to the title.
- The progress card's empty state: the cat face.
