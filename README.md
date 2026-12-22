# 🎣 Metin2 MultiTool

A visual automation suite for several Metin2 mini-games, all in one window. It
fishes, solves the jigsaw puzzle, plays the Duel of the Seers card event, runs
the Energiesplitter errands at the NPCs, and sorts your inventory — and it can
drive up to four game clients at once.

It works the way a person does: it looks at the screen, decides, and moves the
real mouse. Nothing is injected into the game, no memory is read, no files are
patched. That is also the honest limit of the approach — while it runs, the
computer is busy.

> ⚠️ **Disclaimer.** For educational purposes only. Automating gameplay
> typically violates the game's Terms of Service and may get your account
> banned. Use at your own risk. See [`LICENSE.txt`](LICENSE.txt).

---

## 🚀 How to launch the bot

You need **Windows (64-bit)** and Metin2. There is no ready-made download in
this repository: you build the program once, and after that it is a normal
double-click.

### Step 1 — Install Python (once)

1. Download **Python 3.13 (64-bit)** from [python.org](https://www.python.org/downloads/windows/).
   3.11 and 3.12 work too; other versions are not supported.
2. In the installer, tick **"Add python.exe to PATH"**, then click _Install Now_.

### Step 2 — Get the code

On this page click **Code → Download ZIP** and extract it into a normal folder,
for example `C:\Metin2Bot`. Do not run it from inside the ZIP.

Or with git:

```bat
git clone https://github.com/Byxsad2s/Metin2-Automated-Fishing.git
```

### Step 3 — Build the program (once)

1. Open the folder and double-click **`build.bat`**.
2. Wait until the window says **`FERTIG`** (German for "done"). It installs
   everything it needs by itself, so the first run takes a while.
3. Your bot is now here: **`dist_onefile\Metin2MultiTool.exe`**

If the build succeeds but the file is missing, your virus scanner has probably
quarantined it. See [Why does Defender flag it?](#-why-does-defender-flag-it)

### Step 4 — Set up Windows and the game

| Setting            | Must be                                                        |
| ------------------ | -------------------------------------------------------------- |
| Windows scaling    | **100 %** (_Settings → System → Display → Scale_)              |
| Game resolution    | **800×600, windowed**: not fullscreen, not maximised or resized |
| Game window        | fully visible, not minimised, nothing in front of it            |
| Hotkey `1`         | fishing skill (cast)                                           |
| Hotkey `2`         | bait                                                           |
| Character          | fishing rod equipped, standing at the water                    |

**The scaling matters most.** At 125 % or 150 % Windows stretches the game
window without telling the tool, so every click lands too far up and left. No
calibration can fix that.

### Step 5 — Start it

1. Start Metin2 and log in to your character.
2. Double-click **`dist_onefile\Metin2MultiTool.exe`** and confirm the
   administrator prompt with **Yes**.
3. Choose what to run:
   - **Fishing:** stand at the water, select _Fishing_, press **START**.
   - **Puzzle:** open the fish puzzle in the game first, select _Puzzle_, press
     **START**. Do not move the puzzle window while it runs.
4. Keep your hands off the mouse: the bot uses your real cursor.

**To stop:** press **`F6`** or click **STOP**. Settings can only be changed
while the bot is stopped.

### It does not work?

| Problem                                | Fix                                                                    |
| -------------------------------------- | ---------------------------------------------------------------------- |
| Clicks land in the wrong place         | Windows scaling is not 100 %, or the game is not 800×600                |
| Nothing happens in the game            | Run it as administrator and check hotkeys `1` and `2`                   |
| Game window is not found               | The window title must be `METIN2`; change it in `constants.py`, rebuild |
| `build.bat` reports an error (`FEHLER`) | Wrong Python version, or "Add to PATH" was not ticked in step 1        |

More detail: [When something does not work](#-when-something-does-not-work).

---

## ✨ What it does

**Fishing** — re-baits, casts, plays the catch mini-game. A round ends as soon
as the catch is actually done, not after a fixed wait (`end_debounce_s` /
`no_bite_wait_s`). Adjustable delays,
optional stop-after-X-minutes, optional mount cancel, optional bait refill from
the inventory, and an optional whitelist that aborts the mini-game for fish you
have marked as unwanted.

**Jigsaw puzzle** — reads the board, picks a placement, confirms, repeats, and
collects the reward. The timing between actions is randomised (tick jitter,
occasional micro-pauses, an optional session limit) — all of it configurable,
all of it switchable off. Two solvers: the original greedy one with an opening book,
or an AI-optimised strategy computed by exact MDP value iteration. Three ways to
locate the board: the fixed 800×600 position, an image search, or a one-time
manual calibration.

**Duel of the Seers** — plays the card event in a loop: start from the event
list, play the round, collect the reward, start again.

**Energiesplitter** — buys hammer stacks or processes daggers at the NPCs, with
a speed profile and a plausibility stop.

**Inventory** — scans all four pages, recognises items, and acts on the three
states you assign: keep, grill at a campfire, or throw away.

**Multiclient** — one to four clients in parallel, each in its own mode. To bind
a client to a window, press "Mark window" and click the real game window; a
short flash confirms which one was taken. The single physical mouse is shared
through a lease broker so two clients never move it at once. _(**Does not work on Windows yet:** the
connection between the processes only works on Linux so far. Use one client.)_

**The interface** — one window, one big START/STOP button, a live log, and every
setting persisted. Two colour worlds: light (default) and the earlier dark one,
switched with `ui.theme` in `config.json`.

Full version history: [`CHANGELOG.md`](CHANGELOG.md).

---

## 🛠️ For developers

Run it from source without building (in a terminal opened **as administrator**,
inside the project folder):

```bat
py -m pip install -r requirements.txt
py hack.py
```

Run the tests headless (no game, no display needed):

```bat
py -m pytest tests
```

Use **pytest**, not `unittest discover`. `tests/conftest.py` stubs the
Windows-only input modules and switches the telemetry off — and it is only
loaded by pytest. Run the suite the other way and the tests that build a real
app window will submit to the live leaderboard.

---

## 🔎 When something does not work

The tool writes two things you can look at, both next to the log file in
`%APPDATA%\Metin2MultiTool\`:

| File                      | What it tells you                                        |
| ------------------------- | -------------------------------------------------------- |
| `puzzle_debug.log`        | every step, every measured value, every decision          |
| `puzzle_start_frame.png`  | what the tool actually captured from the game window      |
| `puzzle_start_board.png`  | the crop it believes is the board                         |

Those two images answer the question that used to take hours of guessing: does
the tool see what you see? A capture that is larger than the game's own picture,
with black margins, means the display scaling above is not at 100 %.

Two quick checks inside the app: switching board detection to _Default_ shows a
five-second overlay with the 24 sample points, so you can see whether they sit
in the cells before anything is clicked. And the live log shows the same lines
as the log file while it runs.

---

## 🦠 Why does Defender flag it?

Freshly built, unsigned PyInstaller executables often trigger generic heuristic
false positives such as `Wacatac`. This build is hardened against that (no UPX,
real PE metadata), but only a code-signing certificate removes it for certain.
You can verify a build on [VirusTotal](https://www.virustotal.com) and report a
false positive to Microsoft. Some virus scanners also delete the freshly built
`.exe` straight out of `dist_onefile` — if the build reports success but the
file is missing, look in the scanner's quarantine.

---

## 📁 Project layout

```
fishingbot.py       fishing core                interface/       CustomTkinter UI
puzzle.py           puzzle core                 inventory/       item recognition
trained_solver.py   AI puzzle solver (MDP)      energiesplitter/ NPC errands
detection.py        finds the board             seher/           card event
scale_match.py      scale-tolerant matching     telemetry/       anonymous counters
human_mouse.py      optional mouse paths        tests/           headless test suite
pacing.py           randomised action timing
geometry.py         board coordinates           images/          template images
stats.py            persistent counters         version.py       single version source
```

---

## 📊 Anonymous usage stats & leaderboard

The app includes a small, always-on **anonymous** usage counter that powers an
online leaderboard.

- **What is collected:** a random per-install id (a `uuid4` generated once and
  stored locally — _not_ a device fingerprint), a few counters (catches, solved
  puzzles, attempts per puzzle, fishing and puzzle runtime) and the app version.
  **No personal data.**
- **Everyone appears anonymously** under a generated name derived from that
  random id (same id → same name, e.g. `BraveTuna#4711`).
- **Opting in = your chosen name.** Typing a name during onboarding or in
  _Settings → Ranking_ only **reveals** that name on the board. Clearing it
  returns you to the anonymous one. It is the only potentially identifying
  datum, and it is strictly optional.
- **No raw IP is stored** — only a salted hash, which is then discarded.
- **Moderation:** an install id can be blocked from the board and a chosen name
  hidden. Neither is a durable person-ban — the random id is rotatable by
  editing this open-source client, so it is mass-protection only.
- **Removal:** ask via the project page to be erased by install id or by name.

---

## 🙏 Origin & credits

Maintained and developed by **noecluez**.

This is **not** a from-scratch project. It is a reworked and heavily extended
version of the open-source **[Metin2FishBot](https://github.com/vncsms/Metin2FishBot)**
by **vncsms** and contributors (among them **OmerFI**), which in turn builds on
**learncodebygaming / opencv_tutorials** for the window capture. Nothing was
removed from the original — the inherited behaviour is still there and is still
the default. A file-level breakdown of what was taken over and what is new is
in [`NOTICE`](NOTICE).

Large parts of the 1.6.x work — the scale-tolerant matching, the human-like
mouse movement, the interface redesign and much of the test suite — were written
together with **Claude** (Anthropic).

## 📄 License

The original project ships **without a license**, so rights to the inherited
parts remain with their original authors (see [`NOTICE`](NOTICE)). New and
reworked parts are © **Musketier Software**. Provided **as-is**, without
warranty. See [`LICENSE.txt`](LICENSE.txt).
