# PythonASCIILoyKrathongTerminal Repository Instructions

## Scope

PythonASCIILoyKrathongTerminal is a single Python 3 script, `loy_krathong.py`, that draws a river on the night of Loy Krathong in the terminal with 24-bit ANSI colour. It uses the standard library only and has no build step. Do not add third-party packages, a framework, a backend or analytics unless the project owner explicitly asks.

## Behavior contracts

- Standard library only. `termios` and `tty` are optional: without them (non-POSIX) the night plays without keyboard or mouse controls.
- The simulation (from `TAU` down to `emit_dynamic`) is a line-for-line port of the `SIM-START` ... `SIM-END` block in the three.js page (`ThreeJSASCIILoyKrathong/index.html`): same constants, same mulberry32 `Rng`, same `hash2` and `vnoise`, same step order, the same order of random draws and the same emitters, so the same seed gives the same krathongs, lanterns, fireworks and float-my-own steps in both. Keep the two in step.
- The view is `WORLD_H` = 60 units tall with y up from the bottom edge, and as wide as the terminal's shape allows; a terminal cell counts as twice as tall as it is wide. The water runs up to `WATER_TOP` = 34. Everything in `layout(W)` stands at a fraction of the width, so a resize starts the night again.
- Krathongs only ever drift away from the viewer and are removed at `KR_GONE` = 33.2; about `KR_TARGET` = 22 are kept on the water by placing new ones at the side edges (y 1.5-16) every 0.8-2.6 s. Lanterns rise from the bank every 0.4-1.2 s (about 35-50 in the sky); fireworks (peony, ring or willow) come every 5-10 s, and each burst adds a flash that lights the sky and river.
- A left click is `poke`: on the water it floats a krathong with the chosen flowers; during prepare, light and wish it is refused; in the let go stage it lets your krathong go toward the click (it still only floats away). In the wish stage, mouse press and release call `hold_wish` instead.
- Float my own: `T` starts it (and puts it down again before it is let go). Prepare: `1`-`4` flowers, `C` coin, `O` lock of hair, `Enter` next. Light: `Enter` lights it. Wish: a terminal sends no key-up, so each `Space` press or repeat calls `pulse_wish`, which counts as holding for `WISH_GRACE` = 0.7 s; the wish fills over `WISH_TIME` = 3 s and drains if the holding stops. Let go: an arrow key, `Enter` or a click calls `let_go`, which sends up a show of `LET_GO_SHOW` = 7 fireworks.
- Rendering ports the page's river shader (`above` for the sky, moon, tree line, bank and chedis; `river` below the waterline with the mirrored image, value-noise ripples and the moon column). Everything that never moves is computed once per terminal size in `Canvas`: each cell's colour, and the lotus pads (layer 1) and reeds (layer 3) stamped into cells. Each frame draws layer 0 (lights; the brightest channel wins), the layer 1 stamp, layer 2 (krathongs and smoke; replaces the cell), the layer 3 stamp, layer 4 (lanterns and fireworks; the brightest channel wins) and layer 5 (additive glow).
- The glyph comes from the brightest channel over the 17-glyph ramp ` .,:-~=+*vxo%#&W@`, the same rule as the ASCII koi pond.
- `--at T` runs the night from 0 to T seconds in 1/30 s steps and prints one plain-text frame (no escape codes) plus the status line, sized to the terminal (`COLUMNS` and `LINES` win), and exits 0. `--flower` sets the flowers on new krathongs.
- The live view needs at least 40 × 16; below that it shows "Make the terminal at least 40x16." instead of drawing.
- On every exit (`Q`, `Esc`, Ctrl+C or an error) the terminal is restored: input mode, mouse reporting off, cursor shown, alternate screen left.
- Change the look only when the project owner asks, one part at a time.

## Verification

Byte-compile the script and print snapshots before committing:

```sh
python3 -m py_compile loy_krathong.py
COLUMNS=100 LINES=34 python3 loy_krathong.py --at 20                     # exit 0: 33 rows of up to 100 characters, then "loy krathong · lotus · krathongs 22 · lanterns 44 · next fireworks in 3 s · click the river ..."
COLUMNS=100 LINES=34 python3 loy_krathong.py --flower orchid --at 20     # exit 0: the same night, "loy krathong · orchid · ..."
COLUMNS=30 LINES=10 python3 loy_krathong.py --at 1                       # exit 0: "Make the terminal at least 40x16."
```

`py_compile` writes `__pycache__/`, which Git ignores. If the simulation changes, make the same change in the three.js page and compare the two: build `make_sim(aspect, seed, flower)` here and `makeSim(aspect, seed, flower)` there for a few aspects, seeds and flowers, step both at 1/30 s with clicks on the river, a lantern, fireworks and a full float-my-own run (offerings, light, held wish, let go) on the way, and compare the krathongs, lanterns, shells and their kinds, sparks and their kinds, flashes, ripples, the ritual state, the emitted points (static and moving) and the status text: the numbers must agree to about 1e-12 and the strings exactly.

A frame must render well under 100 ms at 160 × 48. The live view, colours, keys and mouse only show in a real terminal, so ask the owner to run `python3 loy_krathong.py` and confirm. Do not use screenshots or recordings unless the project owner explicitly authorizes that exact action in the current request.

## Repository safety

- Use `SUDARSHANCHAUDHARI <sunny.sudarshan@gmail.com>` for Git operations.
- Stage files explicitly; do not use `git add .`.
- Never commit `.env*`, credentials, private keys, host-local state, or generated caches.
- This repository is **public**: the project owner approved public visibility on 2026-12-05. Everything committed here is world-readable, so never add anything that should not be.
- Do not add GitHub Actions workflows.
