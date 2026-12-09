#!/usr/bin/env python3
"""
Brawlhalla Live-Tracker - Windows EXE & Public-Release Builder
Startet ueber build_exe.bat und zeigt im CMD-Fenster einen fluessigen
Fortschrittsbalken ("Progress 1/100" bis "Progress 100/100").
"""
import os
import re
import sys
import time
import shutil
import hashlib
import zipfile
import threading
import subprocess


ROOT_DIR = os.path.abspath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_DIR = os.path.join(ROOT_DIR, "app")
UI_DIR = os.path.join(APP_DIR, "ui")
PRESETS_DIR = os.path.join(APP_DIR, "presets")
ICON_FILE = os.path.join(APP_DIR, "icon.ico")
CACHE_DIR = os.path.join(ROOT_DIR, "cache")
RELEASE_DIR = os.path.join(ROOT_DIR, "release")
MAIN_SCRIPT = os.path.join(APP_DIR, "brawlhalla_live_tracker.py")
LOG_FILE = os.path.join(CACHE_DIR, "last_build.log")

FORBIDDEN_RELEASE_ENTRIES = {
    "data",
    "cache",
    "exports",
    "tracker_config.json",
    "processed_replays.json",
    "player_search_cache.json",
    "legends_cache.json",
    "skin_mappings.json",
    "stance_mappings.json",
    "color_mappings.json",
    "tracker_crash.log",
    "last_build.log",
    "test_20_matches_log.txt",
    "test_historie_20_einzelmatches.txt",
}


def detect_app_version():
    try:
        with open(MAIN_SCRIPT, "r", encoding="utf-8", errors="replace") as f:
            head = f.read(30000)
        m = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', head)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return "v0.93"


def set_console_title(text):
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(str(text))
        except Exception:
            pass


def apply_console_icon(ico_path=ICON_FILE):
    if sys.platform != "win32" or not ico_path or not os.path.isfile(ico_path):
        return
    try:
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BrawlhallaLiveTracker.Builder.App")
        except Exception:
            pass
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if not hwnd:
            return
        user32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x00000010
        LR_DEFAULTSIZE = 0x00000040
        WM_SETICON = 0x0080
        h_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, 0, h_small)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, 1, h_big)
    except Exception:
        pass


def ensure_root_explorer_shortcuts_async(ico_path=ICON_FILE):
    if sys.platform != "win32" or not ico_path or not os.path.isfile(ico_path):
        return
    start_bat = os.path.join(ROOT_DIR, "start_tracker.bat")
    build_bat = os.path.join(ROOT_DIR, "build_exe.bat")
    lnk_start = os.path.join(ROOT_DIR, "Brawlhalla Live-Tracker.lnk")
    lnk_build = os.path.join(ROOT_DIR, "Build EXE.lnk")
    marker = os.path.join(CACHE_DIR, ".shortcuts_root_v1")
    norm_root = os.path.abspath(ROOT_DIR)
    try:
        if (
            os.path.isfile(marker)
            and (not os.path.isfile(start_bat) or os.path.isfile(lnk_start))
            and (not os.path.isfile(build_bat) or os.path.isfile(lnk_build))
            and open(marker, "r", encoding="utf-8").read().strip() == norm_root
        ):
            return
    except Exception:
        pass

    def _worker():
        try:
            def _ps_esc(s):
                return str(s).replace("'", "''")

            cmds = ["$ws = New-Object -ComObject WScript.Shell"]
            if os.path.isfile(start_bat):
                cmds.extend([
                    f"$s1 = $ws.CreateShortcut('{_ps_esc(lnk_start)}')",
                    f"$s1.TargetPath = '{_ps_esc(start_bat)}'",
                    f"$s1.WorkingDirectory = '{_ps_esc(norm_root)}'",
                    f"$s1.IconLocation = '{_ps_esc(ico_path)},0'",
                    "$s1.WindowStyle = 7",
                    "$s1.Description = 'Brawlhalla Live-Tracker starten'",
                    "$s1.Save()",
                ])
            if os.path.isfile(build_bat):
                cmds.extend([
                    f"$s2 = $ws.CreateShortcut('{_ps_esc(lnk_build)}')",
                    f"$s2.TargetPath = '{_ps_esc(build_bat)}'",
                    f"$s2.WorkingDirectory = '{_ps_esc(norm_root)}'",
                    f"$s2.IconLocation = '{_ps_esc(ico_path)},0'",
                    "$s2.Description = 'Brawlhalla Live-Tracker Windows EXE & Public Release bauen'",
                    "$s2.Save()",
                ])
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "; ".join(cmds)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
                timeout=12,
            )
            os.makedirs(CACHE_DIR, exist_ok=True)
            with open(marker, "w", encoding="utf-8") as mf:
                mf.write(norm_root)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


