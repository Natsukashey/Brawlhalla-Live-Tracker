# Brawlhalla Live Tracker

A free Windows desktop app that tracks your Brawlhalla matches automatically. It reads the replays the game saves, so it works in the background while you play. No account login, no mods, and no changes to the game.

**Languages:** English (default) and German – switch any time in ⚙ Settings → 🌐 Language.

---

## Features

### Automatic match tracking
- Detects every new match from your `BrawlhallaReplays` folder while you play.
- Saves the result, mode (Ranked, Unranked, Custom), legend, opponent, map and match length.
- **Import old matches:** on first start the tracker offers to import the replays that are already on your PC – or do it any time under ⚙ Settings → Import old matches.
- **Multiple profiles:** track several accounts separately, with optional automatic account switching.
- **Unclear games / correction:** matches the tracker can't assign clearly are collected so you can fix them by hand.

### Stats
- **Elo and rank:** current and peak Elo, rank crest, global and regional rank (via the official Brawlhalla API, with Corehalla as a fallback).
- **Win rate and streaks** for today, the current session and all time.
- **Account stats** split into All, Ranked, Unranked and Custom, with charts (wins vs. losses per day, week or month).
- **Legend stats:** matches, win rate and the exact stance you played each legend with.
- **Weapon stats:** matches and win rate per weapon from your replays, plus hold time, damage and KOs from the API.
- **Account level and clan:** your level, your clan, clan rank (Leader, Officer, Member, Recruit) and clan XP.

### Player search
- Search any player by name or Brawlhalla ID and see their profile, Elo, legends, weapons and clan.
- If the official API doesn't know a player, the tracker falls back to Corehalla.
- Shows your personal record against that player from your own matches, with a link to their Corehalla profile.

### Designs and layout
- **Preinstalled designs** with background images, ready to use.
- **Custom themes:** your own colors, backgrounds and outlines, saved as presets.
- Blur and window effects with a GPU-friendly setting.
- Modern layout, or switch back to the classic layout.

### OBS stream overlay
- A local browser source for OBS: win/loss record and Elo, the weapon you're using this session and your top 3 weapons.
- Rotating view or fixed lines, plus a separate weapons-only source (`?view=weapons`).
- Runs only on your PC (localhost) – nothing is uploaded.

### Data and tools
- **Import / export:** CSV export, JSON backup and restore.
- **Custom mappings:** your own assignments for skins, stances and colors.
- **Test latest replay:** an instant check of your newest replay, for troubleshooting.
- **Patch notes** inside the app.
- **Update check:** on start the tracker checks GitHub for a newer release and shows a short notice with a download link (can be turned off in the settings).

---

## Installation (Windows)

### Option A – Ready-made EXE (recommended)
1. Download `BrawlhallaLiveTracker_vX.XX_GitHub_Windows.zip` from **Releases**.
2. Right-click the ZIP → **Extract All…** (don't start it from inside the ZIP).
3. Double-click **`BrawlhallaLiveTracker.exe`** (keep the `_internal` folder next to it).
4. Create your profile with your Brawlhalla in-game name.

**If Windows shows a warning on first start:**
- *Blue SmartScreen window:* click **More info → Run anyway**. This appears for every unsigned indie app.
- *Windows Firewall:* click **Allow** if you want to use the OBS overlay, otherwise **Cancel**.
- *Tracker doesn't start (error about `Python.Runtime.dll`):* Windows blocked the files from the downloaded ZIP. Right-click the ZIP → **Properties** → tick **Unblock** → **OK**, then extract it again. From v0.92 on the tracker usually fixes this by itself.

### Option B – Run from source
1. Install **Python 3.8 or newer** from [python.org](https://www.python.org/downloads/) and tick **"Add Python to PATH"** during setup.
2. Download or clone this repository.
3. Double-click **`start_tracker.bat`**. On first start it installs the required packages (`pywebview`, `pillow`) automatically.

To build your own EXE, run **`build_exe.bat`**. GitHub release builds are saved to `release\Github\` together with the SHA-256 checksum and a ready-made release text.

---

## First steps
1. **Create a profile** with your in-game name. The tracker uses it to find you in the replays.
2. **Check the replay folder.** The tracker finds `BrawlhallaReplays` in your user folder automatically. If yours is somewhere else, set it in the 📁 Replay folder window.
3. **Recommended: add your Brawlhalla ID** to your profile. The tracker then recognizes you in replays even if your profile name is spelled differently or you changed your in-game name, and it loads exact Elo, rank and weapon stats from the official API.
4. **Play.** New matches appear automatically a few seconds after each game.

Make sure replay saving is turned on in Brawlhalla's settings – the tracker can only see matches the game saves as replays.

---

## OBS overlay setup
1. Open the **🎥 OBS** window in the tracker and copy the overlay URL.
2. In OBS: **Sources → + → Browser** and paste the URL.
3. For a weapons-only source, add a second browser source with `?view=weapons` at the end of the URL.

---

## Updating
From v0.90 on, the tracker tells you on start when a new version is available.

1. Close the tracker.
2. Extract the new ZIP and copy its contents into your old tracker folder (choose **Replace**).
3. Your matches, settings and designs in `data/` and `cache/` are kept.

---

## Privacy
- Everything is stored **locally** on your PC in the `data/` and `cache/` folders.
- The tracker only connects to the internet to load public player data (official Brawlhalla API, Corehalla).
- The OBS overlay is served on your own PC only.
- The update check only asks GitHub for the latest release number – no player data is sent. You can turn it off under ⚙ Settings → Updates.
- **Don't share your `data/` folder** – it contains your profiles, matches and settings.

---

## Project structure
```
app/                    Program code (Python + web UI)
  brawlhalla_live_tracker.py   Main app
  ui/                   Desktop interface, OBS overlay, translations (i18n.js)
  presets/              Preinstalled design backgrounds
archive/                Archived features that are no longer part of the app
start_tracker.bat       Start from source
build_exe.bat           Build the Windows EXE / release ZIP
CHANGELOG.md            Technical changelog (German)
ANLEITUNG.txt           Short guide and patch notes (German)
```

---

## Disclaimer
This is an unofficial fan project and is not affiliated with or endorsed by Blue Mammoth Games or Ubisoft. Brawlhalla is a trademark of its respective owners.
