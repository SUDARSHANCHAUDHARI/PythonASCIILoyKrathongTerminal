# PythonASCIILoyKrathongTerminal

**Web version:** https://loykrathong.three.sudarshantechlabs.com

![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3](https://img.shields.io/badge/python-3-blue) ![Terminal](https://img.shields.io/badge/platform-terminal-lightgrey)

> A river on the full-moon night of Loy Krathong, drawn in coloured ASCII letters right in your terminal. Krathongs with lit candles drift away on the water, paper lanterns rise into the sky and fireworks burst over the far bank. You can float your own.

PythonASCIILoyKrathongTerminal is the terminal version of the ASCII Loy Krathong. A full moon hangs over a dark river; on the far bank stand a tree line, two floodlit golden chedis and the lights of a village. Krathongs drift away from you toward the far bank, dozens of paper lanterns drift up into the sky, and fireworks burst over the bank and light the river. Click the river to float a krathong there, or press `T` to float your own: prepare it, light it, make a wish and let it go. It is a single Python file with no dependencies, for anyone who wants a festival night in a terminal window.

## Screenshots

![PythonASCIILoyKrathongTerminal screenshot 1](screenshots/screenshot-1.jpg)
![PythonASCIILoyKrathongTerminal screenshot 2](screenshots/screenshot-2.jpg)
![PythonASCIILoyKrathongTerminal screenshot 3](screenshots/screenshot-3.jpg)
![PythonASCIILoyKrathongTerminal screenshot 4](screenshots/screenshot-4.jpg)
![PythonASCIILoyKrathongTerminal screenshot 5](screenshots/screenshot-5.jpg)

## Overview

`loy_krathong.py` runs the same seeded simulation as the three.js twin, [ThreeJSASCIILoyKrathong](https://github.com/SUDARSHANCHAUDHARI/ThreeJSASCIILoyKrathong), ported line for line, so the krathongs, the lanterns and every firework come out the same in both. It paints the sky, the bank and the river with the same maths as the page's shader, one character per terminal cell, in 24-bit colour. The river does not scroll, so everything that never moves is worked out once per terminal size; each frame only adds the things that move.

## Features

- **Krathongs** on the river: about 22 at a time, in four flowers (lotus, jasmine, marigold and orchid), each with a candle and incense. They only ever drift away from you, slower and smaller with distance, and fade out near the far bank. New ones are set on the water at the left and right edges, from near you to mid-river.
- **Click the river** to float a krathong with the chosen flowers where you clicked.
- **Float my own** (`T`), in four steps shown on the status line:
  1. **Prepare**: `1`-`4` picks the flowers, `C` puts in a coin for the river spirits, `O` a lock of your hair to carry away last year's bad luck. `Enter` goes on.
  2. **Light**: `Enter` lights the candle and the incense.
  3. **Wish**: hold `Space` (or the mouse button) for 3 seconds while the wish fills. Let go early and it starts again.
  4. **Let go**: an arrow key or a click gives your krathong to the river. In any direction, even toward you, it only ever floats away. A show of seven fireworks goes up as it leaves.
- **Khom loy lanterns**: around 40 in the sky, each an orange paper body with a bright flame at the bottom and a glow, drifting up and sideways, smaller as they rise, wavering in the river below. `L` sends a big one up from near you.
- **Fireworks** burst over the far bank every 5 to 10 seconds as peonies, rings and gold willows with drooping trails, lighting the river and reflected in it; `F` sends up three now.
- A full moon with its reflection, twinkling stars, two floodlit golden chedis with terraces, rings, a bell and a thin spire, a tree line, twinkling village lights, a wide path of moonlight, lotus pads and reeds with cattails at the near corners.
- A status line such as `loy krathong · lotus · krathongs 22 · lanterns 40 · next fireworks in 8 s`, with a hint for the keys that work right now.
- Follows the terminal size and starts the night again on resize, down to a 40 × 16 minimum.
- A snapshot mode (`--at`) that prints one plain-text frame and exits, with the size settable through `COLUMNS` and `LINES`.

## Usage

```sh
git clone https://github.com/SUDARSHANCHAUDHARI/PythonASCIILoyKrathongTerminal.git
cd PythonASCIILoyKrathongTerminal
python3 loy_krathong.py
```

The river fills the terminal and follows it when you resize the window. Shrink the terminal font (`Cmd -`) for a more detailed river. Quit with `Q`, `Esc` or `Ctrl-C`; the terminal is restored on the way out.

## Keys

- Mouse click: float a krathong where you click (while floating your own: hold to wish, click to let it go)
- `1`-`4` lotus, jasmine, marigold, orchid
- `T` float my own (again to put it down)
- `C` coin, `O` lock of hair, `Enter` next step, hold `Space` to wish, arrow keys to let it go
- `L` lantern
- `F` fireworks
- `Space` pause and resume
- `R` restart the night
- `Q` or `Esc` quit

## Options

- `--flower {lotus,jasmine,marigold,orchid}`: the flowers on new krathongs (default `lotus`).
- `--at T` prints one plain-text frame (no colour codes) at `T` seconds and exits. Handy for a quick look or a test:

  ```sh
  python3 loy_krathong.py --at 20
  python3 loy_krathong.py --flower orchid --at 20
  ```

- The frame size follows the terminal. Set `COLUMNS` and `LINES` to pick a size, for example `COLUMNS=100 LINES=34 python3 loy_krathong.py --at 20`. The smallest size is 40 × 16.

## Requirements

- Python 3, standard library only. Nothing to install.
- A terminal with truecolor (24-bit) support, such as iTerm2, Kitty, WezTerm or Windows Terminal.
- The keys and the mouse need a POSIX terminal (macOS or Linux). Elsewhere the night plays without controls.

## How It Works

- **Simulation.** `make_sim`, `step_sim` and `poke` are a line-for-line port of the three.js page's simulation: the same mulberry32 generator, integer hash and value noise, the same constants, the same order of steps and random draws, and the same drawing code. The view is 60 units tall, with the water up to 34; a terminal cell is treated as twice as tall as it is wide.
- **Static cells.** For each terminal size, `Canvas` works out once what the page's shader paints in every cell: the sky, moon, tree line, bank and chedis, and below the waterline their mirror image broken up by value-noise ripples, with a column of moonlight. The lotus pads and reeds are stamped into their cells once too.
- **Each frame.** `render()` draws the stars, village lights, glints and ripples (the brightest colour wins), the pads, the krathongs and incense smoke, the reeds, the lanterns and fireworks, and the soft glow of candles and lanterns. Each cell's letter is picked by its brightest channel from ` .,:-~=+*vxo%#&W@`. At 160 × 47 a frame takes about 12 ms, even during a fireworks show.
- **Holding a key.** A terminal sends no key-up, only repeats, so each `Space` press counts as holding for 0.7 seconds; keep it held and the repeats keep the wish filling. The mouse sends press and release, so it works like the page.
- **Timings.** A new krathong every 0.8 to 2.6 seconds while fewer than 22 are on the water; a lantern from the bank every 0.4 to 1.2 seconds; fireworks every 5 to 10 seconds, and a show of seven when you let your own krathong go. A willow's sparks last up to 4.4 seconds.

## Tech Stack

- **Language**: Python 3, standard library only — no `pip install`, no `requirements.txt`
- **Rendering**: 24-bit ANSI escape codes, one character per terminal cell, chosen by brightness from ` .,:-~=+*vxo%#&W@`
- **Input**: `termios` and `tty` for cbreak-mode keys and SGR mouse reports, both optional — without them (Windows) the night plays without controls
- **Maths**: hash, value noise, river shading and drawing ported from the three.js twin's simulation and shader
- **Build**: none

## License

MIT © 2026 Sudarshan Kishor Chaudhari (SudarshanTechLabs) — see [LICENSE](LICENSE).

---

## About

I'm Sudarshan Kishor Chaudhari, a Senior Quality Engineer, Test Automation specialist, and AI systems builder based in Bangkok, Thailand.

I have 13+ years of experience in software quality engineering, working across SaaS, fintech, gaming, web, mobile, cloud, and digital signage platforms. My background combines hands-on test automation with QA leadership, test strategy, CI/CD, release quality, production investigation, and cross-platform validation.

Alongside my professional QA career, I run [SudarshanTechLabs](https://sudarshantechlabs.com/), my independent engineering and product lab where I design, build, test, and ship software across Android, web, AI, cybersecurity, developer tooling, and cross-platform applications.

### What I work on

- ⚙️ **Quality Engineering & Test Automation** — Playwright, Selenium, Cypress, Appium, API testing, automation frameworks, end-to-end testing, CI/CD, release gates, GitHub Actions, risk-based testing, and production validation
- 🤖 **AI Systems & Automation** — AI agents, multi-agent orchestration, MCP servers, AI-assisted QA, prompt tooling, developer workflows, automation systems, and Claude Code plugins
- 📱 **Mobile & Cross-Platform Applications** — Android applications built with Kotlin and Jetpack Compose, Google Play releases, automated build and publishing pipelines, and cross-platform development spanning iOS, web, Windows, and macOS
- 🌐 **Web Applications & Platforms** — Full-stack applications using Next.js, TypeScript, Firebase, Cloudflare, REST APIs, and modern web infrastructure
- 🛠️ **Developer Tooling & CLI Engineering** — Rust, Python, TypeScript, CLI utilities, multi-repository tooling, build automation, release tooling, and engineering productivity systems
- 🛡️ **Cybersecurity & Observability** — Threat detection, log analysis, security auditing, vulnerability assessment, monitoring, and security-focused developer tools
- 📺 **Digital Signage & Device Platforms** — Content validation, playback testing, device compatibility, production investigation, monitoring, and QA across diverse hardware and operating-system environments

My work sits at the intersection of quality engineering, automation, AI, and software development. I approach products with a QA mindset from the beginning: understanding failure modes, designing for testability, automating repetitive work, and building release confidence into the engineering process.

Through SudarshanTechLabs, I also build products and tools from idea to production, covering architecture, development, testing, CI/CD, release automation, monitoring, and ongoing maintenance.

🌐 [sudarshantechlabs.com](https://sudarshantechlabs.com/) · 💼 [LinkedIn](https://linkedin.com/in/sudarshan-chaudhari) · 🐙 [GitHub](https://github.com/SUDARSHANCHAUDHARI) · ✉️ [sunny.sudarshan@gmail.com](mailto:sunny.sudarshan@gmail.com)