class CmdProgressBar:
    def __init__(self, app_version, bar_width=26):
        self.app_version = app_version
        self.bar_width = bar_width
        self.value = 1
        self.ceiling = 1
        self.status = "Starte Build..."
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._last_len = 0
        self._active = False
        self._thread = None

    def _render_locked(self):
        v = max(1, min(100, int(self.value)))
        filled = int(round((v / 100.0) * self.bar_width))
        bar = ("#" * filled) + ("-" * (self.bar_width - filled))
        msg = self.status
        if len(msg) > 46:
            msg = msg[:43] + "..."
        line = f"[{bar}] Progress {v:>3d}/100 | {msg}"
        pad = " " * max(0, self._last_len - len(line))
        self._last_len = len(line)
        sys.stdout.write("\r" + line + pad)
        sys.stdout.flush()
        set_console_title(f"Brawlhalla Live-Tracker {self.app_version} - Progress {v}/100")

    def start(self, initial_status="Pruefe isolierte Build-Umgebung..."):
        with self._lock:
            self.value = 1
            self.ceiling = 1
            self.status = initial_status
            self._active = True
            self._render_locked()
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._heartbeat, daemon=True)
        self._thread.start()

    def _heartbeat(self):
        while not self._stop_evt.wait(0.75):
            with self._lock:
                if not self._active:
                    break
                if self.value < self.ceiling:
                    self.value += 1
                    self._render_locked()

    def update(self, value=None, status=None, ceiling=None):
        with self._lock:
            if value is not None:
                v = max(1, min(100, int(value)))
                if v > self.value:
                    self.value = v
            if ceiling is not None:
                c = max(self.value, min(100, int(ceiling)))
                self.ceiling = c
            if status is not None:
                self.status = str(status)
            if self._active:
                self._render_locked()

    def finish(self, ok=True, final_status=None):
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        with self._lock:
            if ok:
                self.value = 100
                self.ceiling = 100
                self.status = final_status or "Build erfolgreich abgeschlossen!"
            elif final_status:
                self.status = final_status
            if self._active:
                self._render_locked()
                sys.stdout.write("\n")
                sys.stdout.flush()
                self._active = False


def run_logged_command(cmd, log_fp, on_line=None, cwd=None):
    log_fp.write(f"\n>>> CMD: {' '.join(str(x) for x in cmd)}\n")
    log_fp.flush()
    proc = subprocess.Popen(
        cmd,
        cwd=cwd or ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    tail = []
    assert proc.stdout is not None
    for raw_line in proc.stdout:
        log_fp.write(raw_line)
        clean = raw_line.strip()
        if clean:
            tail.append(clean)
            if len(tail) > 35:
                tail.pop(0)
            if on_line:
                on_line(clean)
    proc.wait()
    log_fp.flush()
    return proc.returncode, tail


def stop_running_tracker_exe(log_fp):
    if sys.platform != "win32":
        return
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq BrawlhallaLiveTracker.exe"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if "brawlhallalivetracker.exe" in (res.stdout or "").lower():
            log_fp.write("Beende laufende BrawlhallaLiveTracker.exe...\n")
            subprocess.run(
                ["taskkill", "/F", "/IM", "BrawlhallaLiveTracker.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(1.0)
    except Exception:
        pass


def write_readme_en(stage_dir, app_ver, mode_onefile):
    """Englische Kurz-Anleitung im Release-ZIP (für GitHub-Releases)."""
    keep = "" if mode_onefile else '   (Keep the "_internal" folder next to it.)\n'
    txt = (
        f"Brawlhalla Live Tracker {app_ver} (Windows)\n"
        f"========================================\n\n"
        f"GETTING STARTED (3 STEPS):\n"
        f'1. Right-click this ZIP file -> "Extract All..."\n'
        f"   (Important: do NOT start it from inside the ZIP!)\n"
        f'2. Double-click "BrawlhallaLiveTracker.exe".\n'
        f"{keep}"
        f"3. Enter your Brawlhalla in-game name -> done!\n\n"
        f"IF WINDOWS WARNS YOU (COMPLETELY NORMAL):\n"
        f'- Blue window ("Windows protected your PC"):\n'
        f'  -> Click "More info" -> "Run anyway".\n'
        f"- Firewall asks for access:\n"
        f'  -> "Allow" for the OBS overlay (otherwise just "Cancel").\n'
        f"- Tracker doesn't start (error about Python.Runtime.dll):\n"
        f'  -> Right-click the ZIP -> "Properties" -> tick "Unblock" -> OK,\n'
        f"     then extract it again.\n\n"
        f"UPDATING TO A NEW VERSION:\n"
        f'- Extract the new ZIP and copy it into your old folder ("Replace").\n'
        f'- Your matches & designs in the "data" folder are kept!\n\n'
        f"GOOD TO KNOW:\n"
        f"- No Python needed. Runs on Windows 10 & 11.\n"
        f"- Language: English by default, German under Settings -> Language.\n"
    )
    with open(os.path.join(stage_dir, "README.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(txt)


def write_liesmich(stage_dir, app_ver, mode_onefile):
    if mode_onefile:
        step2 = '2. Doppelklick auf "BrawlhallaLiveTracker.exe".\n'
    else:
        step2 = (
            '2. Doppelklick auf "BrawlhallaLiveTracker.exe".\n'
            '   (Den Ordner "_internal" einfach daneben liegen lassen.)\n'
        )
    txt = (
        f"Brawlhalla Live-Tracker {app_ver} (Windows)\n"
        f"========================================\n\n"
        f"SO STARTEST DU (3 SCHRITTE):\n"
        f'1. Rechtsklick auf diese ZIP-Datei -> "Alle extrahieren..."\n'
        f"   (Wichtig: NICHT direkt in der ZIP starten!)\n"
        f"{step2}"
        f"3. Deinen Brawlhalla Ingame-Namen eingeben -> Fertig!\n\n"
        f"FALLS WINDOWS MECKERT (GANZ NORMAL):\n"
        f'- Blaues Fenster ("Der PC wurde geschuetzt"):\n'
        f'  -> Auf "Weitere Informationen" klicken -> "Trotzdem ausfuehren".\n'
        f"- Firewall fragt nach Zugriff:\n"
        f'  -> Fuer das OBS-Overlay "Zulassen" (sonst einfach "Abbrechen").\n'
        f"- Tracker startet nicht (Fehler mit Python.Runtime.dll):\n"
        f'  -> Rechtsklick auf die ZIP -> "Eigenschaften" -> Haken bei "Zulassen" -> OK,\n'
        f"     dann neu entpacken.\n\n"
        f"UPDATE AUF EINE NEUE VERSION:\n"
        f'- Neue ZIP entpacken und in deinen alten Ordner kopieren ("Ersetzen").\n'
        f'- Deine Matches & Designs im Ordner "data" bleiben komplett erhalten!\n\n'
        f"GUT ZU WISSEN:\n"
        f"- Kein Python noetig. Laeuft direkt auf Windows 10 & 11.\n"
    )
    with open(os.path.join(stage_dir, "LIESMICH.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(txt)


def audit_release_stage_clean(stage_dir):
    leaks = []
    for root, dirs, files in os.walk(stage_dir):
        for d in dirs:
            if d.lower() in FORBIDDEN_RELEASE_ENTRIES:
                leaks.append(os.path.relpath(os.path.join(root, d), stage_dir))
        for fn in files:
            low = fn.lower()
            if low in FORBIDDEN_RELEASE_ENTRIES or low.endswith((".log", ".lnk")):
                leaks.append(os.path.relpath(os.path.join(root, fn), stage_dir))
    return leaks


def compute_sha256(file_path):
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def write_github_release_assets(release_dir, zip_path, app_ver):
    zip_name = os.path.basename(zip_path)
    zip_mb = os.path.getsize(zip_path) / (1024.0 * 1024.0)
    sha = compute_sha256(zip_path)

    sha_path = os.path.join(release_dir, f"SHA256SUMS_{app_ver}.txt")
    with open(sha_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"{sha}  {zip_name}\n")

    gh_md_path = os.path.join(release_dir, f"GITHUB_RELEASE_TEXT_{app_ver}.md")
    gh_md = (
        f"## Brawlhalla Live Tracker {app_ver} (Windows)\n\n"
        f"No Python needed – just download, extract and start.\n\n"
        f"### Getting started (3 steps)\n"
        f"1. Download **`{zip_name}`** below under *Assets* ({zip_mb:.1f} MB).\n"
        f"2. Right-click the ZIP → **Extract All...** (don't start it from inside the ZIP).\n"
        f"3. Double-click **`BrawlhallaLiveTracker.exe`** (keep the `_internal` folder next to it) and enter your Brawlhalla in-game name.\n\n"
        f"### If Windows warns you on first start\n"
        f"- **Blue SmartScreen window:** click *\"More info\"* → *\"Run anyway\"* (this appears for every unsigned indie app).\n"
        f"- **Windows Firewall:** click *\"Allow\"* if you want to use the OBS overlay, otherwise just *\"Cancel\"*.\n"
        f"- **Tracker doesn't start (error about `Python.Runtime.dll`):** right-click the ZIP → *Properties* → tick *\"Unblock\"* → *OK*, then extract it again.\n\n"
        f"### Updating from an older version\n"
        f"Extract the new ZIP and copy its contents into your old tracker folder (*Replace*). Your matches & designs in the `data/` folder are kept.\n\n"
        f"### Language\n"
        f"The tracker starts in English. You can switch to German any time under ⚙ Settings → 🌐 Language.\n\n"
        f"### Checksum (SHA-256)\n"
        f"```text\n"
        f"{sha}  {zip_name}\n"
        f"```\n"
    )
    with open(gh_md_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(gh_md)

    return sha_path, gh_md_path, sha


def zip_directory_with_progress(src_dir, dst_zip, progress_bar, start_pct=91, end_pct=98, compresslevel=6):
    all_files = []
    for root, dirs, files in os.walk(src_dir):
        dirs.sort()
        files.sort()
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src_dir).replace("\\", "/")
            all_files.append((full, rel))

    total = max(1, len(all_files))
    with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=compresslevel) as zf:
        for idx, (full, rel) in enumerate(all_files, 1):
            zf.write(full, arcname=rel)
            if idx == total or idx % 5 == 0:
                pct = start_pct + int(((idx / total) * (end_pct - start_pct)))
                progress_bar.update(pct, f"Packe Upload-ZIP ({idx}/{total} Dateien)...")


def build_pyinstaller_cmd(build_py, pack_flag, work_path, dist_path, cache_dir=CACHE_DIR, app_dir=APP_DIR, ui_dir=UI_DIR, presets_dir=PRESETS_DIR, icon_file=ICON_FILE, main_script=MAIN_SCRIPT):
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        build_py, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        pack_flag,
        "--paths", app_dir,
        "--add-data", f"{ui_dir}{sep}ui",
        "--add-data", f"{presets_dir}{sep}presets",
        "--collect-all", "webview",
        "--collect-all", "clr_loader",
        "--collect-all", "pythonnet",
        "--hidden-import=rank_banners_data",
        "--hidden-import=static_data",
        "--hidden-import=webview.platforms.edgechromium",
        "--hidden-import=webview.platforms.winforms",
        "--hidden-import=pythonnet",
        "--hidden-import=clr",
        "--hidden-import=bottle",
        "--hidden-import=proxy_tools",
        "--hidden-import=PIL",
        "--hidden-import=PIL.Image",
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        "--exclude-module", "numpy",
        "--exclude-module", "pandas",
        "--exclude-module", "scipy",
        "--exclude-module", "PyQt5",
        "--exclude-module", "PyQt6",
        "--exclude-module", "PySide2",
        "--exclude-module", "PySide6",
        "--workpath", work_path,
        "--distpath", dist_path,
        "--specpath", cache_dir,
        "--name", "BrawlhallaLiveTracker",
    ]
    if icon_file and os.path.isfile(icon_file):
        cmd.extend([
            f"--icon={icon_file}",
            "--add-data", f"{icon_file}{sep}.",
        ])
    cmd.append(main_script)
    return cmd


def resolve_release_plan(choice, public_target, app_ver, release_dir=RELEASE_DIR, cache_dir=CACHE_DIR):
    if choice not in ("1", "2", "3"):
        choice = "3"
    is_public = (choice == "3")
    mode_onefile = (choice == "2")
    pack_flag = "--onefile" if mode_onefile else "--onedir"

    if is_public:
        is_github = (public_target == "2")
        zip_level = 9
        if is_github:
            mode_label = "GitHub_Windows"
            release_name = f"BrawlhallaLiveTracker_{app_ver}_GitHub_Windows"
        else:
            mode_label = "Public_Generic"
            release_name = f"BrawlhallaLiveTracker_{app_ver}_Windows"
        stage_dir = os.path.join(cache_dir, "release_stage", release_name)
    else:
        is_github = False
        zip_level = 6
        mode_label = "SingleEXE" if mode_onefile else "Portable"
        release_name = f"BrawlhallaLiveTracker_{app_ver}_{mode_label}"
        stage_dir = os.path.join(release_dir, release_name)

    # GitHub-Releases landen gesammelt im Unterordner "release\Github"
    out_dir = os.path.join(release_dir, "Github") if is_github else release_dir
    zip_path = os.path.join(out_dir, f"{release_name}.zip")
    return {
        "out_dir": out_dir,
        "is_public": is_public,
        "is_github": is_github,
        "mode_onefile": mode_onefile,
        "pack_flag": pack_flag,
        "mode_label": mode_label,
        "zip_level": zip_level,
        "release_name": release_name,
        "stage_dir": stage_dir,
        "zip_path": zip_path,
    }


def main():
    os.chdir(ROOT_DIR)
    app_ver = detect_app_version()
    apply_console_icon(ICON_FILE)
    ensure_root_explorer_shortcuts_async(ICON_FILE)
    set_console_title(f"Brawlhalla Live-Tracker {app_ver} - EXE & Public-Release Builder")

    print("============================================================")
    print(f"  Brawlhalla Live-Tracker {app_ver} - Windows EXE Builder")
    print("============================================================")
    print()

    if not os.path.isfile(MAIN_SCRIPT):
        print('[FEHLER] Datei "app\\brawlhalla_live_tracker.py" wurde nicht gefunden!')
        print('Bitte entpacke die komplette ZIP-Datei inklusive des Ordners "app".')
        return 1

    if not os.path.isfile(os.path.join(UI_DIR, "index.html")):
        print('[FEHLER] Ordner "app\\ui" ist unvollstaendig! Bitte ZIP vollstaendig entpacken.')
        return 1

    print(f"Erkannte Tracker-Version: {app_ver}")
    if os.path.isfile(ICON_FILE):
        print("App-Icon                : app\\icon.ico (wird fest in jede .exe eingebettet)")
    print()
    print("Waehle den Build-Modus:")
    print("  [1] Ordner-Build (--onedir)              - Schnellster Start, fuer dich lokal")
    print("  [2] Einzelne EXE-Datei (--onefile)       - Eine einzige .exe ohne Nebenordner")
    print("  [3] Public Release (fuer andere Nutzer)  - Max. ZIP, Privatdaten-Check & LIESMICH [Empfohlen]")
    print()
    try:
        choice = input("Auswahl (1, 2 oder 3, Enter = 3): ").strip()
    except EOFError:
        choice = "3"
    if choice not in ("1", "2", "3"):
        choice = "3"

    public_target = "1"
    if choice == "3":
        print()
        print("Public Release - Ziel waehlen:")
        print("  [1] Genereller Download (ohne Plattform) - Neutrale ZIP fuer Drive, Discord, Website, Freunde")
        print("  [2] GitHub Release                       - ZIP + SHA256SUMS + fertiger GitHub-Release-Text")
        print()
        try:
            public_target = input("Auswahl (1 oder 2, Enter = 1): ").strip()
        except EOFError:
            public_target = "1"
        if public_target not in ("1", "2"):
            public_target = "1"

    plan = resolve_release_plan(choice, public_target, app_ver)
    is_public = plan["is_public"]
    is_github = plan["is_github"]
    mode_onefile = plan["mode_onefile"]
    pack_flag = plan["pack_flag"]
    mode_label = plan["mode_label"]
    zip_level = plan["zip_level"]
    release_stage = plan["stage_dir"]
    release_zip = plan["zip_path"]

    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(RELEASE_DIR, exist_ok=True)
    os.makedirs(plan["out_dir"], exist_ok=True)

    print()
    pb = CmdProgressBar(app_ver)
    pb.start("Pruefe isolierte Build-Umgebung...")

    venv_dir = os.path.join(CACHE_DIR, ".build_venv")
    venv_py = (
        os.path.join(venv_dir, "Scripts", "python.exe")
        if sys.platform == "win32"
        else os.path.join(venv_dir, "bin", "python")
    )
    build_py = venv_py

    with open(LOG_FILE, "w", encoding="utf-8") as log_fp:
        log_fp.write(f"Brawlhalla Live-Tracker {app_ver} Build Log ({mode_label})\n")

        if not os.path.isfile(venv_py):
            pb.update(3, "Erstelle cache\\.build_venv...", ceiling=13)
            rc, _ = run_logged_command([sys.executable, "-m", "venv", venv_dir], log_fp)
            if rc != 0 or not os.path.isfile(venv_py):
                log_fp.write("[HINWEIS] .build_venv nicht verfuegbar - nutze System-Python.\n")
                build_py = sys.executable
        if build_py == venv_py:
            rc_pip_chk, _ = run_logged_command([venv_py, "-m", "pip", "--version"], log_fp)
            if rc_pip_chk != 0:
                log_fp.write("[HINWEIS] pip in .build_venv fehlt - nutze System-Python.\n")
                build_py = sys.executable

        pb.update(14, "Pruefe Build-Pakete (PyInstaller, WebView, PIL)...", ceiling=17)

        rc_chk, _ = run_logged_command([build_py, "-c", "import PyInstaller, webview, PIL"], log_fp)
        if rc_chk != 0:
            pb.update(17, "Installiere Build-Pakete (einmalig)...", ceiling=33)
            run_logged_command([build_py, "-m", "pip", "install", "--upgrade", "--quiet", "pip"], log_fp)

            def _on_pip(line):
                low = line.lower()
                if "collecting" in low or "downloading" in low:
                    pb.update(22, "Lade PyInstaller, pywebview & Pillow...", ceiling=30)
                elif "installing collected" in low:
                    pb.update(29, "Installiere Build-Pakete...", ceiling=33)

            rc_pip, tail = run_logged_command(
                [build_py, "-m", "pip", "install", "--upgrade", "pyinstaller", "pywebview", "pillow"],
                log_fp,
                on_line=_on_pip,
            )
            if rc_pip != 0:
                pb.finish(ok=False, final_status="Paket-Installation fehlgeschlagen")
                print("\n[FEHLER] Paket-Installation fehlgeschlagen (Internet pruefen):")
                for l in tail[-15:]:
                    print(" ", l)
                return 1

        pb.update(34, "Pruefe laufende Tracker-Instanzen...", ceiling=36)
        stop_running_tracker_exe(log_fp)

        pb.update(36, "Bereite PyInstaller-Build vor...", ceiling=38)
        work_path = os.path.join(CACHE_DIR, "pyinstaller_build")
        dist_path = os.path.join(CACHE_DIR, "pyinstaller_dist")
        for p in (work_path, dist_path):
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)

        pyi_cmd = build_pyinstaller_cmd(build_py, pack_flag, work_path, dist_path)
        pb.update(38, "Analysiere Tracker & Abhaengigkeiten...", ceiling=46)

        def _on_pyi(line):
            low = line.lower()
            if "analyzing" in low:
                pb.update(42, "Analysiere Python-Module...", ceiling=50)
            elif "processing module hooks" in low or "loading module hook" in low:
                pb.update(51, "Lade WebView2 & Pillow Hooks...", ceiling=61)
            elif "looking for dynamic libraries" in low or "looking for ctypes" in low:
                pb.update(62, "Sammle Windows-DLLs & Ressourcen...", ceiling=70)
            elif "building pyz" in low:
                pb.update(71, "Packe Python-Archiv (PYZ)...", ceiling=76)
            elif "building pkg" in low:
                pb.update(77, "Packe Programmpaket (PKG)...", ceiling=81)
            elif "building exe" in low:
                pb.update(82, "Erstelle BrawlhallaLiveTracker.exe...", ceiling=85)
            elif "building collect" in low or "completed successfully" in low:
                pb.update(85, "Schliesse EXE-Build ab...", ceiling=86)

        rc_pyi, tail = run_logged_command(pyi_cmd, log_fp, on_line=_on_pyi)
        if rc_pyi != 0:
            pb.finish(ok=False, final_status="PyInstaller-Build fehlgeschlagen")
            print("\n[FEHLER] PyInstaller-Build fehlgeschlagen! Letzte Log-Zeilen:")
            for l in tail[-20:]:
                print(" ", l)
            print(f"\nVollstaendiges Log: {LOG_FILE}")
            return 1

        pb.update(87, "Erstelle sauberen Weitergabe-Ordner...", ceiling=90)

        if os.path.isdir(release_stage):
            shutil.rmtree(release_stage, ignore_errors=True)
        if os.path.isfile(release_zip):
            os.remove(release_zip)
        os.makedirs(release_stage, exist_ok=True)

        if mode_onefile:
            exe_src = os.path.join(dist_path, "BrawlhallaLiveTracker.exe")
            if not os.path.isfile(exe_src):
                pb.finish(ok=False, final_status="Fertige EXE nicht gefunden")
                print(f"\n[FEHLER] Datei fehlt: {exe_src}")
                return 1
            shutil.copy2(exe_src, os.path.join(release_stage, "BrawlhallaLiveTracker.exe"))
            try:
                shutil.copy2(exe_src, os.path.join(ROOT_DIR, "BrawlhallaLiveTracker.exe"))
            except OSError:
                pass
        else:
            dir_src = os.path.join(dist_path, "BrawlhallaLiveTracker")
            exe_check = os.path.join(dir_src, "BrawlhallaLiveTracker.exe")
            if not os.path.isfile(exe_check):
                pb.finish(ok=False, final_status="Fertiger EXE-Ordner nicht gefunden")
                print(f"\n[FEHLER] Datei fehlt: {exe_check}")
                return 1
            shutil.copytree(dir_src, release_stage, dirs_exist_ok=True)

        if is_github:
            write_readme_en(release_stage, app_ver, mode_onefile)
        else:
            write_liesmich(release_stage, app_ver, mode_onefile)

        pb.update(90, "Pruefe Release auf private Dateien...", ceiling=91)
        leaks = audit_release_stage_clean(release_stage)
        if leaks:
            pb.finish(ok=False, final_status="Sicherheitsstopp: private Dateien gefunden")
            print("\n[FEHLER] Unerwuenschte Dateien im Release-Ordner gefunden:")
            for item in leaks:
                print("  -", item)
            return 1

        pb.update(91, "Packe Upload-ZIP...", ceiling=98)
        zip_directory_with_progress(
            release_stage,
            release_zip,
            pb,
            start_pct=91,
            end_pct=98,
            compresslevel=zip_level,
        )

        sha_path = gh_md_path = None
        if is_github:
            pb.update(98, "Erzeuge SHA256SUMS & GitHub-Text...", ceiling=99)
            sha_path, gh_md_path, _ = write_github_release_assets(plan["out_dir"], release_zip, app_ver)

        pb.finish(ok=True, final_status="Fertig! Release bereit in release\\")

    zip_mb = os.path.getsize(release_zip) / (1024.0 * 1024.0)
    print()
    print("============================================================")
    print("  FERTIG! Alles sauber getrennt erstellt:")
    print("============================================================")
    print(f"  Upload-ZIP      : {release_zip} ({zip_mb:.1f} MB)")
    if is_github and sha_path and gh_md_path:
        print(f"  Pruefsumme      : {sha_path}")
        print(f"  GitHub-Text     : {gh_md_path}")
        print("  Privatdaten     : Geprueft & 100% sauber (kein data/, cache/, exports/)")
        print()
        print("  SO LAEDST DU ES AUF GITHUB HOCH:")
        print("  1. Auf GitHub im Repo rechts auf 'Releases' -> 'Draft a new release'")
        print(f"  2. Tag '{app_ver}' & Titel 'Brawlhalla Live-Tracker {app_ver}' eintragen")
        print(f"  3. Text aus '{os.path.basename(gh_md_path)}' ins Beschreibungsfeld kopieren")
        print(f"  4. '{os.path.basename(release_zip)}' (+ optional '{os.path.basename(sha_path)}') reinziehen")
        print("  5. 'Publish release' klicken -> Fertig!")
    elif is_public:
        print("  Modus           : Genereller Download (ohne Plattform)")
        print("  Privatdaten     : Geprueft & 100% sauber (kein data/, cache/, exports/)")
        print()
        print("  Einfach NUR diese eine ZIP-Datei teilen oder hochladen")
        print("  (funktioniert ueberall: Drive, Website, Discord, Freunde).")
        print("  Empfaenger entpacken die ZIP und starten die EXE komplett OHNE Python.")
    else:
        print(f"  Sauberer Ordner : {release_stage}")
        print()
        print("  Andere koennen die ZIP entpacken und die EXE komplett OHNE Python starten.")
    print("============================================================")
    print()
    print('Tipp: "cache\\.build_venv" behalten, dann laufen kuenftige Builds in Sekunden.')

    if sys.platform == "win32":
        try:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(release_zip)])
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[ABGEBROCHEN] Build wurde durch den Benutzer gestoppt.")
        sys.exit(130)
