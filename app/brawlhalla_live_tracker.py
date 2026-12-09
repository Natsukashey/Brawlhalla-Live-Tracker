import os
import re
import sys
import csv
import json
import html as html_module
import time
import zlib
import gzip
import base64
import shutil
import threading
import secrets
import hmac
import subprocess
import webbrowser
import urllib.request
import urllib.parse
import unicodedata
import socket
import ssl
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime
from collections import defaultdict

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

def _unblock_bundled_files():
    """v0.92: Windows markiert Dateien aus einer heruntergeladenen ZIP mit dem Datenstrom 'Zone.Identifier'
    („aus dem Internet“). .NET lädt so markierte DLLs nicht -> pythonnet bricht mit
    'Failed to resolve Python.Runtime.Loader.Initialize' ab und das Fenster startet nicht.
    Entfernt die Markierung NUR bei den eigenen, mitgelieferten Programmdateien der EXE (wie 'Unblock-File').
    Muss vor dem Laden von webview/pythonnet laufen."""
    if not (sys.platform.startswith("win") and getattr(sys, "frozen", False)):
        return 0
    bases = []
    for b in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(sys.executable))):
        if b and os.path.isdir(b) and b not in bases:
            bases.append(b)
    removed = 0
    for base in bases:
        for root, _dirs, files in os.walk(base):
            for fn in files:
                if fn.lower().endswith((".dll", ".exe", ".pyd")):
                    try:
                        os.remove(os.path.join(root, fn) + ":Zone.Identifier")
                        removed += 1
                    except OSError:
                        pass
    return removed


try:
    _unblock_bundled_files()
except Exception:
    pass

try:
    import webview
    HAS_WEBVIEW = True
except ImportError:
    HAS_WEBVIEW = False

# ================= PFAD- & KONFIGURATION (SORTIERTE STRUKTUR) =================
def _is_dir_writable(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, f".write_test_{os.getpid()}")
        with open(probe, "w", encoding="utf-8") as tf:
            tf.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def _resolve_writable_storage_root(preferred_root):
    """Nutzt portabel den EXE-/Programmordner; weicht bei fehlenden Schreibrechten (z. B. C:\\Programme) sauber auf %APPDATA% aus."""
    if _is_dir_writable(preferred_root):
        return preferred_root
    fallback_base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    fallback_dir = os.path.join(fallback_base, "BrawlhallaLiveTracker")
    try:
        os.makedirs(fallback_dir, exist_ok=True)
        return fallback_dir
    except Exception:
        return preferred_root


if getattr(sys, "frozen", False):
    _EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ROOT_DIR = _resolve_writable_storage_root(_EXE_DIR)
    APP_DIR = os.path.join(_EXE_DIR, "app")
    RESOURCE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(_SCRIPT_DIR).lower() == "app":
        APP_DIR = _SCRIPT_DIR
        ROOT_DIR = os.path.dirname(_SCRIPT_DIR)
    else:
        APP_DIR = _SCRIPT_DIR
        ROOT_DIR = _SCRIPT_DIR
    RESOURCE_DIR = APP_DIR

BASE_DIR = ROOT_DIR
DATA_DIR = os.path.join(ROOT_DIR, "data")
CACHE_DIR = os.path.join(ROOT_DIR, "cache")
EXPORTS_DIR = os.path.join(ROOT_DIR, "exports")

CONFIG_FILE = os.path.join(DATA_DIR, "tracker_config.json")
STATE_FILE = os.path.join(DATA_DIR, "processed_replays.json")
SKIN_MAP_FILE = os.path.join(DATA_DIR, "skin_mappings.json")
STANCE_MAP_FILE = os.path.join(DATA_DIR, "stance_mappings.json")
COLOR_MAP_FILE = os.path.join(DATA_DIR, "color_mappings.json")

LEGENDS_CACHE_FILE = os.path.join(CACHE_DIR, "legends_cache.json")
PLAYER_CACHE_FILE = os.path.join(CACHE_DIR, "player_search_cache.json")
SKIN_CACHE_DIR = os.path.join(CACHE_DIR, "skin_cache")
CRASH_LOG_FILE = os.path.join(CACHE_DIR, "tracker_crash.log")

RANK_BANNERS_DIR = (
    os.path.join(APP_DIR, "rank_banners")
    if os.path.isdir(os.path.join(APP_DIR, "rank_banners"))
    else os.path.join(ROOT_DIR, "rank_banners")
)

PRESET_URI_PREFIX = "preset://"

BG_ACC_VALID_IDS = (
    "accBgTheme",
    "accBgPresets",
    "accBgCustomColors",
    "accBgImage",
    "accBgWindows",
    "accBgContours",
)
BG_ACC_DEFAULT_OPEN = ["accBgPresets", "accBgContours"]

for _mod_dir in (APP_DIR, RESOURCE_DIR, ROOT_DIR):
    if _mod_dir and _mod_dir not in sys.path:
        sys.path.insert(0, _mod_dir)

from static_data import (
    BACKGROUND_THEMES,
    BRAWLHALLA_COLORS,
    BRAWLHALLA_LEGENDS,
    BRAWLHALLA_MAPS,
    BUILTIN_THEME_PRESETS,
    CHANGELOG_ENTRIES,
    DEFAULT_LEGEND_STANCES,
    DEFAULT_SKIN_MAPPINGS,
    LEGEND_WEAPONS_FALLBACK_RAW,
    STANCE_CHOICES,
    _LEGEND_STANCE_RAW,
    _WEAPON_ALIASES,
)

_BUILTIN_PRESET_BY_ID = {p["id"]: p for p in BUILTIN_THEME_PRESETS}
_BUILTIN_PRESET_BY_NAME = {p["name"].lower(): p for p in BUILTIN_THEME_PRESETS}
_BUILTIN_PRESET_BY_SLUG = {
    re.sub(r"[^a-z0-9]+", "_", p["name"].lower()).strip("_"): p
    for p in BUILTIN_THEME_PRESETS
}


def _find_bundled_preset_file(fname):
    clean = os.path.basename(str(fname or "").strip())
    if not clean:
        return ""
    for cand in (
        os.path.join(APP_DIR, "presets", clean),
        os.path.join(RESOURCE_DIR, "presets", clean),
        os.path.join(RESOURCE_DIR, "app", "presets", clean),
        os.path.join(ROOT_DIR, "presets", clean),
    ):
        if os.path.isfile(cand):
            return cand
    return ""


def _match_bundled_preset_ref_from_filename(img_ref):
    """Erkennt veraltete lokale Pfade wie 'C:\\...\\Campfire Winter.png' und ordnet sie 'preset://campfire_winter.jpg' zu."""
    raw = str(img_ref or "").strip()
    if not raw or raw.startswith(PRESET_URI_PREFIX):
        return ""
    base = os.path.basename(raw.replace("\\", "/"))
    stem = os.path.splitext(base)[0]
    slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
    bp = _BUILTIN_PRESET_BY_SLUG.get(slug)
    if bp and _find_bundled_preset_file(bp["bg_image_path"][len(PRESET_URI_PREFIX):]):
        return bp["bg_image_path"]
    return ""


def _resolve_bg_image_path(img_ref):
    """Löst lokale Bildpfade, portable 'preset://'-Referenzen und veraltete Desktop-Pfade von Builtin-Designs auf."""
    raw = str(img_ref or "").strip()
    if not raw:
        return ""
    if raw.startswith(PRESET_URI_PREFIX):
        return _find_bundled_preset_file(raw[len(PRESET_URI_PREFIX):])
    if os.path.isfile(raw):
        return raw
    fallback_ref = _match_bundled_preset_ref_from_filename(raw)
    if fallback_ref:
        return _find_bundled_preset_file(fallback_ref[len(PRESET_URI_PREFIX):])
    return ""


def _bg_image_display_name(img_ref):
    raw = str(img_ref or "").strip()
    if not raw:
        return ""
    if raw.startswith(PRESET_URI_PREFIX):
        return os.path.basename(raw[len(PRESET_URI_PREFIX):].strip())
    return os.path.basename(raw.replace("\\", "/"))


def _safe_move_if_missing(src_path, dst_path):
    """Verschiebt eine Alt-Datei verlustfrei, ohne neuere Zieldateien zu überschreiben."""
    if not os.path.isfile(src_path):
        return False
    if os.path.abspath(src_path) == os.path.abspath(dst_path):
        return False
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    if not os.path.exists(dst_path):
        try:
            shutil.move(src_path, dst_path)
            return True
        except Exception:
            try:
                shutil.copy2(src_path, dst_path)
                os.remove(src_path)
                return True
            except Exception:
                return False
    return False


def _ensure_workspace_layout_and_migrate():
    """
    Legt data/, cache/ und exports/ an und sortiert einmalig alte lose Dateien
    aus älteren Tracker-Versionen verlustfrei in die neuen Unterordner um.
    """
    for d in (DATA_DIR, CACHE_DIR, EXPORTS_DIR):
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass

    legacy_sources = [ROOT_DIR]
    if os.path.abspath(APP_DIR) != os.path.abspath(ROOT_DIR) and os.path.isdir(APP_DIR):
        legacy_sources.append(APP_DIR)

    data_files = (
        "tracker_config.json",
        "processed_replays.json",
        "skin_mappings.json",
        "stance_mappings.json",
        "color_mappings.json",
    )
    cache_files = (
        "legends_cache.json",
        "player_search_cache.json",
        "tracker_crash.log",
    )

    for src_root in legacy_sources:
        for fn in data_files:
            _safe_move_if_missing(os.path.join(src_root, fn), os.path.join(DATA_DIR, fn))
        for fn in cache_files:
            _safe_move_if_missing(os.path.join(src_root, fn), os.path.join(CACHE_DIR, fn))

        old_skin_dir = os.path.join(src_root, "skin_cache")
        if os.path.isdir(old_skin_dir) and os.path.abspath(old_skin_dir) != os.path.abspath(SKIN_CACHE_DIR):
            try:
                os.makedirs(SKIN_CACHE_DIR, exist_ok=True)
                for fn in os.listdir(old_skin_dir):
                    sp = os.path.join(old_skin_dir, fn)
                    dp = os.path.join(SKIN_CACHE_DIR, fn)
                    if os.path.isfile(sp):
                        if not os.path.exists(dp):
                            shutil.move(sp, dp)
                        else:
                            try:
                                os.remove(sp)
                            except Exception:
                                pass
                if not os.listdir(old_skin_dir):
                    os.rmdir(old_skin_dir)
            except Exception:
                pass

    try:
        for fn in os.listdir(ROOT_DIR):
            fp = os.path.join(ROOT_DIR, fn)
            if not os.path.isfile(fp):
                continue
            if (
                (fn.startswith("export_") and fn.endswith(".csv"))
                or (fn.startswith("backup_") and fn.endswith(".json"))
                or (fn.startswith("mappings_backup_") and fn.endswith(".json"))
            ):
                _safe_move_if_missing(fp, os.path.join(EXPORTS_DIR, fn))
            elif re.fullmatch(r"\.deps_v[\d.]+_ok", fn):
                try:
                    os.remove(fp)
                except Exception:
                    pass
    except Exception:
        pass

    if os.path.abspath(APP_DIR) != os.path.abspath(ROOT_DIR) and os.path.isdir(APP_DIR):
        legacy_backup_dir = os.path.join(CACHE_DIR, "legacy_backup")
        for old_prog in ("brawlhalla_live_tracker.py", "rank_banners_data.py", "test_20_matches_log.txt"):
            old_fp = os.path.join(ROOT_DIR, old_prog)
            new_fp = os.path.join(APP_DIR, old_prog)
            if os.path.isfile(old_fp) and os.path.isfile(new_fp):
                _safe_move_if_missing(old_fp, os.path.join(legacy_backup_dir, old_prog))


_ensure_workspace_layout_and_migrate()


def _read_ui_asset(filename):
    """Liest eine UI-Datei aus app/ui/ (Python-Direktstart & PyInstaller-EXE)."""
    candidates = [
        os.path.join(APP_DIR, "ui", filename),
        os.path.join(RESOURCE_DIR, "ui", filename),
        os.path.join(RESOURCE_DIR, "app", "ui", filename),
        os.path.join(ROOT_DIR, "ui", filename),
    ]
    seen = []
    for path in candidates:
        norm = os.path.abspath(path)
        if norm in seen:
            continue
        seen.append(norm)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    raise FileNotFoundError(
        f"UI-Datei 'app/ui/{filename}' nicht gefunden (gesucht in: {', '.join(seen)}). "
        "Bitte das komplette Paket inklusive des Ordners 'app' entpacken."
    )


def _load_main_html_template():
    """Setzt die Haupt-UI aus app/ui/index.html, app/ui/app.css und app/ui/app.js zusammen."""
    html = _read_ui_asset("index.html")
    css = _read_ui_asset("app.css")
    js = _read_ui_asset("app.js")
    try:
        i18n_js = _read_ui_asset("i18n.js")      # Sprachumschaltung DE/EN (v0.88)
    except FileNotFoundError:
        i18n_js = ""
    return (
        html.replace("/* __INLINE_APP_CSS__ */", css, 1)
            .replace("/* __INLINE_APP_JS__ */", i18n_js + "\n" + js, 1)
    )

APP_VERSION = "v0.93"
# Update-Prüfung (v0.90): öffentliches GitHub-Repository mit den Releases
GITHUB_REPO = "Natsukashey/Brawlhalla-Live-Tracker"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
GITHUB_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"

BRAWLHALLA_STEAM_ID = "291550"


def _detect_default_replay_dir():
    """Erkennt den BrawlhallaReplays-Ordner dynamisch fuer jeden Windows-Benutzer ohne festen Benutzernamen."""
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, "BrawlhallaReplays"),
    ]
    userprof = os.environ.get("USERPROFILE", "").strip()
    if userprof:
        candidates.append(os.path.join(userprof, "BrawlhallaReplays"))
    candidates.append(os.path.join(home, "Documents", "BrawlhallaReplays"))
    for cand in candidates:
        if cand and os.path.isdir(cand):
            return cand
    return candidates[0]


USER_DEFAULT_REPLAY_DIR = _detect_default_replay_dir()
_FALLBACK_REPLAY_DIR = os.path.join(os.path.expanduser("~"), "BrawlhallaReplays")
REPLAY_DIR = USER_DEFAULT_REPLAY_DIR if os.path.isdir(USER_DEFAULT_REPLAY_DIR) else _FALLBACK_REPLAY_DIR
# =========================================================

def sanitize_filename(name):
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip())
    return cleaned or "Standard"

def estimate_brawlhalla_season(dt=None):
    if dt is None:
        dt = datetime.now()
    anchor = datetime(2026, 11, 1)
    days = (dt - anchor).days
    season_num = 42 + (days // 84)
    return f"Season {max(1, season_num)}"

def elo_to_detailed_rank_tier(elo):
    try:
        e = int(elo)
    except Exception:
        return "Unranked"
    if e <= 0:
        return "Unranked"
    if e >= 2500:
        return "Valhallan"
    if e >= 2000:
        return "Diamond"
    if e >= 1680:
        sub = min(5, ((e - 1680) // 64) + 1)
        return f"Platinum {sub}"
    if e >= 1390:
        sub = min(5, ((e - 1390) // 58) + 1)
        return f"Gold {sub}"
    if e >= 1130:
        sub = min(5, ((e - 1130) // 52) + 1)
        return f"Silver {sub}"
    if e >= 910:
        sub = min(5, ((e - 910) // 44) + 1)
        return f"Bronze {sub}"
    if e >= 720:
        sub = min(5, ((e - 720) // 38) + 1)
        return f"Tin {sub}"
    return "Tin 0"

def _extract_ranked_1v1_dict(data, strict=False):
    """Extrahiert Ranked-1v1-Felder sowohl aus flachen als auch verschachtelten API-v1-Antworten."""
    if not isinstance(data, dict):
        return None
    candidates = [data]
    for k in ("ranked_1v1", "ranked", "data", "player", "stats"):
        sub = data.get(k)
        if isinstance(sub, dict):
            candidates.append(sub)
            if isinstance(sub.get("ranked_1v1"), dict):
                candidates.append(sub["ranked_1v1"])
    for c in candidates:
        if any(k in c for k in ("rating", "peak_rating", "tier")):
            return c
    return None if strict else data


_PLAYER_CACHE_LOCK = threading.Lock()
_PLAYER_CACHE_MEM = {}
_PLAYER_CACHE_LOADED = False
_PLAYER_CACHE_REV = 0
_PLAYER_CACHE_FRESH_TTL = 600   # 10 Minuten Frisch-Cache (sofortiges Laden, Live-Reload jederzeit möglich)
_PLAYER_CACHE_MAX_ITEMS = 150   # v0.93: mehr gespeicherte Profile = öfter ein letzter Stand bei API-Störungen

def _load_player_cache_once():
    global _PLAYER_CACHE_LOADED, _PLAYER_CACHE_MEM
    if _PLAYER_CACHE_LOADED:
        return
    _PLAYER_CACHE_LOADED = True
    if not os.path.exists(PLAYER_CACHE_FILE):
        return
    try:
        with open(PLAYER_CACHE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            cleaned = {}
            for k, v in raw.items():
                if isinstance(v, dict) and isinstance(v.get("profile"), dict):
                    cleaned[str(k)] = v
            _PLAYER_CACHE_MEM = cleaned
    except Exception:
        pass

def _get_cached_player(bid):
    key = re.sub(r"\D+", "", str(bid or "").strip())
    if not key:
        return None, False
    with _PLAYER_CACHE_LOCK:
        _load_player_cache_once()
        entry = _PLAYER_CACHE_MEM.get(key)
        if not entry:
            return None, False
        age = time.time() - float(entry.get("cached_at") or 0)
        is_fresh = age < _PLAYER_CACHE_FRESH_TTL
        return dict(entry), is_fresh

def _save_cached_player(bid, profile_dict, fresh=True):
    global _PLAYER_CACHE_REV
    key = re.sub(r"\D+", "", str(bid or "").strip())
    if not key or not isinstance(profile_dict, dict):
        return
    now_ts = time.time() if fresh else (time.time() - _PLAYER_CACHE_FRESH_TTL - 1)
    with _PLAYER_CACHE_LOCK:
        _load_player_cache_once()
        _PLAYER_CACHE_REV += 1
        _PLAYER_CACHE_MEM[key] = {
            "cached_at": now_ts,
            "profile": profile_dict
        }
        if len(_PLAYER_CACHE_MEM) > _PLAYER_CACHE_MAX_ITEMS:
            ordered = sorted(
                _PLAYER_CACHE_MEM.items(),
                key=lambda kv: float(kv[1].get("cached_at") or 0),
                reverse=True
            )[:_PLAYER_CACHE_MAX_ITEMS]
            _PLAYER_CACHE_MEM.clear()
            _PLAYER_CACHE_MEM.update(ordered)
        snapshot = dict(_PLAYER_CACHE_MEM)
    _atomic_write_json(PLAYER_CACHE_FILE, snapshot)

def _invalidate_cached_player(bid):
    global _PLAYER_CACHE_REV
    key = re.sub(r"\D+", "", str(bid or "").strip())
    if not key:
        return
    with _PLAYER_CACHE_LOCK:
        _load_player_cache_once()
        if _PLAYER_CACHE_MEM.pop(key, None) is not None:
            _PLAYER_CACHE_REV += 1


# ================= ROBUSTER BRAWLHALLA v1 API-CLIENT (HTTP/2 + KEEP-ALIVE + THROTTLE) =================
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate",
    "Cache-Control": "no-cache"
}

_HTML_BROWSER_HEADERS = {
    "User-Agent": _BROWSER_HEADERS["User-Agent"],
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate",
    "Cache-Control": "no-cache",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1"
}

def _find_native_curl():
    if sys.platform.startswith("win"):
        sys_root = os.environ.get("SystemRoot", r"C:\Windows")
        sys_curl = os.path.join(sys_root, "System32", "curl.exe")
        if os.path.isfile(sys_curl):
            return sys_curl
        found = shutil.which("curl.exe")
        if found:
            return found
    return shutil.which("curl")

def _decompress_http_body(raw_bytes, encoding_hdr=""):
    if not raw_bytes:
        return raw_bytes
    enc = (encoding_hdr or "").lower()
    if "gzip" in enc or (len(raw_bytes) >= 2 and raw_bytes[:2] == b"\x1f\x8b"):
        try:
            return gzip.decompress(raw_bytes)
        except Exception:
            pass
    if "deflate" in enc:
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                return zlib.decompress(raw_bytes, wbits)
            except Exception:
                pass
    return raw_bytes

def _extract_api_error_detail(raw_bytes, status_code=0):
    """Extrahiert eine kurze, lesbare Fehlermeldung aus API-JSON- oder Text-Fehlerantworten."""
    if not raw_bytes:
        return ""
    try:
        txt = raw_bytes[:2048].decode("utf-8", errors="replace").strip()
    except Exception:
        return ""
    if not txt:
        return ""
    if txt.startswith("{") or txt.startswith("["):
        try:
            obj = json.loads(txt)
            if isinstance(obj, dict):
                for k in ("message", "error", "detail", "reason", "statusMessage"):
                    v = obj.get(k)
                    if isinstance(v, str) and v.strip():
                        return v.strip()[:140]
                    if isinstance(v, dict):
                        for sk in ("message", "detail", "error"):
                            sv = v.get(sk)
                            if isinstance(sv, str) and sv.strip():
                                return sv.strip()[:140]
        except Exception:
            pass
    low = txt.lower()
    if "<html" in low or "<!doctype" in low or "<head" in low:
        return ""
    single = re.sub(r"\s+", " ", txt).strip()
    return single[:140]

def _split_curl_headers_and_body(raw_bytes):
    """Trennt bei curl -i alle HTTP-Header-Blöcke (inkl. Redirects/100-Continue) sauber vom Body."""
    buf = raw_bytes or b""
    headers = {}
    for _ in range(8):
        if not buf.startswith(b"HTTP/"):
            break
        sep_idx = buf.find(b"\r\n\r\n")
        sep_len = 4
        nl_idx = buf.find(b"\n\n")
        if nl_idx != -1 and (sep_idx == -1 or nl_idx < sep_idx):
            sep_idx = nl_idx
            sep_len = 2
        if sep_idx == -1:
            break
        hdr_block = buf[:sep_idx].decode("iso-8859-1", errors="replace")
        buf = buf[sep_idx + sep_len:]
        lines = [ln.strip("\r") for ln in hdr_block.splitlines() if ln.strip()]
        status_line = lines[0] if lines else ""
        cur_headers = {}
        for ln in lines[1:]:
            if ":" in ln:
                hk, hv = ln.split(":", 1)
                cur_headers[hk.strip().lower()] = hv.strip()
        headers = cur_headers
        m_code = re.match(r"^HTTP/\S+\s+(\d{3})", status_line)
        code = int(m_code.group(1)) if m_code else 0
        # Nur nach 1xx, 3xx oder Proxy-CONNECT weiter nach Folge-Headern suchen
        if code in (100, 101, 102, 103, 301, 302, 303, 307, 308) or (code == 200 and "connection established" in status_line.lower()):
            continue
        break
    return headers, buf

def _build_http_error(url, status_code, headers_dict, raw_body):
    he_hdrs = http.client.HTTPMessage()
    for hk, hv in (headers_dict or {}).items():
        try:
            he_hdrs[str(hk)] = str(hv)
        except Exception:
            pass
    detail = _extract_api_error_detail(raw_body, status_code)
    msg = f"HTTP {status_code}: {detail}" if detail else f"HTTP {status_code}"
    he = urllib.error.HTTPError(url, int(status_code), msg, he_hdrs, None)
    he.api_detail = detail
    return he

def _extract_region_rank(data, region=""):
    """Liest den regionalen Rang aus Brawlhalla v1 (region_rank oder region_ranks)."""
    if not isinstance(data, dict):
        return 0
    for k in ("region_rank", "regional_rank", "regionRank", "regionalRank"):
        v = data.get(k)
        if v is not None:
            try:
                iv = int(v)
                if iv > 0:
                    return iv
            except Exception:
                pass
    rr = data.get("region_ranks") or data.get("regionRanks")
    reg_u = str(region or data.get("region") or "").strip().upper()
    if isinstance(rr, dict) and rr:
        if reg_u:
            for rk, rv in rr.items():
                if str(rk).strip().upper() == reg_u:
                    try:
                        iv = int(rv.get("rank") if isinstance(rv, dict) else rv)
                        if iv > 0:
                            return iv
                    except Exception:
                        pass
        for rv in rr.values():
            try:
                iv = int(rv.get("rank") if isinstance(rv, dict) else rv)
                if iv > 0:
                    return iv
            except Exception:
                pass
    elif isinstance(rr, list) and rr:
        for item in rr:
            if not isinstance(item, dict):
                continue
            item_reg = str(item.get("region") or "").strip().upper()
            if not reg_u or item_reg == reg_u:
                try:
                    iv = int(item.get("rank") or item.get("region_rank") or 0)
                    if iv > 0:
                        return iv
                except Exception:
                    pass
    return 0


class _IPv4HTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection mit IPv4-Vorrang (umgeht fehlerhafte DS-Lite/IPv6-Routen) bei korrektem SNI."""
    def connect(self):
        sock = None
        last_err = None
        try:
            infos = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
        except OSError:
            infos = []
        if not infos:
            try:
                infos = socket.getaddrinfo(self.host, self.port, socket.AF_UNSPEC, socket.SOCK_STREAM)
            except OSError as ex:
                raise ex
        for af, socktype, proto, _, sa in infos:
            try:
                s = socket.socket(af, socktype, proto)
                if self.timeout is not None:
                    s.settimeout(self.timeout)
                s.connect(sa)
                sock = s
                break
            except OSError as ex:
                last_err = ex
                try:
                    s.close()
                except Exception:
                    pass
        if sock is None:
            raise last_err or OSError(f"Verbindung zu {self.host}:{self.port} fehlgeschlagen")
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _BrawlhallaV1Client:
    """
    Zentraler, blockierungsfreier HTTP-Client für api.brawlhalla.com/v1 & externe Fallbacks:
    1) Lock-freies adaptives Slot-Throttling (time.sleep() blockiert keine parallelen Abfragen mehr!)
    2) Single-Flight-Deduplizierung (parallele identische Anfragen teilen sich 1 Request)
    3) 20-Sekunden-RAM-Response-Cache für identische URLs (außer bei force_refresh=True)
    4) Dual-Transport mit gezieltem Auto-Switch (nur bei echten Transport-/5xx-Fehlern, NICHT bei 404):
       - Windows-natives curl.exe (HTTP/2 + Schannel TLS + vollständiges Header-/Retry-After-Parsing)
       - Thread-sicheres HTTPS Keep-Alive Connection-Checkout mit IPv4-Vorrang & Browser-Headern
    """
    def __init__(self):
        self._slot_lock = threading.Lock()
        self._ext_slot_lock = threading.Lock()
        self._conn_lock = threading.Lock()
        self._meta_lock = threading.Lock()
        self._conn_pool = {}       # (scheme, host, port) -> list[(conn, last_used)]
        self._ssl_ctx = ssl.create_default_context()
        self._curl_path = _find_native_curl()
        self._curl_disabled = not bool(self._curl_path)
        self._preferred_transport = "curl" if (sys.platform.startswith("win") and self._curl_path) else "keepalive"
        self._next_slot_ts = 0.0
        self._ext_next_slot_ts = 0.0
        self._min_interval = 0.32
        self._cooldown_until = 0.0
        self._success_streak = 0
        self._url_cache = {}       # url -> (ts, parsed_json, transport_label)
        self._url_cache_ttl = 20.0
        self._inflight = {}        # url -> {"event": Event, "result": None, "error": None, "transport": ""}
        self.last_transport = ""
        self.stats = {"ok": 0, "cache_hits": 0, "dedup_hits": 0, "retries": 0, "switches": 0, "errors": 0}

    def cooldown_remaining(self):
        with self._slot_lock:
            return max(0.0, self._cooldown_until - time.monotonic())

    def is_rate_limited(self):
        return self.cooldown_remaining() > 0.1

    def _close_conn_obj(self, conn):
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass

    def _checkout_conn(self, scheme, host, port, timeout):
        key = (scheme, host, port)
        now_m = time.monotonic()
        with self._conn_lock:
            bucket = self._conn_pool.get(key)
            while bucket:
                conn, last_used = bucket.pop()
                if (now_m - last_used) < 25.0 and conn.sock is not None:
                    try:
                        conn.sock.settimeout(timeout)
                        conn.timeout = timeout
                        return conn, True
                    except Exception:
                        self._close_conn_obj(conn)
                else:
                    self._close_conn_obj(conn)
        if scheme == "https":
            conn = _IPv4HTTPSConnection(host, port, timeout=timeout, context=self._ssl_ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
        return conn, False

    def _return_conn(self, key, conn):
        now_m = time.monotonic()
        with self._conn_lock:
            bucket = self._conn_pool.setdefault(key, [])
            if len(bucket) < 3:
                bucket.append((conn, now_m))
                return
        self._close_conn_obj(conn)

    def _request_keepalive_raw(self, url, timeout=9, extra_headers=None):
        cur_url = url
        for _hop in range(5):
            p = urllib.parse.urlparse(cur_url)
            scheme = (p.scheme or "https").lower()
            host = p.hostname
            port = p.port or (443 if scheme == "https" else 80)
            path_q = (p.path or "/") + (f"?{p.query}" if p.query else "")
            key = (scheme, host, port)

            hdrs = dict(extra_headers if extra_headers is not None else _BROWSER_HEADERS)
            hdrs["Host"] = p.netloc or host
            hdrs["Connection"] = "keep-alive"

            resp_status = None
            resp_headers = {}
            raw_body = b""
            for conn_try in range(2):
                conn, was_reused = self._checkout_conn(scheme, host, port, timeout)
                try:
                    conn.request("GET", path_q, headers=hdrs)
                    resp = conn.getresponse()
                    raw_body = resp.read()
                    resp_status = int(resp.status)
                    resp_headers = {k.lower(): v for k, v in resp.getheaders()}
                    if resp_headers.get("connection", "").lower() == "close":
                        self._close_conn_obj(conn)
                    else:
                        self._return_conn(key, conn)
                    break
                except (http.client.RemoteDisconnected, http.client.BadStatusLine, http.client.CannotSendRequest,
                        http.client.ResponseNotReady, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    self._close_conn_obj(conn)
                    if conn_try == 0:
                        continue
                    raise
                except (TimeoutError, socket.timeout, OSError):
                    self._close_conn_obj(conn)
                    if was_reused and conn_try == 0:
                        continue
                    raise
                except Exception:
                    self._close_conn_obj(conn)
                    raise

            if resp_status in (301, 302, 303, 307, 308) and resp_headers.get("location"):
                cur_url = urllib.parse.urljoin(cur_url, resp_headers["location"])
                continue

            decoded_bytes = _decompress_http_body(raw_body, resp_headers.get("content-encoding", ""))
            if resp_status >= 400:
                raise _build_http_error(cur_url, resp_status, resp_headers, decoded_bytes)
            return resp_status, resp_headers, decoded_bytes
        raise RuntimeError("Zu viele HTTP-Weiterleitungen")

    def _request_keepalive_once(self, url, timeout=9):
        _, _, decoded_bytes = self._request_keepalive_raw(url, timeout=timeout)
        text = decoded_bytes.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("Leere API-Antwort")
        return json.loads(text)

    def _request_curl_raw(self, url, timeout=9, extra_headers=None):
        if self._curl_disabled or not self._curl_path:
            raise RuntimeError("curl nicht verfügbar")
        marker = b"\n__BH_HTTP_CODE__:"
        hdr_src = extra_headers if extra_headers is not None else _BROWSER_HEADERS
        cmd = [
            self._curl_path,
            "-sS",
            "-i",
            "-L",
            "--http2",
            "--compressed",
            "--ipv4",
            "--connect-timeout", str(max(2, min(6, int(timeout)))),
            "--max-time", str(max(4, int(timeout) + 1)),
        ]
        for hk, hv in hdr_src.items():
            if hk.lower() in ("accept-encoding", "host", "connection"):
                continue
            cmd.extend(["-H", f"{hk}: {hv}"])
        cmd.extend(["-w", "\n__BH_HTTP_CODE__:%{http_code}", url])
        kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "timeout": max(5, int(timeout) + 3)
        }
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = 0x08000000
        try:
            proc = subprocess.run(cmd, **kwargs)
        except FileNotFoundError:
            self._curl_disabled = True
            raise RuntimeError("curl.exe nicht gefunden")

        out = proc.stdout or b""
        idx = out.rfind(marker)
        if proc.returncode != 0 and idx == -1:
            if proc.returncode == 2:
                self._curl_disabled = True
            err_txt = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise ConnectionError(err_txt or f"curl Fehlercode {proc.returncode}")

        if idx == -1:
            raise ValueError("Ungültige curl-Antwort")

        raw_payload = out[:idx]
        code_raw = out[idx + len(marker):].strip().decode("ascii", errors="ignore")
        try:
            status_code = int(code_raw)
        except Exception:
            status_code = 0

        if status_code <= 0:
            err_txt = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise ConnectionError(err_txt or "Keine HTTP-Antwort von curl")

        resp_headers, body_bytes = _split_curl_headers_and_body(raw_payload)
        if status_code >= 400:
            raise _build_http_error(url, status_code, resp_headers, body_bytes)
        return status_code, resp_headers, body_bytes

    def _request_curl_once(self, url, timeout=9):
        _, _, body_bytes = self._request_curl_raw(url, timeout=timeout)
        text = body_bytes.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("Leere API-Antwort")
        return json.loads(text)

    def _wait_throttle_slot(self):
        """Reserviert atomar den nächsten Zeit-Slot und schläft AUSSERHALB des Locks."""
        with self._slot_lock:
            now = time.monotonic()
            target = max(now, self._cooldown_until, self._next_slot_ts)
            self._next_slot_ts = target + self._min_interval
            delay = target - now
        if delay > 0:
            time.sleep(min(delay, 6.0))

    def _wait_ext_slot(self, min_gap=0.45):
        with self._ext_slot_lock:
            now = time.monotonic()
            target = max(now, self._ext_next_slot_ts)
            self._ext_next_slot_ts = target + min_gap
            delay = target - now
        if delay > 0:
            time.sleep(min(delay, 3.0))

    def _has_alt_transport(self, cur):
        if cur == "curl":
            return True
        return (not self._curl_disabled) and bool(self._curl_path)

    def _other_transport(self, cur):
        return "keepalive" if cur == "curl" else "curl"

    def get_text(self, url, timeout=7, retries=1, extra_headers=None):
        """Gedrosselter Text-/HTML-Abruf für externe Fallbacks (getrennt vom v1-API-Cooldown)."""
        hdrs = extra_headers if extra_headers is not None else _HTML_BROWSER_HEADERS
        transport = self._preferred_transport
        if transport == "curl" and (self._curl_disabled or not self._curl_path):
            transport = "keepalive"
        max_attempts = max(1, int(retries))
        last_exc = None
        for attempt in range(max_attempts):
            self._wait_ext_slot()
            try:
                if transport == "curl":
                    status, resp_hdrs, body = self._request_curl_raw(url, timeout=timeout, extra_headers=hdrs)
                    return status, resp_hdrs, body.decode("utf-8", errors="replace"), "HTTP/2"
                else:
                    status, resp_hdrs, body = self._request_keepalive_raw(url, timeout=timeout, extra_headers=hdrs)
                    return status, resp_hdrs, body.decode("utf-8", errors="replace"), "Keep-Alive"
            except urllib.error.HTTPError as he:
                last_exc = he
                code = int(getattr(he, "code", 0) or 0)
                if code in (400, 403, 404, 429) or attempt >= max_attempts - 1:
                    raise
                if self._has_alt_transport(transport):
                    transport = self._other_transport(transport)
                time.sleep(0.35)
            except Exception as ex:
                last_exc = ex
                if attempt >= max_attempts - 1:
                    raise
                if self._has_alt_transport(transport):
                    transport = self._other_transport(transport)
                time.sleep(0.35)
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Externer Abruf fehlgeschlagen")

    def get_json(self, url, timeout=9, retries=3, retry_on_404=False, force_refresh=False):
        # 1) Kurzzeit-RAM-Cache prüfen (spart Doppelabfragen binnen 20 s)
        if not force_refresh:
            with self._meta_lock:
                c_ent = self._url_cache.get(url)
                if c_ent and (time.monotonic() - c_ent[0]) < self._url_cache_ttl:
                    self.stats["cache_hits"] += 1
                    self.last_transport = c_ent[2]
                    return c_ent[1]

        # 2) Single-Flight-Deduplizierung (parallele Requests auf dieselbe URL teilen sich 1 Abruf)
        owner = False
        with self._meta_lock:
            flight = self._inflight.get(url)
            if flight is None:
                flight = {"event": threading.Event(), "result": None, "error": None, "transport": ""}
                self._inflight[url] = flight
                owner = True
            else:
                self.stats["dedup_hits"] += 1

        if not owner:
            flight["event"].wait(timeout=max(10, int(timeout) * 2))
            if flight["error"] is not None:
                raise flight["error"]
            if flight["result"] is not None:
                self.last_transport = flight["transport"]
                return flight["result"]
            raise TimeoutError("Single-Flight-Abruf abgelaufen")

        try:
            data, t_label = self._execute_with_retries(
                url, timeout=timeout, retries=retries, retry_on_404=retry_on_404
            )
            with self._meta_lock:
                self._url_cache[url] = (time.monotonic(), data, t_label)
                if len(self._url_cache) > 120:
                    oldest = sorted(self._url_cache.items(), key=lambda kv: kv[1][0])[:30]
                    for k, _ in oldest:
                        self._url_cache.pop(k, None)
                self.last_transport = t_label
                self.stats["ok"] += 1
            flight["result"] = data
            flight["transport"] = t_label
            return data
        except Exception as ex:
            with self._meta_lock:
                self.stats["errors"] += 1
            flight["error"] = ex
            raise
        finally:
            flight["event"].set()
            with self._meta_lock:
                self._inflight.pop(url, None)

    def _execute_with_retries(self, url, timeout=9, retries=3, retry_on_404=False):
        max_attempts = max(1, int(retries))
        with self._meta_lock:
            transport = self._preferred_transport
        if transport == "curl" and (self._curl_disabled or not self._curl_path):
            transport = "keepalive"

        last_exc = None
        for attempt in range(max_attempts):
            self._wait_throttle_slot()
            try:
                if transport == "curl":
                    data = self._request_curl_once(url, timeout=timeout)
                    t_label = "HTTP/2"
                else:
                    data = self._request_keepalive_once(url, timeout=timeout)
                    t_label = "Keep-Alive"
                # Erfolg: adaptiven Abstand langsam wieder normalisieren & funktionierenden Transport merken
                with self._slot_lock:
                    self._success_streak += 1
                    if self._success_streak >= 3 and self._min_interval > 0.32:
                        self._min_interval = max(0.32, round(self._min_interval - 0.12, 2))
                with self._meta_lock:
                    if transport != self._preferred_transport:
                        self._preferred_transport = transport
                return data, t_label
            except urllib.error.HTTPError as he:
                last_exc = he
                with self._slot_lock:
                    self._success_streak = 0
                code = int(getattr(he, "code", 0) or 0)
                is_last = (attempt >= max_attempts - 1)

                if code == 404:
                    # 404 ist eine inhaltliche Server-Antwort -> KEIN sinnloser Transport-Wechsel!
                    if retry_on_404 and not is_last:
                        with self._meta_lock:
                            self.stats["retries"] += 1
                        time.sleep(min(3.0, 1.1 * (attempt + 1)))
                        continue
                    raise

                if code == 429:
                    ra = he.headers.get("Retry-After") if he.headers else None
                    try:
                        wait_s = min(8.0, max(1.5, float(ra))) if ra else (1.8 * (attempt + 1))
                    except Exception:
                        wait_s = 1.8 * (attempt + 1)
                    with self._slot_lock:
                        self._min_interval = min(1.8, round(self._min_interval + 0.35, 2))
                        self._cooldown_until = max(self._cooldown_until, time.monotonic() + wait_s)
                    if not is_last:
                        with self._meta_lock:
                            self.stats["retries"] += 1
                        continue
                    raise

                if code in (403, 500, 502, 503, 504, 520, 522, 524) and not is_last:
                    with self._meta_lock:
                        self.stats["retries"] += 1
                        if self._has_alt_transport(transport):
                            transport = self._other_transport(transport)
                            self.stats["switches"] += 1
                    time.sleep(0.55 * (attempt + 1))
                    continue
                raise
            except Exception as ex:
                last_exc = ex
                with self._slot_lock:
                    self._success_streak = 0
                is_last = (attempt >= max_attempts - 1)
                if not is_last:
                    with self._meta_lock:
                        self.stats["retries"] += 1
                        if self._has_alt_transport(transport):
                            transport = self._other_transport(transport)
                            self.stats["switches"] += 1
                    time.sleep(0.45 * (attempt + 1))
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("API-Abruf fehlgeschlagen")

    def close_all(self):
        with self._conn_lock:
            for key in list(self._conn_pool.keys()):
                bucket = self._conn_pool.pop(key, [])
                for conn, _ in bucket:
                    self._close_conn_obj(conn)


_BH_API_CLIENT = _BrawlhallaV1Client()


def _http_get_json_v1(url, timeout=9, retries=3, retry_on_404=False, force_refresh=False):
    """Zentraler JSON-Abruf für die Brawlhalla API v1 (HTTP/2 + Keep-Alive + Throttle + Single-Flight)."""
    return _BH_API_CLIENT.get_json(
        url,
        timeout=timeout,
        retries=retries,
        retry_on_404=retry_on_404,
        force_refresh=force_refresh
    )


def _fetch_brawlhalla_v1_ranked_1v1_detailed(brawlhalla_id, retry_on_404=False, force_refresh=False, retries=None):
    """
    Interne Ranked-1v1-Abfrage mit sauberer Trennung:
      - kind='ok'         : Daten vorhanden (rating > 0)
      - kind='unranked'   : HTTP 404 (http_status=404) oder 200 OK ohne Rating (http_status=200)
      - kind='rate_limit' : HTTP 429
      - kind='error'      : Netzwerkfehler / Timeout / 5xx
    """
    bid = re.sub(r"\D+", "", str(brawlhalla_id or "").strip())
    if not bid:
        return None, "Bitte eine gültige numerische Brawlhalla ID eingeben.", "invalid"
    url = f"https://api.brawlhalla.com/v1/player/stats?brawlhalla_id={urllib.parse.quote(bid)}&mode=ranked_1v1"
    eff_retries = int(retries) if retries is not None else 2
    try:
        root = _http_get_json_v1(
            url,
            timeout=9,
            retries=eff_retries,
            retry_on_404=retry_on_404,
            force_refresh=force_refresh
        )
        if not isinstance(root, dict) or not root:
            return {"brawlhalla_id": bid, "http_status": 200}, "Keine Ranked-1v1-Daten für diese Brawlhalla ID gefunden.", "unranked"
        data = _extract_ranked_1v1_dict(root) or root
        rating = int(data.get("rating") or 0)
        peak = int(data.get("peak_rating") or rating)
        tier = str(data.get("tier") or (elo_to_detailed_rank_tier(rating) if rating > 0 else "")).strip()
        region = str(data.get("region") or root.get("region") or "").strip()
        global_rank = int(data.get("global_rank") or root.get("global_rank") or 0)
        region_rank = _extract_region_rank(data, region) or _extract_region_rank(root, region)
        games = int(data.get("games") or 0)
        wins = int(data.get("wins") or 0)
        name = str(data.get("name") or root.get("name") or "").strip()
        if rating <= 0 and peak <= 0 and games == 0:
            return {
                "brawlhalla_id": bid,
                "name": name,
                "rating": 0,
                "peak_rating": 0,
                "tier": "Unranked",
                "region": region,
                "global_rank": 0,
                "region_rank": 0,
                "games": 0,
                "wins": 0,
                "http_status": 200
            }, None, "unranked"
        return {
            "brawlhalla_id": bid,
            "name": name,
            "rating": rating,
            "peak_rating": peak,
            "tier": tier or (elo_to_detailed_rank_tier(rating) if rating > 0 else "Unranked"),
            "region": region,
            "global_rank": global_rank,
            "region_rank": region_rank,
            "games": games,
            "wins": wins,
            "http_status": 200
        }, None, "ok"
    except urllib.error.HTTPError as he:
        api_det = str(getattr(he, "api_detail", "") or "").strip()
        det_suffix = f" ({api_det})" if api_det else ""
        if he.code == 404:
            return {"brawlhalla_id": bid, "http_status": 404, "api_detail": api_det}, f"Keine Ranked-1v1-Daten für diese Brawlhalla ID gefunden{det_suffix}.", "unranked"
        if he.code == 429:
            return {"brawlhalla_id": bid, "http_status": 429, "api_detail": api_det}, f"API-Limit kurzzeitig erreicht (HTTP 429){det_suffix}. Bitte kurz warten und erneut versuchen.", "rate_limit"
        return {"brawlhalla_id": bid, "http_status": int(he.code or 0), "api_detail": api_det}, f"Brawlhalla API-Fehler (HTTP {he.code}){det_suffix}.", "error"
    except Exception as ex:
        return None, f"Verbindungsfehler zur Brawlhalla API: {ex}", "error"


def fetch_brawlhalla_v1_ranked_1v1(brawlhalla_id, retry_on_404=False, force_refresh=False):
    """Ruft Ranked 1v1 Elo, Peak, Tier & Region über die keylose Brawlhalla API v1 ab."""
    info, err, kind = _fetch_brawlhalla_v1_ranked_1v1_detailed(
        brawlhalla_id, retry_on_404=retry_on_404, force_refresh=force_refresh
    )
    if kind == "ok" and info:
        return info, None
    if kind == "unranked" and info and info.get("name"):
        return info, None
    return None, err or "Keine Ranked-1v1-Daten für diese Brawlhalla ID gefunden."


_PLAYER_GUILD_CACHE = {}  # bid -> (ts, clan_name)
_PLAYER_GUILD_DETAILS = {}  # bid -> {"rank", "personal_xp", "personal_xp_this_week", "join_date", "guild_id"}


def _extract_guild_details(data):
    """Rang im Clan, Clan-XP und Beitrittsdatum aus /v1/player/guild."""
    g = data.get("guild") if isinstance(data, dict) else None
    if not isinstance(g, dict):
        return {}
    out = {
        "rank": str(g.get("rank") or "").strip(),
        "personal_xp": _safe_int(g.get("personal_xp"), 0),
        "personal_xp_this_week": _safe_int(g.get("personal_xp_this_week"), 0),
        "join_date": _safe_int(g.get("join_date"), 0),
        "guild_id": _safe_int(g.get("guild_id"), 0),
    }
    return out if (out["rank"] or out["personal_xp"]) else {}


def get_cached_guild_details(brawlhalla_id):
    bid = re.sub(r"\D+", "", str(brawlhalla_id or ""))
    with _PLAYER_GUILD_LOCK:
        return dict(_PLAYER_GUILD_DETAILS.get(bid) or {})
_PLAYER_GUILD_TTL = 1800  # 30 Minuten Cache (inkl. bestätigtem 'kein Clan' bei 404)
_PLAYER_GUILD_LOCK = threading.Lock()


def _extract_clan_name_from_payload(data):
    """Extrahiert Clan-/Gilden-Namen aus Brawlhalla API v1 (/v1/player/guild, /v1/player/stats) oder Corehalla."""
    if not isinstance(data, dict):
        return ""
    containers = [data]
    for k in ("guild", "clan", "data", "player", "stats"):
        sub = data.get(k)
        if isinstance(sub, dict):
            containers.append(sub)
            for sk in ("guild", "clan"):
                ssub = sub.get(sk)
                if isinstance(ssub, dict):
                    containers.append(ssub)
    for c in containers:
        for fk in ("guild_name", "guildName", "clan_name", "clanName"):
            val = c.get(fk)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for obj_k in ("guild", "clan"):
            ov = c.get(obj_k)
            if isinstance(ov, dict):
                for fk in ("guild_name", "guildName", "clan_name", "clanName", "name"):
                    val = ov.get(fk)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
            elif isinstance(ov, str) and ov.strip():
                return ov.strip()
    return ""


def fetch_brawlhalla_v1_player_guild(brawlhalla_id, force_refresh=False):
    """
    Ruft den aktuellen Clan / die Gilde eines Spielers über GET /v1/player/guild?brawlhalla_id=<id> ab.
    Rückgabe: (clan_name: str, checked: bool).
    - 30-Minuten-Cache für Treffer und bestätigtes 'kein Clan' (HTTP 404).
    - Überspringt bei aktivem 429-Cooldown, damit Spielerprofile immer schnell laden.
    """
    bid = re.sub(r"\D+", "", str(brawlhalla_id or "").strip())
    if not bid or not bid.isdigit():
        return "", False
    now_ts = time.time()
    prev_name = ""
    with _PLAYER_GUILD_LOCK:
        hit = _PLAYER_GUILD_CACHE.get(bid)
        if hit:
            prev_name = str(hit[1] or "")
            if not force_refresh and (now_ts - hit[0]) < _PLAYER_GUILD_TTL:
                return prev_name, True
    if not force_refresh and _BH_API_CLIENT.is_rate_limited():
        return prev_name, False
    url = f"https://api.brawlhalla.com/v1/player/guild?brawlhalla_id={urllib.parse.quote(bid)}"
    try:
        data = _http_get_json_v1(
            url,
            timeout=6,
            retries=1,
            retry_on_404=False,
            force_refresh=force_refresh,
        )
        cname = _extract_clan_name_from_payload(data) if isinstance(data, dict) else ""
        details = _extract_guild_details(data) if cname else {}
        with _PLAYER_GUILD_LOCK:
            _PLAYER_GUILD_CACHE[bid] = (time.time(), cname)
            if details:
                _PLAYER_GUILD_DETAILS[bid] = details
            else:
                _PLAYER_GUILD_DETAILS.pop(bid, None)
            if len(_PLAYER_GUILD_CACHE) > 160:
                oldest = sorted(_PLAYER_GUILD_CACHE.items(), key=lambda kv: kv[1][0])[:40]
                for k, _ in oldest:
                    _PLAYER_GUILD_CACHE.pop(k, None)
        return cname, True
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        if code == 404:
            with _PLAYER_GUILD_LOCK:
                _PLAYER_GUILD_CACHE[bid] = (time.time(), "")
                _PLAYER_GUILD_DETAILS.pop(bid, None)
            return "", True
        return prev_name, False
    except Exception:
        return prev_name, False


# ================= AUTOMATISCHER COREHALLA-FALLBACK (BEI v1-404) =================
_COREHALLA_LOCK = threading.Lock()
_COREHALLA_COOLDOWN_UNTIL = 0.0
_COREHALLA_LAST_ERR = ""
_PLAYER_NOT_FOUND_CACHE = {}    # bid -> (ts, err_msg, diag_text)
_PLAYER_NOT_FOUND_TTL = 20.0    # v0.93: nur noch 20 s – die API meldet 404 oft nur kurzzeitig (Spieler wird serverseitig erst geladen)


def _safe_int(val, default=0):
    try:
        if val is None or isinstance(val, bool):
            return default
        if isinstance(val, (int, float)):
            return int(val)
        s = re.sub(r"[^\d\-]", "", str(val).strip())
        return int(s) if s and s != "-" else default
    except Exception:
        return default


def _extract_balanced_json_objects(text, anchor_pattern, max_hits=12):
    """Extrahiert aus beliebigen Skript-/RSC-Strings vollständige JSON-Objekte rund um einen Schlüssel."""
    objs = []
    if not text:
        return objs
    seen_spans = set()
    for m in re.finditer(anchor_pattern, text):
        if len(objs) >= max_hits:
            break
        pos = m.start()
        # Rückwärts zur umschließenden '{'
        depth = 0
        start = -1
        scan_lo = max(0, pos - 4000)
        for i in range(pos, scan_lo - 1, -1):
            ch = text[i]
            if ch == "}":
                depth += 1
            elif ch == "{":
                if depth == 0:
                    start = i
                    break
                depth -= 1
        if start == -1:
            continue
        # Vorwärts bis zur passenden '}'
        depth = 0
        in_str = False
        esc = False
        end = -1
        scan_hi = min(len(text), start + 120000)
        for j in range(start, scan_hi):
            ch = text[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        if end == -1 or (start, end) in seen_spans:
            continue
        seen_spans.add((start, end))
        try:
            parsed = json.loads(text[start:end])
            if isinstance(parsed, dict):
                objs.append(parsed)
        except Exception:
            continue
    return objs


def _score_corehalla_player_dict(d, bid):
    if not isinstance(d, dict):
        return -1
    score = 0
    bid_s = str(bid)
    for id_k in ("brawlhalla_id", "brawlhallaId", "id"):
        if str(d.get(id_k) or "").strip() == bid_s:
            score += 6
            break
    if isinstance(d.get("name"), str) and d.get("name").strip():
        score += 3
    for k in ("rating", "peak_rating", "peakRating", "tier", "region", "level", "xp", "games", "wins", "legends", "ranked", "ranked_1v1", "stats"):
        if k in d and d.get(k) not in (None, "", []):
            score += 2
    if isinstance(d.get("legends"), list) and d["legends"]:
        score += 4
    return score


def _walk_find_player_dicts(obj, bid, out_list, depth=0):
    if depth > 10 or obj is None:
        return
    if isinstance(obj, dict):
        sc = _score_corehalla_player_dict(obj, bid)
        if sc >= 5:
            out_list.append((sc, obj))
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk_find_player_dicts(v, bid, out_list, depth + 1)
    elif isinstance(obj, list):
        for item in obj[:120]:
            if isinstance(item, (dict, list)):
                _walk_find_player_dicts(item, bid, out_list, depth + 1)


def _normalize_corehalla_player_payload(merged, bid):
    """Wandelt geparste Corehalla-Daten in das einheitliche Tracker-Profil-Format um."""
    rk_sub = {}
    for k in ("ranked_1v1", "ranked1v1", "ranked", "rankedStats", "ranked_stats"):
        v = merged.get(k)
        if isinstance(v, dict):
            rk_sub = v
            break
    st_sub = {}
    for k in ("stats", "player", "general", "overall", "account"):
        v = merged.get(k)
        if isinstance(v, dict):
            st_sub = v
            break

    def _pick(*keys):
        for src_d in (merged, st_sub, rk_sub):
            for k in keys:
                val = src_d.get(k)
                if val not in (None, ""):
                    return val
        return None

    def _pick_rk(*keys):
        for src_d in (rk_sub, merged, st_sub):
            for k in keys:
                val = src_d.get(k)
                if val not in (None, ""):
                    return val
        return None

    name = str(_pick("name", "playerName", "player_name", "username") or "").strip()
    level = _safe_int(_pick("level"), 0)
    xp = _safe_int(_pick("xp"), 0)

    clan_name = (
        _extract_clan_name_from_payload(merged)
        or _extract_clan_name_from_payload(st_sub)
        or _extract_clan_name_from_payload(rk_sub)
        or str(_pick("clan_name", "clanName", "guild_name", "guildName") or "").strip()
    )

    r_rating = _safe_int(_pick_rk("rating", "elo", "current_rating"), 0)
    r_peak = _safe_int(_pick_rk("peak_rating", "peakRating", "peak_elo", "peak"), r_rating)
    if r_peak < r_rating:
        r_peak = r_rating
    r_tier = str(_pick_rk("tier", "rank_tier", "rankTier") or "").strip()
    if not r_tier:
        r_tier = elo_to_detailed_rank_tier(r_rating) if r_rating > 0 else "Unranked"
    r_region = str(_pick_rk("region") or "").strip().upper()
    if r_region not in ("US-E", "US-W", "EU", "SEA", "BRZ", "AUS", "JPN", "ME", "SA"):
        r_region = ""
    r_global = _safe_int(_pick_rk("global_rank", "globalRank", "rank"), 0)
    r_region_rank = (
        _extract_region_rank(rk_sub, r_region)
        or _extract_region_rank(merged, r_region)
        or _extract_region_rank(st_sub, r_region)
    )
    r_games = _safe_int(rk_sub.get("games") if rk_sub else merged.get("ranked_games"), 0)
    r_wins = _safe_int(rk_sub.get("wins") if rk_sub else merged.get("ranked_wins"), 0)
    if r_games == 0 and r_wins > 0:
        r_losses_raw = _safe_int(rk_sub.get("losses") if rk_sub else merged.get("ranked_losses"), 0)
        r_games = r_wins + r_losses_raw
    r_losses = max(0, r_games - r_wins)
    r_wr = (r_wins / r_games * 100.0) if r_games > 0 else 0.0

    raw_legends = None
    for src_d in (merged, st_sub, rk_sub):
        if isinstance(src_d.get("legends"), list) and src_d["legends"]:
            raw_legends = src_d["legends"]
            break
    raw_legends = raw_legends or []

    parsed_legends = []
    tot_kos = tot_falls = tot_suicides = tot_dmg_dealt = tot_dmg_taken = tot_matchtime = 0
    for lg in raw_legends:
        if not isinstance(lg, dict):
            continue
        lid = lg.get("legend_id") or lg.get("legendId") or lg.get("hero_id")
        lname = str(lg.get("legend_name_key") or lg.get("legendNameKey") or lg.get("legend_name") or lg.get("legendName") or lg.get("name") or "").strip()
        if lname:
            lname = lname.title()
        elif lid is not None:
            try:
                lname = get_legend_name(int(lid))
            except Exception:
                lname = f"Legende #{lid}"
        else:
            continue
        lg_games = _safe_int(lg.get("games"), 0)
        lg_wins = _safe_int(lg.get("wins"), 0)
        lg_losses = max(0, lg_games - lg_wins)
        lg_lvl = _safe_int(lg.get("level"), 0)
        lg_rating = _safe_int(lg.get("rating"), 0)
        lg_peak = _safe_int(lg.get("peak_rating") or lg.get("peakRating"), lg_rating)
        lg_kos = _safe_int(lg.get("kos"), 0)
        lg_falls = _safe_int(lg.get("falls"), 0)
        lg_suic = _safe_int(lg.get("suicides"), 0)
        lg_dmg_d = _safe_int(lg.get("damagedealt") or lg.get("damage_dealt") or lg.get("damageDealt"), 0)
        lg_dmg_t = _safe_int(lg.get("damagetaken") or lg.get("damage_taken") or lg.get("damageTaken"), 0)
        lg_time = _safe_int(lg.get("matchtime") or lg.get("match_time") or lg.get("matchTime"), 0)

        tot_kos += lg_kos
        tot_falls += lg_falls
        tot_suicides += lg_suic
        tot_dmg_dealt += lg_dmg_d
        tot_dmg_taken += lg_dmg_t
        tot_matchtime += lg_time

        if lg_games > 0 or lg_lvl > 0 or lg_rating > 0:
            parsed_legends.append({
                "name": lname,
                "level": lg_lvl,
                "games": lg_games,
                "wins": lg_wins,
                "losses": lg_losses,
                "winrate": (lg_wins / lg_games * 100.0) if lg_games > 0 else 0.0,
                "rating": lg_rating,
                "peak_rating": lg_peak,
                "kos": lg_kos,
                "damage_dealt": lg_dmg_d
            })

    parsed_legends.sort(key=lambda x: (-x["games"], -x["level"], -x["rating"]))

    ov_games = _safe_int(_pick("games", "total_games", "totalGames"), 0) or sum(x["games"] for x in parsed_legends) or r_games
    ov_wins = _safe_int(_pick("wins", "total_wins", "totalWins"), 0) or sum(x["wins"] for x in parsed_legends) or r_wins
    ov_losses = max(0, ov_games - ov_wins)
    ov_wr = (ov_wins / ov_games * 100.0) if ov_games > 0 else 0.0

    if tot_kos == 0:
        tot_kos = _safe_int(_pick("kos"), 0)
    if tot_falls == 0:
        tot_falls = _safe_int(_pick("falls"), 0)
    if tot_suicides == 0:
        tot_suicides = _safe_int(_pick("suicides"), 0)
    if tot_dmg_dealt == 0:
        tot_dmg_dealt = _safe_int(_pick("damagedealt", "damage_dealt", "damageDealt"), 0)

    avg_dmg = int(round(tot_dmg_dealt / ov_games)) if (ov_games > 0 and tot_dmg_dealt > 0) else 0
    kd_ratio = round(tot_kos / max(1, tot_falls), 2) if (tot_kos > 0 or tot_falls > 0) else 0.0
    hours_played = round(tot_matchtime / 3600.0, 1) if tot_matchtime > 0 else 0.0

    # Mindestens Name ODER relevante Spiel-/Ranked-Daten müssen vorhanden sein
    if not name and r_rating <= 0 and ov_games <= 0 and level <= 0 and not parsed_legends:
        return None

    try:
        ch_weapons, ch_weapons_meta = aggregate_api_weapon_stats(raw_legends)
    except Exception as wex:
        _log_error("Waffen-Statistik (Corehalla)", wex)
        ch_weapons, ch_weapons_meta = [], {"has_weapon_fields": False, "unmapped_legends": [], "extras": []}

    return {
        "brawlhalla_id": str(bid),
        "name": name or f"Spieler #{bid}",
        "level": level,
        "xp": xp,
        "clan_name": clan_name,
        "guild_checked": True,
        "ranked": {
            "rating": r_rating,
            "peak_rating": r_peak,
            "tier": r_tier,
            "region": r_region,
            "global_rank": r_global,
            "region_rank": r_region_rank,
            "games": r_games,
            "wins": r_wins,
            "losses": r_losses,
            "winrate": round(r_wr, 1)
        },
        "overall": {
            "games": ov_games,
            "wins": ov_wins,
            "losses": ov_losses,
            "winrate": round(ov_wr, 1),
            "kos": tot_kos,
            "falls": tot_falls,
            "suicides": tot_suicides,
            "kd_ratio": kd_ratio,
            "avg_dmg": avg_dmg,
            "hours_played": hours_played
        },
        "legends": parsed_legends[:10],
        "legends_total": len(parsed_legends),
        "weapons": ch_weapons,
        "weapons_meta": ch_weapons_meta,
        "from_cache": False,
        "stale_fallback": False,
        "cached_at": time.time(),
        "source": "Corehalla-Fallback",
        "transport": "Corehalla-Fallback",
        "notice": "Brawlhalla API v1 meldete HTTP 404 – Profildaten wurden automatisch über Corehalla geladen."
    }


def _parse_corehalla_player_html(html_text, bid):
    """
    Robuster Multi-Strategie-Parser für https://corehalla.com/stats/player/<id>:
      1) Next.js __NEXT_DATA__ JSON
      2) Next.js App Router RSC-Payloads (self.__next_f.push([...]))
      3) Eingebettete <script type="application/json">-Blöcke
      4) Meta-Tags (<title>, og:title, description) + sichtbare Stat-Angaben als Fallback
    """
    if not html_text or len(html_text) < 80:
        return None
    bid_s = re.sub(r"\D+", "", str(bid or "").strip())
    if not bid_s:
        return None

    candidates = []

    # Strategie 1: __NEXT_DATA__
    m_nd = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html_text, re.DOTALL | re.IGNORECASE)
    if m_nd:
        try:
            nd_obj = json.loads(m_nd.group(1).strip())
            _walk_find_player_dicts(nd_obj, bid_s, candidates)
        except Exception:
            pass

    # Strategie 2: Next.js App Router RSC chunks: self.__next_f.push([1,"..."])
    if not candidates and "__next_f" in html_text:
        rsc_parts = []
        for m_rsc in re.finditer(r'__next_f\.push\(\[\s*\d+\s*,\s*("(?:[^"\\]|\\.)*")\s*\]\)', html_text, re.DOTALL):
            try:
                decoded_chunk = json.loads(m_rsc.group(1))
                if isinstance(decoded_chunk, str):
                    rsc_parts.append(decoded_chunk)
            except Exception:
                continue
        if rsc_parts:
            rsc_blob = "".join(rsc_parts)
            for obj in _extract_balanced_json_objects(rsc_blob, r'"(?:brawlhalla_id|brawlhallaId|peak_rating|peakRating)"\s*:'):
                _walk_find_player_dicts(obj, bid_s, candidates)

    # Strategie 3: Generische JSON-Skript-Tags
    if not candidates:
        for m_js in re.finditer(r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>', html_text, re.DOTALL | re.IGNORECASE):
            try:
                j_obj = json.loads(m_js.group(1).strip())
                _walk_find_player_dicts(j_obj, bid_s, candidates)
            except Exception:
                continue

    if candidates:
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        merged = {}
        # Beste Treffer zusammenführen (höchstbewertete haben Vorrang, Unterobjekte ergänzen fehlende Felder)
        for _, cand in candidates[:6]:
            for k, v in cand.items():
                if k not in merged or merged[k] in (None, "", 0, [], {}):
                    merged[k] = v
        prof = _normalize_corehalla_player_payload(merged, bid_s)
        if prof:
            return prof

    # Strategie 4: Meta-/Title- & HTML-Fallback (z. B. wenn nur SSR-HTML ohne JSON-Blob vorliegt)
    meta_name = ""
    for pat in (
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
        r'<title[^>]*>(.*?)</title>',
    ):
        m_t = re.search(pat, html_text, re.IGNORECASE | re.DOTALL)
        if m_t:
            raw_t = html_module.unescape(re.sub(r"\s+", " ", m_t.group(1)).strip())
            # Typische Muster: "destyny7886 - Corehalla", "destyny7886 | Corehalla", "destyny7886's Brawlhalla Stats"
            clean_t = re.sub(r"\s*[-–|·]\s*Corehalla.*$", "", raw_t, flags=re.IGNORECASE).strip()
            clean_t = re.sub(r"'s\s+Brawlhalla\s+Stats.*$", "", clean_t, flags=re.IGNORECASE).strip()
            clean_t = re.sub(r"\s+Brawlhalla\s+Stats.*$", "", clean_t, flags=re.IGNORECASE).strip()
            low_t = clean_t.lower()
            if clean_t and low_t not in ("corehalla", "player not found", "404", "not found", "brawlhalla stats", "stats"):
                meta_name = clean_t
                break

    meta_desc = ""
    for pat in (
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']',
        r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']',
    ):
        m_d = re.search(pat, html_text, re.IGNORECASE | re.DOTALL)
        if m_d:
            meta_desc = html_module.unescape(m_d.group(1)).strip()
            break

    if meta_name:
        fallback_dict = {"name": meta_name, "brawlhalla_id": bid_s}
        search_txt = f"{meta_desc}\n{re.sub(r'<[^>]+>', ' ', html_text[:60000])}"
        m_elo = re.search(r'(?:Current\s+)?(?:1v1\s+)?(?:Elo|Rating)\s*[:\-]?\s*(\d{3,4})', search_txt, re.IGNORECASE)
        if m_elo:
            fallback_dict["rating"] = int(m_elo.group(1))
        m_peak = re.search(r'Peak(?:\s+Elo|\s+Rating)?\s*[:\-]?\s*(\d{3,4})', search_txt, re.IGNORECASE)
        if m_peak:
            fallback_dict["peak_rating"] = int(m_peak.group(1))
        m_lvl = re.search(r'(?:Level|Lv\.?)\s*[:\-]?\s*(\d{1,3})\b', search_txt, re.IGNORECASE)
        if m_lvl:
            fallback_dict["level"] = int(m_lvl.group(1))
        m_reg = re.search(r'\b(US-E|US-W|EU|SEA|BRZ|AUS|JPN|ME|SA)\b', meta_desc or "")
        if m_reg:
            fallback_dict["region"] = m_reg.group(1)
        return _normalize_corehalla_player_payload(fallback_dict, bid_s)

    return None


def fetch_corehalla_player_fallback(brawlhalla_id, force_refresh=False):
    """
    Gedrosselter Fallback über https://corehalla.com/stats/player/<id>, wenn api.brawlhalla.com/v1
    HTTP 404 für eine gültige Replay-ID meldet. Mit 5-Minuten-Schutz-Cooldown bei Blockade.
    Rückgabe: (profile_dict | None, err_msg | None, kind) mit kind in ('ok', 'not_found', 'blocked', 'error').
    """
    global _COREHALLA_COOLDOWN_UNTIL, _COREHALLA_LAST_ERR
    bid = re.sub(r"\D+", "", str(brawlhalla_id or "").strip())
    if not bid or not bid.isdigit() or int(bid) < 1000:
        return None, "Ungültige Brawlhalla-ID", "invalid"

    now_m = time.monotonic()
    with _COREHALLA_LOCK:
        if not force_refresh and _COREHALLA_COOLDOWN_UNTIL > now_m:
            return None, _COREHALLA_LAST_ERR or "Corehalla-Fallback kurzzeitig im Cooldown", "blocked"

    url = f"https://corehalla.com/stats/player/{urllib.parse.quote(bid)}"
    try:
        status, hdrs, html_txt, _t_lbl = _BH_API_CLIENT.get_text(url, timeout=7, retries=1)
        low_html = (html_txt or "")[:6000].lower()
        if (
            (hdrs.get("cf-mitigated") or "").lower() == "challenge"
            or "just a moment..." in low_html
            or "/cdn-cgi/challenge-platform" in low_html
        ):
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = time.monotonic() + 300.0
                _COREHALLA_LAST_ERR = "Corehalla-Fallback durch Cloudflare-Check geschützt (Browser-Link nutzen)"
            return None, _COREHALLA_LAST_ERR, "blocked"

        prof = _parse_corehalla_player_html(html_txt, bid)
        if prof:
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = 0.0
                _COREHALLA_LAST_ERR = ""
            _save_cached_player(bid, prof)
            try:
                bid_i = int(bid)
                rk = prof.get("ranked") or {}
                r_rating = int(rk.get("rating") or 0)
                r_peak = int(rk.get("peak_rating") or r_rating)
                now_c = time.time()
                if r_rating > 0 or r_peak > 0:
                    eff_rr = r_rating if r_rating > 0 else r_peak
                    _OPP_ELO_CACHE[("id", bid_i)] = (now_c, {
                        "status": "found",
                        "rating": eff_rr,
                        "peak_rating": r_peak,
                        "tier": str(rk.get("tier") or elo_to_detailed_rank_tier(eff_rr)).strip(),
                        "region": str(rk.get("region") or "").strip(),
                        "brawlhalla_id": bid,
                        "source": "Corehalla",
                        "ambiguous": False,
                        "checked_at": now_c
                    })
                else:
                    _OPP_ELO_CACHE[("id", bid_i)] = (now_c, {
                        "status": "unranked",
                        "confirmed": True,
                        "brawlhalla_id": bid,
                        "message": "Unranked",
                        "checked_at": now_c
                    })
            except Exception:
                pass
            return prof, None, "ok"

        return None, "Corehalla-Seite enthielt keine auslesbaren Spielerdaten.", "not_found"
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        if code == 404:
            return None, f"Corehalla meldete HTTP 404 für #{bid}.", "not_found"
        if code in (403, 429, 503):
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = time.monotonic() + 300.0
                _COREHALLA_LAST_ERR = f"Corehalla-Fallback blockiert (HTTP {code}) – bitte direkt im Browser öffnen"
            return None, _COREHALLA_LAST_ERR, "blocked"
        return None, f"Corehalla-Fehler (HTTP {code})", "error"
    except Exception as ex:
        return None, f"Corehalla nicht erreichbar ({ex})", "error"


_ACCOUNT_LEVEL_CACHE = {}
_ACCOUNT_LEVEL_TTL = 6 * 3600
_ACCOUNT_LEVEL_MISS_TTL = 15 * 60


def fetch_corehalla_account_level(brawlhalla_id, force_refresh=False):
    """
    Liest das echte Account-Level + XP (+ Clan) über Corehalla.
    Hintergrund: api.brawlhalla.com/v1 liefert für manche Accounts ein veraltetes Level/XP
    (deutlich niedriger als im Spiel bzw. auf Corehalla).
    Rückgabe: {"level", "xp", "clan_name"} oder None.
    6 Stunden Treffer-Cache, 15 Minuten Fehler-Cache, teilt den 5-Minuten-Corehalla-Cooldown.
    """
    global _COREHALLA_COOLDOWN_UNTIL, _COREHALLA_LAST_ERR
    bid = re.sub(r"\D+", "", str(brawlhalla_id or ""))
    if not bid:
        return None
    now_ts = time.time()
    hit = _ACCOUNT_LEVEL_CACHE.get(bid)
    prev_val = hit[1] if (hit and isinstance(hit[1], dict)) else None
    if hit and not force_refresh:
        ttl = _ACCOUNT_LEVEL_TTL if prev_val is not None else _ACCOUNT_LEVEL_MISS_TTL
        if (now_ts - hit[0]) < ttl:
            return prev_val
    with _COREHALLA_LOCK:
        if not force_refresh and _COREHALLA_COOLDOWN_UNTIL > time.monotonic():
            return prev_val
    try:
        status, hdrs, html_txt, _t = _BH_API_CLIENT.get_text(
            f"https://corehalla.com/stats/player/{urllib.parse.quote(bid)}", timeout=7, retries=1)
        low_html = (html_txt or "")[:6000].lower()
        if (
            (hdrs.get("cf-mitigated") or "").lower() == "challenge"
            or "just a moment..." in low_html
            or "/cdn-cgi/challenge-platform" in low_html
        ):
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = time.monotonic() + 300.0
                _COREHALLA_LAST_ERR = "Corehalla-Fallback durch Cloudflare-Check geschützt (Browser-Link nutzen)"
            if prev_val is None:
                _ACCOUNT_LEVEL_CACHE[bid] = (time.time(), None)
            return prev_val
        found = {}
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html_txt or "", re.S)
        if m:
            data = json.loads(m.group(1))

            def _walk(o, depth=0):
                if depth > 12 or found:
                    return
                if isinstance(o, dict):
                    if str(o.get("brawlhalla_id") or "") == bid and "level" in o and "xp" in o:
                        found["level"] = _safe_int(o.get("level"), 0)
                        found["xp"] = _safe_int(o.get("xp"), 0)
                        cn = _extract_clan_name_from_payload(o)
                        if cn:
                            found["clan_name"] = cn
                        return
                    for v in o.values():
                        _walk(v, depth + 1)
                elif isinstance(o, list):
                    for v in o[:200]:
                        _walk(v, depth + 1)

            _walk(data)
        if not found:
            parsed_fb = _parse_corehalla_player_html(html_txt, bid)
            if parsed_fb and _safe_int(parsed_fb.get("level"), 0) > 0:
                found = {
                    "level": _safe_int(parsed_fb.get("level"), 0),
                    "xp": _safe_int(parsed_fb.get("xp"), 0),
                }
                if parsed_fb.get("clan_name"):
                    found["clan_name"] = str(parsed_fb["clan_name"]).strip()
        if found.get("level", 0) > 0:
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = 0.0
                _COREHALLA_LAST_ERR = ""
            _ACCOUNT_LEVEL_CACHE[bid] = (time.time(), found)
            return found
        if prev_val is None:
            _ACCOUNT_LEVEL_CACHE[bid] = (time.time(), None)
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        if code in (403, 429, 503):
            with _COREHALLA_LOCK:
                _COREHALLA_COOLDOWN_UNTIL = time.monotonic() + 300.0
                _COREHALLA_LAST_ERR = f"Corehalla-Fallback blockiert (HTTP {code}) – bitte direkt im Browser öffnen"
        if prev_val is None:
            _ACCOUNT_LEVEL_CACHE[bid] = (time.time(), None)
        _log_error(f"Account-Level über Corehalla (HTTP {code})", he)
    except Exception as ex:
        if prev_val is None:
            _ACCOUNT_LEVEL_CACHE[bid] = (time.time(), None)
        _log_error("Account-Level über Corehalla", ex)
    return prev_val


_OPP_ELO_CACHE = {}
_OPP_ELO_CACHE_TTL = 900  # 15 Minuten In-Memory-Cache
_LB_SEARCH_CACHE = {}
_LB_SEARCH_CACHE_TTL = 120  # 2 Minuten Namenssuche-Cache
_LB_UNAVAILABLE_STATE = {"until": 0.0, "diag": None}

def extract_brawlhalla_id_from_query(raw_query):
    """Extrahiert eine numerische Brawlhalla-ID aus direkter ID, Corehalla-URL oder Stats-Link."""
    q = (raw_query or "").strip()
    if not q:
        return ""
    if re.fullmatch(r"#?\d{4,12}", q):
        return q.lstrip("#")
    m_url = re.search(
        r"(?:corehalla\.com|brawlhalla\.com|brawlhalla\.fr|brawlhub\.com|brawldb\.com)[^\s]*?(?:/(?:player|players|profile|stats/player)/|[?&](?:brawlhalla_id|player_id|id)=)(\d{4,12})",
        q,
        re.IGNORECASE,
    )
    if m_url:
        return m_url.group(1)
    if "http://" in q.lower() or "https://" in q.lower() or "corehalla" in q.lower():
        m_any = re.search(r"(?:/player/|[?&](?:brawlhalla_id|player_id|id)=)(\d{4,12})", q, re.IGNORECASE)
        if m_any:
            return m_any.group(1)
        m_tail = re.search(r"/(\d{5,12})(?:[/?#]|$)", q)
        if m_tail:
            return m_tail.group(1)
    return ""

def _extract_lb_rows_from_payload(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("leaderboard", "rankings", "players", "entries", "results", "data"):
            if isinstance(data.get(k), list):
                return data[k]
    return []

def _fetch_v1_leaderboard_by_name(player_name, region="EU", force_refresh=False, return_diag=False):
    """
    Sucht einen Spieler über den offiziellen Brawlhalla v1 Leaderboard-Endpunkt
    (ausschließlich mit gültiger v1-Spezifikation: mode=1v1 und Großbuchstaben-Region).
    """
    clean_name = (player_name or "").strip()
    if not clean_name:
        empty_diag = {"ok": False, "http_status": 0, "variant": "", "detail": "Leerer Suchbegriff"}
        return ([], empty_diag) if return_diag else []

    reg_up = (region or "ALL").strip().upper()
    valid_regs = ("ALL", "US-E", "US-W", "EU", "SEA", "BRZ", "AUS", "JPN", "ME", "SA")
    if reg_up not in valid_regs:
        reg_up = "ALL"

    ckey = (clean_name.lower(), reg_up)
    now_ts = time.time()
    if not force_refresh and ckey in _LB_SEARCH_CACHE:
        ts_c, rows_c, diag_c = _LB_SEARCH_CACHE[ckey]
        if (now_ts - ts_c) < _LB_SEARCH_CACHE_TTL:
            return (list(rows_c), dict(diag_c)) if return_diag else list(rows_c)

    if not force_refresh and _LB_UNAVAILABLE_STATE["until"] > now_ts and _LB_UNAVAILABLE_STATE["diag"]:
        cached_d = dict(_LB_UNAVAILABLE_STATE["diag"])
        return ([], cached_d) if return_diag else []

    url = (
        f"https://api.brawlhalla.com/v1/leaderboard/ranked"
        f"?mode=1v1&region={urllib.parse.quote(reg_up)}"
        f"&name={urllib.parse.quote(clean_name)}&page=1"
    )
    v_label = f"mode=1v1, region={reg_up}"
    try:
        data = _http_get_json_v1(url, timeout=8, retries=1, retry_on_404=False, force_refresh=force_refresh)
        rows = _extract_lb_rows_from_payload(data)
        _LB_UNAVAILABLE_STATE["until"] = 0.0
        _LB_UNAVAILABLE_STATE["diag"] = None
        diag = {
            "ok": True,
            "http_status": 200,
            "variant": v_label,
            "detail": f"HTTP 200 ({v_label}) – {len(rows)} Treffer"
        }
        _LB_SEARCH_CACHE[ckey] = (now_ts, rows, diag)
        if len(_LB_SEARCH_CACHE) > 80:
            oldest = sorted(_LB_SEARCH_CACHE.items(), key=lambda kv: kv[1][0])[:20]
            for k, _ in oldest:
                _LB_SEARCH_CACHE.pop(k, None)
        return (rows, diag) if return_diag else rows
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        api_det = str(getattr(he, "api_detail", "") or "").strip()
        det_extra = f" – {api_det}" if api_det else ""
        if code == 404:
            # 404 bei Namenssuche kann einfach 'kein Treffer' bedeuten -> nicht global für 5 Min aussperren
            diag = {
                "ok": True,
                "http_status": 404,
                "variant": v_label,
                "detail": f"HTTP 404 auf /v1/leaderboard/ranked ({v_label}){det_extra}"
            }
            _LB_SEARCH_CACHE[ckey] = (now_ts, [], diag)
        elif code in (403, 405, 501):
            diag = {
                "ok": False,
                "http_status": code,
                "variant": v_label,
                "detail": f"API-Diagnose: HTTP {code} auf /v1/leaderboard/ranked ({v_label}){det_extra} – Namensfilter aktuell nicht verfügbar."
            }
            _LB_UNAVAILABLE_STATE["until"] = now_ts + 300.0
            _LB_UNAVAILABLE_STATE["diag"] = diag
        elif code == 400:
            diag = {
                "ok": False,
                "http_status": 400,
                "variant": v_label,
                "detail": f"API-Diagnose: HTTP 400 auf /v1/leaderboard/ranked ({v_label}){det_extra} – Namensparameter abgelehnt."
            }
            _LB_UNAVAILABLE_STATE["until"] = now_ts + 90.0
            _LB_UNAVAILABLE_STATE["diag"] = diag
        elif code == 429:
            diag = {
                "ok": False,
                "http_status": 429,
                "variant": v_label,
                "detail": "API-Diagnose: HTTP 429 (Rate-Limit aktiv) – bitte kurz warten."
            }
        else:
            diag = {
                "ok": False,
                "http_status": code,
                "variant": v_label,
                "detail": f"API-Diagnose: HTTP {code} ({v_label}){det_extra}"
            }
    except Exception as ex:
        diag = {
            "ok": False,
            "http_status": 0,
            "variant": v_label,
            "detail": f"API-Diagnose: Verbindungsfehler ({ex})"
        }

    try:
        _log_error(f"_fetch_v1_leaderboard_by_name({clean_name}, {reg_up}): {diag['detail']}", None)
    except Exception:
        pass
    return ([], diag) if return_diag else []

_OPP_UNRANKED_CACHE_TTL = 600  # 10 Minuten Cache für sicher bestätigte Unranked-Gegner


def lookup_opponent_elo_v1(opponent_name, acc_id=None, preferred_region="EU", force_refresh=False):
    """
    Ermittelt Ranked-1v1-Elo, Peak & Tier eines Gegners (für Unranked & Ranked als Bei-Info):
      1) Sofort-Treffer aus In-Memory-Cache (inkl. bestätigtem Unranked!) oder player_search_cache.json.
      2) Direktabruf über die echte Brawlhalla-ID aus dem Replay (acc_id -> /v1/player/stats?mode=ranked_1v1).
         -> Bei HTTP 200 ohne Rating: sicher Unranked -> sofort stoppen.
         -> Bei HTTP 404 auf v1: gezielter einmaliger Corehalla-Fallback (rettet IDs, die v1 nicht kennt).
         -> Bei kurzzeitigem API-Fehler (429 / Timeout) sauber als 'error' melden statt fälschlich 'Unranked'.
      3) Nur wenn KEINE Replay-ID vorhanden ist: Fallback über /v1/leaderboard/ranked.
    """
    clean_name = (opponent_name or "").strip()
    try:
        aid_int = int(acc_id) if (acc_id is not None and str(acc_id).strip().isdigit()) else 0
    except Exception:
        aid_int = 0

    if aid_int < 1000 and (not clean_name or clean_name.lower() == "gegner"):
        return {"status": "unranked", "confirmed": False, "brawlhalla_id": "", "message": "Unranked"}

    reg_pref = (preferred_region or "EU").strip().upper()
    id_cache_key = ("id", aid_int) if aid_int >= 1000 else None
    name_cache_key = ("name", clean_name.lower(), reg_pref)
    now_ts = time.time()

    if not force_refresh:
        for ck in (id_cache_key, name_cache_key):
            if ck and ck in _OPP_ELO_CACHE:
                ts_c, cached_res = _OPP_ELO_CACHE[ck]
                st_c = cached_res.get("status")
                ttl = _OPP_ELO_CACHE_TTL if st_c == "found" else _OPP_UNRANKED_CACHE_TTL
                if st_c in ("found", "unranked") and (now_ts - ts_c) < ttl:
                    return dict(cached_res)

        if aid_int >= 1000:
            pc_entry, pc_fresh = _get_cached_player(aid_int)
            if pc_entry and pc_fresh:
                rk_c = (pc_entry.get("profile") or {}).get("ranked") or {}
                r_val = int(rk_c.get("rating") or 0)
                p_val = int(rk_c.get("peak_rating") or r_val)
                if r_val > 0 or p_val > 0:
                    eff_r = r_val if r_val > 0 else p_val
                    res_c = {
                        "status": "found",
                        "rating": eff_r,
                        "peak_rating": p_val,
                        "tier": str(rk_c.get("tier") or elo_to_detailed_rank_tier(eff_r)).strip(),
                        "region": str(rk_c.get("region") or "").strip(),
                        "brawlhalla_id": str(aid_int),
                        "source": "Profil-Cache",
                        "ambiguous": False,
                        "checked_at": now_ts
                    }
                    _OPP_ELO_CACHE[id_cache_key] = (now_ts, res_c)
                    return dict(res_c)
                else:
                    res_u = {
                        "status": "unranked",
                        "confirmed": True,
                        "brawlhalla_id": str(aid_int),
                        "message": "Unranked",
                        "checked_at": now_ts
                    }
                    _OPP_ELO_CACHE[id_cache_key] = (now_ts, res_u)
                    return dict(res_u)

    # Weg A: Direktabruf über die echte Brawlhalla-ID aus dem Replay
    if aid_int >= 1000:
        info, err, kind = _fetch_brawlhalla_v1_ranked_1v1_detailed(
            aid_int, retry_on_404=False, force_refresh=force_refresh, retries=2
        )
        if kind == "ok" and info:
            rating = int(info.get("rating") or 0)
            peak = int(info.get("peak_rating") or rating)
            if rating > 0 or peak > 0:
                eff_rating = rating if rating > 0 else peak
                res = {
                    "status": "found",
                    "rating": eff_rating,
                    "peak_rating": peak,
                    "tier": info.get("tier") or elo_to_detailed_rank_tier(eff_rating),
                    "region": info.get("region") or "",
                    "brawlhalla_id": str(info.get("brawlhalla_id") or aid_int),
                    "source": "Replay-ID",
                    "ambiguous": False,
                    "checked_at": now_ts
                }
                _OPP_ELO_CACHE[id_cache_key] = (now_ts, res)
                return dict(res)
            kind = "unranked"

        if kind == "unranked":
            # Nur wenn v1 tatsächlich HTTP 404 (nicht 200 mit rating=0) lieferte: 1x Corehalla-Fallback prüfen
            http_st = int((info or {}).get("http_status") or 0)
            if http_st == 404:
                ch_prof, _, ch_kind = fetch_corehalla_player_fallback(aid_int, force_refresh=force_refresh)
                if ch_kind == "ok" and ch_prof:
                    rk_ch = ch_prof.get("ranked") or {}
                    cr = int(rk_ch.get("rating") or 0)
                    cp = int(rk_ch.get("peak_rating") or cr)
                    if cr > 0 or cp > 0:
                        eff_cr = cr if cr > 0 else cp
                        res_ch = {
                            "status": "found",
                            "rating": eff_cr,
                            "peak_rating": cp,
                            "tier": str(rk_ch.get("tier") or elo_to_detailed_rank_tier(eff_cr)).strip(),
                            "region": str(rk_ch.get("region") or "").strip(),
                            "brawlhalla_id": str(aid_int),
                            "source": "Corehalla",
                            "ambiguous": False,
                            "checked_at": now_ts
                        }
                        _OPP_ELO_CACHE[id_cache_key] = (now_ts, res_ch)
                        return dict(res_ch)
            res_u = {
                "status": "unranked",
                "confirmed": True,
                "brawlhalla_id": str(aid_int),
                "message": "Unranked",
                "checked_at": now_ts
            }
            _OPP_ELO_CACHE[id_cache_key] = (now_ts, res_u)
            return dict(res_u)

        pc_old, _ = _get_cached_player(aid_int)
        if pc_old and isinstance(pc_old.get("profile"), dict):
            rk_o = pc_old["profile"].get("ranked") or {}
            ro_val = int(rk_o.get("rating") or 0)
            po_val = int(rk_o.get("peak_rating") or ro_val)
            if ro_val > 0 or po_val > 0:
                eff_ro = ro_val if ro_val > 0 else po_val
                return {
                    "status": "found",
                    "rating": eff_ro,
                    "peak_rating": po_val,
                    "tier": str(rk_o.get("tier") or elo_to_detailed_rank_tier(eff_ro)).strip(),
                    "region": str(rk_o.get("region") or "").strip(),
                    "brawlhalla_id": str(aid_int),
                    "source": "Cache",
                    "ambiguous": False,
                    "checked_at": now_ts
                }
        return {
            "status": "error",
            "confirmed": False,
            "brawlhalla_id": str(aid_int),
            "message": "API-Limit (429)" if kind == "rate_limit" else "API kurzzeitig nicht erreichbar"
        }

    # Weg B (nur wenn KEINE Replay-ID bekannt ist): Namenssuche über v1-Leaderboard
    if clean_name and clean_name.lower() != "gegner":
        search_regions = [reg_pref] if reg_pref != "ALL" else ["ALL"]
        if "ALL" not in search_regions:
            search_regions.append("ALL")

        for reg in search_regions:
            rows = _fetch_v1_leaderboard_by_name(clean_name, region=reg, force_refresh=force_refresh)
            if not rows:
                continue
            exact = [
                r for r in rows
                if isinstance(r, dict) and str(r.get("name") or "").strip().lower() == clean_name.lower()
            ]
            if exact:
                exact.sort(key=lambda r: int(r.get("rating") or 0), reverse=True)
                best = exact[0]
                rating = int(best.get("rating") or 0)
                peak = int(best.get("peak_rating") or rating)
                if rating > 0:
                    res = {
                        "status": "found",
                        "rating": rating,
                        "peak_rating": peak,
                        "tier": str(best.get("tier") or elo_to_detailed_rank_tier(rating)).strip(),
                        "region": str(best.get("region") or (reg if reg != "ALL" else "")).strip(),
                        "brawlhalla_id": str(best.get("brawlhalla_id") or ""),
                        "source": "Namenssuche",
                        "ambiguous": len(exact) > 1,
                        "checked_at": now_ts
                    }
                    _OPP_ELO_CACHE[name_cache_key] = (now_ts, res)
                    return dict(res)

    res_fallback = {
        "status": "unranked",
        "confirmed": False,
        "brawlhalla_id": "",
        "message": "Unranked",
        "checked_at": now_ts
    }
    _OPP_ELO_CACHE[name_cache_key] = (now_ts, res_fallback)
    return dict(res_fallback)


def fetch_brawlhalla_v1_player_full_detailed(brawlhalla_id, force_refresh=False):
    """
    Ruft vollständige Spieler-Statistiken sauber gedrosselt über Brawlhalla API v1 ab:
      - 10-Minuten-Frisch-Cache + 3-Minuten-404-Negativ-Cache (bei force_refresh umgangen)
      - Maximal 1-2 saubere v1-Requests bei 404 (statt 5 Retries!)
      - Automatischer Corehalla-Fallback bei bestätigtem v1-404
      - Liefert (profile | None, err_msg | None, diag_str)
    """
    bid = re.sub(r"\D+", "", str(brawlhalla_id or "").strip())
    if not bid:
        return None, "Bitte eine gültige numerische Brawlhalla ID eingeben.", ""

    if force_refresh:
        _PLAYER_NOT_FOUND_CACHE.pop(bid, None)

    cached_entry, is_fresh = _get_cached_player(bid)
    if not force_refresh and cached_entry and is_fresh:
        prof = dict(cached_entry["profile"])
        is_ch_src = str(prof.get("source") or "").strip().lower().startswith("corehalla")
        needs_guild = (not prof.get("clan_name") and not prof.get("guild_checked")) or \
                      (prof.get("clan_name") and "clan_details" not in prof)
        if needs_guild and not is_ch_src:
            g_clan, g_ok = fetch_brawlhalla_v1_player_guild(bid, force_refresh=False)
            if g_ok:
                prof["clan_name"] = g_clan or prof.get("clan_name") or ""
                prof["guild_checked"] = True
                prof["clan_details"] = get_cached_guild_details(bid) if g_clan else {}
                to_save = dict(prof)
                to_save["from_cache"] = False
                _save_cached_player(bid, to_save)
        prof["from_cache"] = True
        prof["stale_fallback"] = False
        prof["cached_at"] = cached_entry.get("cached_at", 0)
        return prof, None, ""

    if not force_refresh and bid in _PLAYER_NOT_FOUND_CACHE:
        nf_ts, nf_err, nf_diag = _PLAYER_NOT_FOUND_CACHE[bid]
        if (time.time() - nf_ts) < _PLAYER_NOT_FOUND_TTL:
            return None, nf_err, f"{nf_diag} (Kurzzeit-Cache – '🔄 Erneut versuchen' prüft live)"
        _PLAYER_NOT_FOUND_CACHE.pop(bid, None)

    # Schritt 1: Allgemeine Account-Stats abrufen (kein 404-Retry-Spam!)
    general_data = None
    gen_err = None
    gen_status = 0
    gen_api_detail = ""
    url_gen = f"https://api.brawlhalla.com/v1/player/stats?brawlhalla_id={urllib.parse.quote(bid)}&mode=all"
    try:
        res_gen = _http_get_json_v1(
            url_gen,
            timeout=9,
            retries=3,
            retry_on_404=True,      # v0.93: 404 ist bei dieser API oft nur vorübergehend
            force_refresh=force_refresh
        )
        if isinstance(res_gen, dict):
            general_data = res_gen
            gen_status = 200
        else:
            gen_err = "Unerwartete API-Antwort (Allgemein)."
    except urllib.error.HTTPError as he:
        gen_status = int(getattr(he, "code", 0) or 0)
        gen_api_detail = str(getattr(he, "api_detail", "") or "").strip()
        det_txt = f" – {gen_api_detail}" if gen_api_detail else ""
        if gen_status == 404:
            gen_err = f"Spieler-ID #{bid} in Brawlhalla API v1 nicht gefunden (HTTP 404{det_txt})"
        elif gen_status == 429:
            gen_err = f"API-Limit kurzzeitig erreicht (HTTP 429{det_txt})"
        else:
            gen_err = f"API-Fehler (HTTP {gen_status}{det_txt})"
    except Exception as ex:
        gen_err = f"Verbindungsfehler zur Brawlhalla API: {ex}"

    # Schritt 2: Ranked-1v1-Stats abrufen (falls nicht bereits in mode=all enthalten & kein 429)
    g_ranked_pre = _extract_ranked_1v1_dict(general_data, strict=True) if general_data else None
    rnk_kind = "ok"
    ranked_data = None
    rnk_err = None
    if g_ranked_pre and int(g_ranked_pre.get("rating") or 0) > 0:
        ranked_data, rnk_err, rnk_kind = g_ranked_pre, None, "ok"
    elif gen_status == 429:
        ranked_data, rnk_err, rnk_kind = None, gen_err, "rate_limit"
    else:
        ranked_data, rnk_err, rnk_kind = _fetch_brawlhalla_v1_ranked_1v1_detailed(
            bid,
            retry_on_404=False,
            force_refresh=force_refresh,
            retries=1,
        )
        if rnk_kind == "unranked" and ranked_data and int(ranked_data.get("http_status") or 0) == 404:
            ranked_data = None

    # v0.93: Ranked ok, allgemeine Stats aber gestört (z. B. 502 von Cloudflare) -> nach kurzer Pause einmal nachladen
    if not general_data and ranked_data and gen_status not in (429,):
        time.sleep(1.5)
        try:
            res_gen2 = _http_get_json_v1(url_gen, timeout=9, retries=2, retry_on_404=True, force_refresh=True)
            if isinstance(res_gen2, dict):
                general_data, gen_status, gen_err = res_gen2, 200, None
        except Exception:
            pass

    # Schritt 3: Wenn v1 keine Daten liefert -> bei 404 automatisch Corehalla-Fallback prüfen!
    if not general_data and not ranked_data:
        ch_diag = ""
        if gen_status == 404:
            ch_prof, ch_err, ch_kind = fetch_corehalla_player_fallback(bid, force_refresh=force_refresh)
            if ch_kind == "ok" and ch_prof:
                return ch_prof, None, ""
            if ch_err:
                ch_diag = f"Corehalla-Fallback: {ch_err}"

        if cached_entry and isinstance(cached_entry.get("profile"), dict):
            prof = dict(cached_entry["profile"])
            prof["from_cache"] = True
            prof["stale_fallback"] = True
            prof["cached_at"] = cached_entry.get("cached_at", 0)
            prof["notice"] = f"Brawlhalla-API kurzzeitig nicht erreichbar ({gen_err or rnk_err}) – zeige letzten gespeicherten Stand."
            return prof, None, ""

        diag_parts = [p for p in (f"v1 mode=all: HTTP {gen_status}" + (f" ({gen_api_detail})" if gen_api_detail else "") if gen_status else (gen_err or ""), ch_diag) if p]
        diag_str = " | ".join(diag_parts)
        err_msg = (
            f"Spieler ID #{bid} konnte über die Brawlhalla API v1 nicht geladen werden ({gen_err or rnk_err or 'keine Antwort'})."
        )
        if gen_status == 404:
            _PLAYER_NOT_FOUND_CACHE[bid] = (time.time(), err_msg, diag_str)
            if len(_PLAYER_NOT_FOUND_CACHE) > 80:
                oldest = sorted(_PLAYER_NOT_FOUND_CACHE.items(), key=lambda kv: kv[1][0])[:20]
                for k, _ in oldest:
                    _PLAYER_NOT_FOUND_CACHE.pop(k, None)
        return None, err_msg, diag_str

    g = general_data or {}
    r = ranked_data or {}
    g_ranked = _extract_ranked_1v1_dict(g, strict=True) or {}

    partial_notice = ""
    if not general_data and ranked_data:
        partial_notice = f"Hinweis: Allgemeine Account-Stats waren kurzzeitig nicht erreichbar ({gen_err}) – Ranked-1v1-Daten wurden geladen."
    elif general_data and rnk_kind in ("rate_limit", "error") and rnk_err:
        partial_notice = f"Hinweis: Ranked-1v1-Abruf meldete '{rnk_err}' – zeige allgemeine Account-Stats."

    name = str(g.get("name") or r.get("name") or f"Spieler #{bid}").strip()
    level = int(g.get("level") or 0)
    xp = int(g.get("xp") or 0)

    clan_name = _extract_clan_name_from_payload(g) or _extract_clan_name_from_payload(r)
    guild_checked = bool(clan_name)
    if not clan_name and gen_status != 429:
        g_clan, g_ok = fetch_brawlhalla_v1_player_guild(bid, force_refresh=force_refresh)
        if g_clan:
            clan_name = g_clan
        if g_ok:
            guild_checked = True

    r_rating = int(r.get("rating") or g_ranked.get("rating") or 0)
    r_peak = int(r.get("peak_rating") or g_ranked.get("peak_rating") or r_rating)
    r_tier = str(r.get("tier") or g_ranked.get("tier") or (elo_to_detailed_rank_tier(r_rating) if r_rating > 0 else "Unranked")).strip()
    r_region = str(r.get("region") or g_ranked.get("region") or g.get("region") or "").strip()
    r_global = int(r.get("global_rank") or g_ranked.get("global_rank") or 0)
    r_region_rank = (
        int(r.get("region_rank") or 0)
        or _extract_region_rank(r, r_region)
        or _extract_region_rank(g_ranked, r_region)
        or _extract_region_rank(g, r_region)
    )
    r_games = int(r.get("games") or g_ranked.get("games") or 0)
    r_wins = int(r.get("wins") or g_ranked.get("wins") or 0)
    r_losses = max(0, r_games - r_wins)
    r_wr = (r_wins / r_games * 100.0) if r_games > 0 else 0.0

    # Legenden-Sync nicht mehr synchron bei jeder Suche erzwingen, wenn bereits im Cache.
    # Ausnahme: veralteter Cache (z. B. ohne Waffen, v2) -> einmaliger Neu-Sync (mit 10-Min-Fehler-Cooldown).
    if not _LEGENDS_DYNAMIC or _LEGENDS_LAST_SYNC <= 0:
        ensure_legends_synced_v1(force=False)
    raw_legends = g.get("legends") if isinstance(g.get("legends"), list) else []
    parsed_legends = []
    tot_kos = tot_falls = tot_suicides = tot_dmg_dealt = tot_dmg_taken = tot_matchtime = 0

    for lg in raw_legends:
        if not isinstance(lg, dict):
            continue
        lid = lg.get("legend_id") or lg.get("legendId") or lg.get("hero_id")
        lname = str(lg.get("legend_name_key") or lg.get("legendNameKey") or lg.get("legend_name") or lg.get("legendName") or lg.get("name") or "").strip()
        if lname:
            lname = lname.title()
        elif lid is not None:
            try:
                lname = get_legend_name(int(lid))
            except Exception:
                lname = f"Legende #{lid}"
        else:
            continue

        lg_games = int(lg.get("games") or 0)
        lg_wins = int(lg.get("wins") or 0)
        lg_losses = max(0, lg_games - lg_wins)
        lg_lvl = int(lg.get("level") or 0)
        lg_rating = int(lg.get("rating") or 0)
        lg_peak = int(lg.get("peak_rating") or lg_rating)
        lg_kos = int(lg.get("kos") or 0)
        lg_falls = int(lg.get("falls") or 0)
        lg_suic = int(lg.get("suicides") or 0)
        try:
            lg_dmg_d = int(float(lg.get("damagedealt") or lg.get("damage_dealt") or 0))
        except Exception:
            lg_dmg_d = 0
        try:
            lg_dmg_t = int(float(lg.get("damagetaken") or lg.get("damage_taken") or 0))
        except Exception:
            lg_dmg_t = 0
        lg_time = int(lg.get("matchtime") or lg.get("match_time") or 0)

        tot_kos += lg_kos
        tot_falls += lg_falls
        tot_suicides += lg_suic
        tot_dmg_dealt += lg_dmg_d
        tot_dmg_taken += lg_dmg_t
        tot_matchtime += lg_time

        if lg_games > 0 or lg_lvl > 0 or lg_rating > 0:
            parsed_legends.append({
                "name": lname,
                "level": lg_lvl,
                "games": lg_games,
                "wins": lg_wins,
                "losses": lg_losses,
                "winrate": (lg_wins / lg_games * 100.0) if lg_games > 0 else 0.0,
                "rating": lg_rating,
                "peak_rating": lg_peak,
                "kos": lg_kos,
                "damage_dealt": lg_dmg_d
            })

    parsed_legends.sort(key=lambda x: (-x["games"], -x["level"], -x["rating"]))
    try:
        api_weapons, api_weapons_meta = aggregate_api_weapon_stats(raw_legends)
    except Exception as wex:
        _log_error("Waffen-Statistik (API)", wex)
        api_weapons, api_weapons_meta = [], {"has_weapon_fields": False, "unmapped_legends": [], "extras": []}

    ov_games = int(g.get("games") or sum(x["games"] for x in parsed_legends) or r_games)
    ov_wins = int(g.get("wins") or sum(x["wins"] for x in parsed_legends) or r_wins)
    ov_losses = max(0, ov_games - ov_wins)
    ov_wr = (ov_wins / ov_games * 100.0) if ov_games > 0 else 0.0

    if tot_kos == 0:
        tot_kos = int(g.get("kos") or 0)
    if tot_falls == 0:
        tot_falls = int(g.get("falls") or 0)
    if tot_suicides == 0:
        tot_suicides = int(g.get("suicides") or 0)
    if tot_dmg_dealt == 0:
        try:
            tot_dmg_dealt = int(float(g.get("damagedealt") or g.get("damage_dealt") or 0))
        except Exception:
            tot_dmg_dealt = 0

    avg_dmg = int(round(tot_dmg_dealt / ov_games)) if (ov_games > 0 and tot_dmg_dealt > 0) else 0
    kd_ratio = round(tot_kos / max(1, tot_falls), 2) if (tot_kos > 0 or tot_falls > 0) else 0.0
    hours_played = round(tot_matchtime / 3600.0, 1) if tot_matchtime > 0 else 0.0

    result_profile = {
        "brawlhalla_id": bid,
        "name": name,
        "level": level,
        "xp": xp,
        "clan_name": clan_name,
        "guild_checked": guild_checked,
        "clan_details": get_cached_guild_details(bid) if clan_name else {},
        "ranked": {
            "rating": r_rating,
            "peak_rating": r_peak,
            "tier": r_tier,
            "region": r_region,
            "global_rank": r_global,
            "region_rank": r_region_rank,
            "games": r_games,
            "wins": r_wins,
            "losses": r_losses,
            "winrate": round(r_wr, 1)
        },
        "overall": {
            "games": ov_games,
            "wins": ov_wins,
            "losses": ov_losses,
            "winrate": round(ov_wr, 1),
            "kos": tot_kos,
            "falls": tot_falls,
            "suicides": tot_suicides,
            "kd_ratio": kd_ratio,
            "avg_dmg": avg_dmg,
            "hours_played": hours_played
        },
        "legends": parsed_legends[:10],
        "legends_total": len(parsed_legends),
        "weapons": api_weapons,
        "weapons_meta": api_weapons_meta,
        "from_cache": False,
        "stale_fallback": False,
        "cached_at": time.time(),
        "source": "API v1",
        "transport": _BH_API_CLIENT.last_transport or "",
        "notice": partial_notice,
        "partial": not bool(general_data)
    }

    if general_data:
        _save_cached_player(bid, result_profile)
    elif not cached_entry:
        _save_cached_player(bid, result_profile, fresh=False)   # nur als Notfall-Stand, beim nächsten Öffnen neu laden
    try:
        bid_i = int(bid)
        if bid_i >= 1000:
            now_c = time.time()
            if r_rating > 0 or r_peak > 0:
                eff_rr = r_rating if r_rating > 0 else r_peak
                _OPP_ELO_CACHE[("id", bid_i)] = (now_c, {
                    "status": "found",
                    "rating": eff_rr,
                    "peak_rating": r_peak,
                    "tier": r_tier or elo_to_detailed_rank_tier(eff_rr),
                    "region": r_region,
                    "brawlhalla_id": bid,
                    "source": "Profil-Suche",
                    "ambiguous": False,
                    "checked_at": now_c
                })
            elif rnk_kind == "unranked":
                _OPP_ELO_CACHE[("id", bid_i)] = (now_c, {
                    "status": "unranked",
                    "confirmed": True,
                    "brawlhalla_id": bid,
                    "message": "Unranked",
                    "checked_at": now_c
                })
    except Exception:
        pass

    return result_profile, None, ""


def fetch_brawlhalla_v1_player_full(brawlhalla_id, force_refresh=False):
    prof, err, _ = fetch_brawlhalla_v1_player_full_detailed(brawlhalla_id, force_refresh=force_refresh)
    return prof, err

def default_profile_data():
    return {
        "brawlhalla_id": "",
        "api_key": "",
        "current_elo": 0,
        "peak_elo": 0,
        "daily_unranked": {},
        "daily_ranked": {},
        "daily_custom": {},
        "matches": [],
        "elo_history": []
    }

def mode_to_daily_key(mode):
    if mode == "Ranked":
        return "daily_ranked"
    if mode == "Custom":
        return "daily_custom"
    return "daily_unranked"

def copy_text_to_clipboard(text):
    """Kopiert Text zuverlässig in die Zwischenablage (Windows nativ ohne Konsolenfenster)."""
    val = str(text or "").strip()
    if not val:
        return False
    if sys.platform.startswith("win"):
        try:
            import ctypes
            CF_UNICODETEXT = 13
            GMEM_MOVEABLE = 0x0002
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.OpenClipboard.argtypes = [ctypes.c_void_p]
            user32.OpenClipboard.restype = ctypes.c_bool
            user32.EmptyClipboard.restype = ctypes.c_bool
            user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
            user32.SetClipboardData.restype = ctypes.c_void_p
            user32.CloseClipboard.restype = ctypes.c_bool
            kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
            kernel32.GlobalAlloc.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

            raw_u16 = (val + "\0").encode("utf-16le")
            hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw_u16))
            if hmem:
                ptr = kernel32.GlobalLock(hmem)
                if ptr:
                    ctypes.memmove(ptr, raw_u16, len(raw_u16))
                    kernel32.GlobalUnlock(hmem)
                    if user32.OpenClipboard(None):
                        try:
                            user32.EmptyClipboard()
                            if user32.SetClipboardData(CF_UNICODETEXT, hmem):
                                hmem = None
                                return True
                        finally:
                            user32.CloseClipboard()
                if hmem:
                    kernel32.GlobalFree(hmem)
        except Exception:
            pass
        try:
            subprocess.run(
                ["clip"],
                input=val.encode("utf-8"),
                check=True,
                creationflags=0x08000000
            )
            return True
        except Exception:
            pass
    return False

def _log_error(context, exc=None):
    try:
        import traceback
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tb = traceback.format_exc() if exc is None else "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        os.makedirs(os.path.dirname(CRASH_LOG_FILE), exist_ok=True)
        with open(CRASH_LOG_FILE, "a", encoding="utf-8") as cf:
            cf.write(f"\n[{ts}] {context}\n{tb}\n")
    except Exception:
        pass

def _atomic_write_json(filepath, payload):
    """Schreibt JSON sicher mit Retry gegen kurzzeitige Windows-/Defender-Dateisperren."""
    parent_d = os.path.dirname(filepath)
    if parent_d:
        os.makedirs(parent_d, exist_ok=True)
    tmp = f"{filepath}.{os.getpid()}.{threading.get_ident()}.tmp"
    serialized = json.dumps(payload, indent=2, ensure_ascii=False)
    for attempt in range(6):
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(serialized)
            os.replace(tmp, filepath)
            return True
        except PermissionError:
            time.sleep(0.04 * (attempt + 1))
        except Exception as ex:
            _log_error(f"_atomic_write_json({os.path.basename(filepath)})", ex)
            break
    # Fallback: direkter Schreibversuch falls os.replace dauerhaft blockiert war
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
    except Exception:
        pass
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(serialized)
        return True
    except Exception as ex:
        _log_error(f"_atomic_write_json fallback({os.path.basename(filepath)})", ex)
        return False

# ================= BRAWLHALLA METADATEN & ECHTE SKIN-BILDER =================

_STAT_KEYS = ("s", "d", "f", "p")
_STAT_SHORT = {"s": "STR", "d": "DEX", "f": "DEF", "p": "SPD"}
_STAT_DE = {"s": "Angriff", "d": "Geschick", "f": "Verteidigung", "p": "Tempo"}
_LEGEND_STANCE_DATA = {}


def _load_stance_data():
    if _LEGEND_STANCE_DATA:
        return _LEGEND_STANCE_DATA
    for line in _LEGEND_STANCE_RAW.strip().splitlines():
        try:
            name, base, takes, stakes, lv, slv = line.split("|")
            base_v = [int(x) for x in base.split(",")]
            takes_v = list(takes)
            stakes_v = stakes.split(",")
            lv_v = [int(x) for x in lv.split(",")]
            slv_v = [int(x) for x in slv.split(",")]
            normal = sorted(range(4), key=lambda i: lv_v[i])     # Slot 1..4
            super_ = sorted(range(4), key=lambda i: slv_v[i])    # Slot 5..8
            slots = {}
            for n, i in enumerate(normal, start=1):
                st = list(base_v)
                st[i] += 1
                st[_STAT_KEYS.index(takes_v[i])] -= 1
                slots[n] = ("normal", _STAT_KEYS[i], st, lv_v[i])
            for n, i in enumerate(super_, start=5):
                st = list(base_v)
                st[i] += 2
                for t in stakes_v[i]:
                    st[_STAT_KEYS.index(t)] -= 1
                slots[n] = ("super", _STAT_KEYS[i], st, slv_v[i])
            slots[9] = ("challenge", "", [v - 2 for v in base_v], 40)
            _LEGEND_STANCE_DATA[_legend_key(name)] = {"name": name, "base": base_v, "slots": slots}
        except Exception:
            continue
    return _LEGEND_STANCE_DATA


def get_stance_info(hero_id, stance_id):
    """Exakte Stance inkl. Werten: {'label','short','kind','stats':[STR,DEX,DEF,SPD],'base':[...], 'unlock_level'} oder None."""
    try:
        sid = int(stance_id)
        hid = int(hero_id)
    except Exception:
        return None
    data = _load_stance_data().get(_legend_key(get_legend_name(hid)))
    if not data:
        return None
    if sid == 0:
        return {"label": "Basis-Stance", "short": "Basis", "kind": "base", "stats": list(data["base"]),
                "base": list(data["base"]), "unlock_level": 0}
    slot = data["slots"].get(sid)
    if not slot:
        return None
    kind, stat, stats, lvl = slot
    if kind == "normal":
        label = f"{_STAT_DE[stat]} (+{_STAT_SHORT[stat]})"
        short = _STAT_SHORT[stat]
    elif kind == "super":
        label = f"Super-{_STAT_DE[stat]} (+2 {_STAT_SHORT[stat]})"
        short = f"Super {_STAT_SHORT[stat]}"
    else:
        label = "Challenge-Stance (-2 alle)"
        short = "Challenge"
    return {"label": label, "short": short, "kind": kind, "stats": stats, "base": list(data["base"]),
            "unlock_level": lvl}


def format_stance_stats(stats):
    return " · ".join(f"{_STAT_SHORT[k]} {v}" for k, v in zip(_STAT_KEYS, stats))



_STANCE_MAP_CACHE = [None, None]

def load_stance_mappings():
    mt = os.path.getmtime(STANCE_MAP_FILE) if os.path.exists(STANCE_MAP_FILE) else -1
    if _STANCE_MAP_CACHE[0] == mt and _STANCE_MAP_CACHE[1] is not None:
        return {k: dict(v) for k, v in _STANCE_MAP_CACHE[1].items()}
    data = {k: dict(v) for k, v in DEFAULT_LEGEND_STANCES.items()}
    if mt != -1:
        try:
            with open(STANCE_MAP_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for hid, smap in loaded.items():
                    if isinstance(smap, dict):
                        data.setdefault(str(hid), {}).update({str(k): str(v) for k, v in smap.items()})
        except Exception:
            pass
    _STANCE_MAP_CACHE[0], _STANCE_MAP_CACHE[1] = mt, data
    return {k: dict(v) for k, v in data.items()}

def save_stance_mapping(hero_id, stance_id, stance_label):
    data = load_stance_mappings()
    hid_s = str(int(hero_id))
    sid_s = str(int(stance_id))
    data.setdefault(hid_s, {})[sid_s] = stance_label.strip()
    if _atomic_write_json(STANCE_MAP_FILE, data):
        _STANCE_MAP_CACHE[0] = None

def get_stance_name(hero_id, stance_id):
    if stance_id is None:
        return "Standard (Base)"
    sid = int(stance_id)
    # 1) Exakte Daten (Wiki-Tabelle + Slot-Reihenfolge) haben Vorrang vor alten Handzuordnungen
    if hero_id is not None:
        info = get_stance_info(hero_id, sid)
        if info:
            return f"{info['label']} – {format_stance_stats(info['stats'])}"
    if sid == 0:
        return "Standard (Base)"
    if hero_id is not None:
        mappings = load_stance_mappings()
        ov = mappings.get(str(int(hero_id)), {})
        if str(sid) in ov:
            return ov[str(sid)]
    if sid == 9:
        return "Challenge Stance (-2 Alle)"
    if 5 <= sid <= 8:
        return f"Super Stance #{sid - 4}"
    return f"Stance #{sid}"


_SKIN_MAP_CACHE = [None, None]

def load_skin_mappings():
    mt = os.path.getmtime(SKIN_MAP_FILE) if os.path.exists(SKIN_MAP_FILE) else -1
    if _SKIN_MAP_CACHE[0] == mt and _SKIN_MAP_CACHE[1] is not None:
        return dict(_SKIN_MAP_CACHE[1])
    data = dict(DEFAULT_SKIN_MAPPINGS)
    if mt != -1:
        try:
            with open(SKIN_MAP_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data.update({str(k): str(v) for k, v in loaded.items()})
        except Exception:
            pass
    _SKIN_MAP_CACHE[0], _SKIN_MAP_CACHE[1] = mt, data
    return dict(data)

def save_skin_mapping(costume_id, skin_name):
    data = load_skin_mappings()
    data[str(costume_id)] = skin_name.strip()
    if _atomic_write_json(SKIN_MAP_FILE, data):
        _SKIN_MAP_CACHE[0] = None

_LEGENDS_CACHE_LOCK = threading.Lock()
_LEGENDS_DYNAMIC = {}
_LEGENDS_NAME_TO_ID_DYNAMIC = {}
_LEGENDS_REV = 0
_LEGENDS_LAST_SYNC = 0.0
_LEGENDS_LAST_FAIL = 0.0
_LEGENDS_SYNC_TTL = 86400  # 24 Stunden Cache-Gültigkeit

_LEGENDS_CACHE_VERSION = 3  # v3: speichert zusätzlich die zwei Waffen jeder Legende

# legend_id -> (Waffe 1, Waffe 2), gefüllt aus /v1/static/legends (falls die API die Felder liefert)
_LEGEND_WEAPONS_DYNAMIC = {}


def _legend_key(name):
    """'Bödvar' -> 'bodvar', 'Lord Vraxx' -> 'lordvraxx' (für O(1)-Lookup & Reserve-Tabelle)."""
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s.lower())


_LEGEND_NAME_TO_ID_STATIC = {
    _legend_key(lname): int(lid)
    for lid, lname in BRAWLHALLA_LEGENDS.items()
    if lname
}


def _rebuild_dynamic_legend_index(legends_map):
    global _LEGENDS_NAME_TO_ID_DYNAMIC, _LEGENDS_REV
    _LEGENDS_NAME_TO_ID_DYNAMIC = {
        _legend_key(lname): int(lid)
        for lid, lname in (legends_map or {}).items()
        if lname
    }
    _LEGENDS_REV += 1


def _load_legends_cache_from_disk():
    global _LEGENDS_DYNAMIC, _LEGENDS_LAST_SYNC
    if not os.path.exists(LEGENDS_CACHE_FILE):
        return False
    try:
        with open(LEGENDS_CACHE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return False
        leg_map = raw.get("legends") if isinstance(raw.get("legends"), dict) else raw
        parsed = {}
        for k, v in leg_map.items():
            if str(k).isdigit() and isinstance(v, str) and v.strip():
                parsed[int(k)] = v.strip()
        if parsed:
            _LEGENDS_DYNAMIC = parsed
            _rebuild_dynamic_legend_index(parsed)
            w_map = raw.get("weapons") if isinstance(raw.get("weapons"), dict) else {}
            for wk, wv in w_map.items():
                if str(wk).isdigit() and isinstance(wv, (list, tuple)) and len(wv) == 2:
                    w1, w2 = normalize_weapon_name(wv[0]), normalize_weapon_name(wv[1])
                    if w1 and w2:
                        _LEGEND_WEAPONS_DYNAMIC[int(wk)] = (w1, w2)
            # Alte unvollständige Caches (nur Seite 1 bis 53 Onyx) erzwingen einen Neu-Sync
            c_ver = int(raw.get("cache_version") or 1)
            if c_ver >= _LEGENDS_CACHE_VERSION and len(parsed) >= 60:
                _LEGENDS_LAST_SYNC = float(raw.get("updated_at") or os.path.getmtime(LEGENDS_CACHE_FILE))
            else:
                _LEGENDS_LAST_SYNC = 0.0
            return True
    except Exception:
        pass
    return False

def _format_legend_display_name(entry):
    if not isinstance(entry, dict):
        return ""
    for k in ("bio_name", "legend_name", "name"):
        val = str(entry.get(k) or "").strip()
        if val:
            return val
    key_val = str(entry.get("legend_name_key") or "").strip()
    if key_val:
        return " ".join(w.capitalize() for w in key_val.replace("_", " ").split())
    return ""

def _extract_legend_rows(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("legends", "data", "results"):
            if isinstance(data.get(k), list):
                return data[k]
    return []

def ensure_legends_synced_v1(force=False):
    """
    Synchronisiert ALLE offiziellen legend_id -> Legendenname Zuordnungen über alle Seiten
    der keylosen Brawlhalla API v1 (GET /v1/static/legends?page=1, 2, ...) und speichert
    sie in legends_cache.json (mit 10-Minuten-Fehler-Cooldown gegen API-Spam).
    """
    global _LEGENDS_DYNAMIC, _LEGENDS_LAST_SYNC, _LEGENDS_LAST_FAIL
    with _LEGENDS_CACHE_LOCK:
        if not _LEGENDS_DYNAMIC:
            _load_legends_cache_from_disk()
        now_ts = time.time()
        if not force and len(_LEGENDS_DYNAMIC) >= 55 and (now_ts - _LEGENDS_LAST_SYNC) < _LEGENDS_SYNC_TTL:
            return True
        if not force and _LEGENDS_LAST_FAIL > 0 and (now_ts - _LEGENDS_LAST_FAIL) < 600:
            return bool(_LEGENDS_DYNAMIC)

    parsed = {}
    parsed_weapons = {}
    try:
        for page in range(1, 11):
            url = f"https://api.brawlhalla.com/v1/static/legends?page={page}"
            try:
                data = _http_get_json_v1(url, timeout=8)
            except urllib.error.HTTPError as he:
                if he.code == 404 and page > 1:
                    break
                raise
            rows = _extract_legend_rows(data)
            if not rows:
                break
            added_on_page = 0
            for item in rows:
                if not isinstance(item, dict):
                    continue
                lid = item.get("legend_id") if item.get("legend_id") is not None else item.get("id")
                if lid is None or not str(lid).strip().isdigit():
                    continue
                lid_int = int(lid)
                lname = _format_legend_display_name(item)
                if lname and lid_int not in parsed:
                    parsed[lid_int] = lname
                    added_on_page += 1
                w_pair = _extract_legend_weapon_pair(item)
                if w_pair:
                    parsed_weapons[lid_int] = w_pair
            if added_on_page == 0:
                break

        if parsed:
            now_ts = time.time()
            with _LEGENDS_CACHE_LOCK:
                _LEGENDS_DYNAMIC = parsed
                _LEGENDS_LAST_SYNC = now_ts
                if parsed_weapons:
                    _LEGEND_WEAPONS_DYNAMIC.clear()
                    _LEGEND_WEAPONS_DYNAMIC.update(parsed_weapons)
                _rebuild_dynamic_legend_index(parsed)
            _atomic_write_json(LEGENDS_CACHE_FILE, {
                "cache_version": _LEGENDS_CACHE_VERSION,
                "updated_at": now_ts,
                "source": "api.brawlhalla.com/v1/static/legends",
                "count": len(parsed),
                "legends": {str(k): v for k, v in sorted(parsed.items())},
                "weapons": {str(k): list(v) for k, v in sorted(parsed_weapons.items())}
            })
            return True
    except Exception:
        with _LEGENDS_CACHE_LOCK:
            _LEGENDS_LAST_FAIL = time.time()
    return bool(_LEGENDS_DYNAMIC)

def get_legend_name(hero_id):
    if hero_id is None:
        return "Unbekannt"
    try:
        hid = int(hero_id)
    except Exception:
        return "Unbekannt"
    if hid <= 0:
        return "Unbekannt"
    if not _LEGENDS_DYNAMIC:
        with _LEGENDS_CACHE_LOCK:
            if not _LEGENDS_DYNAMIC:
                _load_legends_cache_from_disk()
    if hid in _LEGENDS_DYNAMIC:
        return _LEGENDS_DYNAMIC[hid]
    return BRAWLHALLA_LEGENDS.get(hid, f"Legende #{hid}")

def normalize_weapon_name(raw):
    """'RocketLance' / 'rocket_lance' / 'Katar' / 'Fists' -> einheitlicher Anzeigename (oder '' wenn leer)."""
    s = str(raw or "").strip()
    if not s:
        return ""
    key = re.sub(r"[^a-z]", "", s.lower())
    if key in _WEAPON_ALIASES:
        return _WEAPON_ALIASES[key]
    return " ".join(w.capitalize() for w in re.split(r"[\s_]+", s) if w)


def _extract_legend_weapon_pair(item):
    """Liest Waffe 1/2 aus einem Legenden-Eintrag der API (unterstützt mehrere mögliche Feldnamen)."""
    if not isinstance(item, dict):
        return None
    w1 = w2 = ""
    for k1, k2 in (("weapon_one", "weapon_two"), ("weaponone", "weapontwo"), ("weapon1", "weapon2"),
                   ("weapon_1", "weapon_2"), ("weaponOne", "weaponTwo")):
        if item.get(k1) and item.get(k2):
            w1, w2 = item.get(k1), item.get(k2)
            break
    if not (w1 and w2) and isinstance(item.get("weapons"), list) and len(item["weapons"]) >= 2:
        a, b = item["weapons"][0], item["weapons"][1]
        if isinstance(a, dict):
            a = a.get("name") or a.get("weapon_name") or ""
        if isinstance(b, dict):
            b = b.get("name") or b.get("weapon_name") or ""
        w1, w2 = a, b
    w1, w2 = normalize_weapon_name(w1), normalize_weapon_name(w2)
    return (w1, w2) if (w1 and w2) else None


def get_legend_weapons(hero_id=None, legend_name=""):
    """Liefert (Waffe 1, Waffe 2) einer Legende: zuerst API-Daten, sonst Reserve-Tabelle, sonst None."""
    hid = None
    try:
        hid = int(hero_id) if hero_id is not None else None
    except Exception:
        hid = None
    if hid and hid in _LEGEND_WEAPONS_DYNAMIC:
        return _LEGEND_WEAPONS_DYNAMIC[hid]
    if not hid and legend_name:
        hid = _legend_id_by_name(legend_name)
    raw = LEGEND_WEAPONS_FALLBACK_RAW.get(hid) if hid else None
    if raw:
        return (normalize_weapon_name(raw[0]), normalize_weapon_name(raw[1]))
    return None


def _legend_id_by_name(name):
    """'Bödvar' / 'BODVAR' / 'bodvar' -> 3 in O(1) über Reverse-Index (API-Cache + eingebaute Tabelle)."""
    key = _legend_key(name)
    if not key:
        return None
    lid = _LEGENDS_NAME_TO_ID_DYNAMIC.get(key)
    if lid is not None:
        return lid
    return _LEGEND_NAME_TO_ID_STATIC.get(key)


# Felder der Spieler-Stats pro Legende (Brawlhalla-API). Zeit in Sekunden.
_WEAPON_SLOT_FIELDS = {
    "one": {
        "dmg": ("damageweaponone", "damage_weapon_one", "damageWeaponOne"),
        "ko": ("koweaponone", "ko_weapon_one", "koWeaponOne"),
        "time": ("timeheldweaponone", "time_held_weapon_one", "timeHeldWeaponOne"),
    },
    "two": {
        "dmg": ("damageweapontwo", "damage_weapon_two", "damageWeaponTwo"),
        "ko": ("koweapontwo", "ko_weapon_two", "koWeaponTwo"),
        "time": ("timeheldweapontwo", "time_held_weapon_two", "timeHeldWeaponTwo"),
    },
}
_EXTRA_DAMAGE_FIELDS = {
    "Unbewaffnet": {"dmg": ("damageunarmed", "damage_unarmed", "damageUnarmed"), "ko": ("kounarmed", "ko_unarmed", "koUnarmed")},
    "Wurf-Waffen": {"dmg": ("damagethrownitem", "damage_thrown_item", "damageThrownItem"), "ko": ("kothrownitem", "ko_thrown_item", "koThrownItem")},
    "Gadgets": {"dmg": ("damagegadgets", "damage_gadgets", "damageGadgets"), "ko": ("kogadgets", "ko_gadgets", "koGadgets")},
}


def _num_field(d, keys):
    """Erster vorhandene Zahlenwert aus mehreren möglichen Feldnamen; None wenn keines existiert."""
    for k in keys:
        if k in d and d.get(k) not in (None, ""):
            try:
                return float(d.get(k))
            except Exception:
                return None
    return None


def aggregate_api_weapon_stats(raw_legends):
    """
    Summiert die API-Waffenwerte aller Legenden pro Waffe auf.
    Liefert (weapons_list, meta). weapons_list ist leer, wenn die API keine Waffenfelder schickt.
    """
    acc = {}
    extras = {}
    has_fields = False
    unmapped = []
    for lg in raw_legends or []:
        if not isinstance(lg, dict):
            continue
        lid = lg.get("legend_id") or lg.get("legendId") or lg.get("hero_id")
        lname = str(lg.get("legend_name_key") or lg.get("legendNameKey") or lg.get("legend_name") or lg.get("legendName") or lg.get("name") or "").strip()
        if not lname and lid is not None:
            lname = get_legend_name(lid)
        pair = get_legend_weapons(lid, lname)
        slot_vals = {}
        for slot, fmap in _WEAPON_SLOT_FIELDS.items():
            vals = {m: _num_field(lg, keys) for m, keys in fmap.items()}
            if any(v is not None for v in vals.values()):
                has_fields = True
            slot_vals[slot] = {m: (v or 0.0) for m, v in vals.items()}
        has_values = any(any(v > 0 for v in sv.values()) for sv in slot_vals.values())
        if has_values and not pair:
            unmapped.append(lname.title() if lname else f"#{lid}")
        elif has_values:
            for idx, slot in enumerate(("one", "two")):
                wname = pair[idx]
                sv = slot_vals[slot]
                row = acc.setdefault(wname, {"name": wname, "damage": 0.0, "kos": 0.0, "time_sec": 0.0, "legends": {}})
                row["damage"] += sv["dmg"]
                row["kos"] += sv["ko"]
                row["time_sec"] += sv["time"]
                if sv["time"] > 0 or sv["dmg"] > 0:
                    disp = lname.title() if lname else f"#{lid}"
                    row["legends"][disp] = row["legends"].get(disp, 0.0) + sv["time"]
        for ename, fmap in _EXTRA_DAMAGE_FIELDS.items():
            dmg = _num_field(lg, fmap["dmg"])
            ko = _num_field(lg, fmap["ko"])
            if dmg is None and ko is None:
                continue
            e = extras.setdefault(ename, {"name": ename, "damage": 0.0, "kos": 0.0})
            e["damage"] += dmg or 0.0
            e["kos"] += ko or 0.0

    total_time = sum(r["time_sec"] for r in acc.values()) or 0.0
    out = []
    for r in acc.values():
        mins = r["time_sec"] / 60.0
        top_leg = sorted(r["legends"].items(), key=lambda kv: -kv[1])[:3]
        out.append({
            "name": r["name"],
            "time_held_sec": int(round(r["time_sec"])),
            "time_share": round(r["time_sec"] / total_time * 100.0, 1) if total_time > 0 else 0.0,
            "damage": int(round(r["damage"])),
            "kos": int(round(r["kos"])),
            "dmg_per_min": round(r["damage"] / mins, 1) if mins >= 1 else 0.0,
            "kos_per_hour": round(r["kos"] / (mins / 60.0), 1) if mins >= 10 else 0.0,
            "top_legends": [k for k, _ in top_leg],
        })
    out.sort(key=lambda x: (-x["time_held_sec"], -x["damage"]))
    meta = {
        "has_weapon_fields": has_fields,
        "unmapped_legends": sorted(set(unmapped)),
        "extras": [{"name": e["name"], "damage": int(round(e["damage"])), "kos": int(round(e["kos"]))} for e in extras.values()],
    }
    return out, meta


def get_skin_name(costume_id, hero_id=None):
    if costume_id is None or int(costume_id) == 0:
        return "Base Skin"
    mappings = load_skin_mappings()
    cid_str = str(int(costume_id))
    if cid_str in mappings:
        return mappings[cid_str]
    return f"Skin #{cid_str}"

_COLOR_MAP_CACHE = [None, None]

def load_color_mappings():
    mt = os.path.getmtime(COLOR_MAP_FILE) if os.path.exists(COLOR_MAP_FILE) else -1
    if _COLOR_MAP_CACHE[0] == mt and _COLOR_MAP_CACHE[1] is not None:
        return dict(_COLOR_MAP_CACHE[1])
    data = {}
    if mt != -1:
        try:
            with open(COLOR_MAP_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    if isinstance(v, (list, tuple)) and len(v) >= 2:
                        data[str(k)] = (str(v[0]), str(v[1]))
                    elif isinstance(v, dict) and v.get("name"):
                        data[str(k)] = (str(v["name"]), str(v.get("hex", "#38bdf8")))
                    elif isinstance(v, str) and v.strip():
                        data[str(k)] = (v.strip(), "#38bdf8")
        except Exception:
            pass
    _COLOR_MAP_CACHE[0], _COLOR_MAP_CACHE[1] = mt, data
    return dict(data)

def save_color_mapping(color_id, color_name, color_hex="#38bdf8"):
    cid_str = str(int(color_id))
    clean_name = (color_name or "").strip()
    if not clean_name:
        return
    clean_hex = (color_hex or "#38bdf8").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", clean_hex):
        clean_hex = "#38bdf8"
    data = load_color_mappings()
    data[cid_str] = (clean_name, clean_hex)
    serializable = {k: [v[0], v[1]] for k, v in data.items()}
    if _atomic_write_json(COLOR_MAP_FILE, serializable):
        _COLOR_MAP_CACHE[0] = None

def get_color_info(color_id):
    if color_id is None:
        return "Standard", "#94a3b8"
    try:
        cid = int(color_id)
    except Exception:
        return "Standard", "#94a3b8"
    custom_map = load_color_mappings()
    if str(cid) in custom_map:
        return custom_map[str(cid)]
    return BRAWLHALLA_COLORS.get(cid, (f"Farbe #{cid}", "#64748b"))

def clean_map_name_from_filename(replay_fn):
    base = os.path.splitext(os.path.basename(replay_fn or ""))[0]
    base = re.sub(r"^\[[^\]]+\]\s*", "", base)
    base = re.sub(r"\s*\(\d+\)\s*$", "", base)
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", base).strip()
    low = spaced.lower()
    if low == "small fortressof":
        return "Small Fortress of Lions"
    if low in ("small big world", "smallbigworld"):
        return "Small Big World"
    if low in ("demonisle", "demon isle", "demon island"):
        return "Demonisle"
    return spaced or "Unbekannte Map"

def _wiki_fetch_image_url(search_term):
    """Sucht über die offizielle Brawlhalla-Wiki-API nach dem passenden Skin- oder Legenden-PNG."""
    headers = {"User-Agent": "BrawlhallaLiveTracker/13.0 (Desktop Python App)"}
    clean_title = search_term.strip().replace(" ", "_")
    direct_candidates = [f"File:{clean_title}.png", f"File:{clean_title}_Skin.png"]
    try:
        titles_q = urllib.parse.quote("|".join(direct_candidates))
        url = f"https://brawlhalla.wiki.gg/api.php?action=query&titles={titles_q}&prop=imageinfo&iiprop=url&format=json"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for page in data.get("query", {}).get("pages", {}).values():
            ii = page.get("imageinfo")
            if ii and ii[0].get("url"):
                return ii[0]["url"]
    except Exception:
        pass

    try:
        q = urllib.parse.quote(search_term.strip())
        url = f"https://brawlhalla.wiki.gg/api.php?action=query&list=search&srnamespace=6&srlimit=5&srsearch={q}&format=json"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            sdata = json.loads(resp.read().decode("utf-8"))
        hits = sdata.get("query", {}).get("search", [])
        png_titles = [h["title"] for h in hits if h.get("title", "").lower().endswith(".png")]
        if png_titles:
            t_q = urllib.parse.quote(png_titles[0])
            url2 = f"https://brawlhalla.wiki.gg/api.php?action=query&titles={t_q}&prop=imageinfo&iiprop=url&format=json"
            req2 = urllib.request.Request(url2, headers=headers)
            with urllib.request.urlopen(req2, timeout=5) as resp2:
                idata = json.loads(resp2.read().decode("utf-8"))
            for page in idata.get("query", {}).get("pages", {}).values():
                ii = page.get("imageinfo")
                if ii and ii[0].get("url"):
                    return ii[0]["url"]
    except Exception:
        pass
    return None

def get_local_cached_skin_image_path(legend_name, skin_name):
    """Prüft ausschließlich den lokalen skin_cache ohne Netzwerk-Wartezeit (0 ms)."""
    if not os.path.isdir(SKIN_CACHE_DIR):
        return None
    queries = []
    if skin_name and not skin_name.startswith("Skin #") and skin_name.lower() != "base skin":
        queries.append(skin_name)
        if legend_name and legend_name not in skin_name and not legend_name.startswith("Legende #"):
            queries.append(f"{skin_name} {legend_name}")
    if legend_name and legend_name != "Unbekannt" and not legend_name.startswith("Legende #"):
        queries.append(legend_name)
    for q in queries:
        safe_q = re.sub(r"[^a-zA-Z0-9_\-]", "_", q.strip().lower())
        cache_path = os.path.join(SKIN_CACHE_DIR, f"{safe_q}.png")
        if os.path.exists(cache_path) and os.path.getsize(cache_path) > 500:
            return cache_path
    return None

_SKIN_MISS_CACHE = {}
_SKIN_MISS_TTL = 1800  # 30 Minuten Negativ-Cache für nicht existierende Wiki-Bilder

def get_cached_skin_image_path(legend_name, skin_name):
    """Lädt das echte Skin-PNG (oder Legenden-Porträt als Fallback) aus dem lokalen Cache oder vom Brawlhalla-Wiki."""
    os.makedirs(SKIN_CACHE_DIR, exist_ok=True)
    headers = {"User-Agent": _BROWSER_HEADERS["User-Agent"]}

    queries = []
    if skin_name and not skin_name.startswith("Skin #") and skin_name.lower() != "base skin":
        queries.append(skin_name)
        if legend_name and legend_name not in skin_name and not legend_name.startswith("Legende #"):
            queries.append(f"{skin_name} {legend_name}")
    if legend_name and legend_name != "Unbekannt" and not legend_name.startswith("Legende #"):
        queries.append(legend_name)

    for q in queries:
        safe_q = re.sub(r"[^a-zA-Z0-9_\-]", "_", q.strip().lower())
        cache_path = os.path.join(SKIN_CACHE_DIR, f"{safe_q}.png")
        if os.path.exists(cache_path) and os.path.getsize(cache_path) > 500:
            return cache_path

        miss_ts = _SKIN_MISS_CACHE.get(safe_q)
        if miss_ts and (time.time() - miss_ts) < _SKIN_MISS_TTL:
            continue

        img_url = _wiki_fetch_image_url(q)
        if img_url:
            try:
                req = urllib.request.Request(img_url, headers=headers)
                with urllib.request.urlopen(req, timeout=7) as resp:
                    raw_img = resp.read()
                if len(raw_img) > 500:
                    with open(cache_path, "wb") as f:
                        f.write(raw_img)
                    _SKIN_MISS_CACHE.pop(safe_q, None)
                    return cache_path
            except Exception:
                pass
        else:
            _SKIN_MISS_CACHE[safe_q] = time.time()
    return None


_ROMAN_TO_DIGIT = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
_DIGIT_TO_ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V"}

def _parse_rank_tier_parts(tier_label, elo=0):
    raw = str(tier_label or "").strip()
    if not raw or raw.lower() == "unranked":
        raw = elo_to_detailed_rank_tier(elo)
    low = raw.lower()
    if "valhallan" in low:
        return "Valhallan", "", "Valhallan"
    if "diamond" in low:
        return "Diamond", "", "Diamond"
    for main in ("Platinum", "Gold", "Silver", "Bronze", "Tin"):
        if main.lower() in low:
            sub = ""
            m_sub = re.search(r"\b([0-5])\b", low)
            if m_sub:
                sub = m_sub.group(1)
            else:
                m_rom = re.search(r"\b(i{1,3}|iv|v)\b", low)
                if m_rom:
                    sub = _ROMAN_TO_DIGIT.get(m_rom.group(1), "")
            if not sub and elo and int(elo) > 0:
                det = elo_to_detailed_rank_tier(elo)
                if det.startswith(main):
                    m2 = re.search(r"\b([0-5])\b", det)
                    if m2:
                        sub = m2.group(1)
            norm = f"{main} {sub}".strip()
            return main, sub, norm
    return "Unranked", "", "Unranked"

_EMBEDDED_URI_CACHE = {}
_CUSTOM_BANNER_DIR_CACHE = {"mtime": None, "files": {}}
_CUSTOM_BANNER_URI_CACHE = {}

def _get_custom_rank_banner_path(tier_label, elo=0):
    """Schneller mtime-gecachter Lookup in rank_banners/ für optionale eigene Overrides."""
    main, sub, norm = _parse_rank_tier_parts(tier_label, elo)
    if main == "Unranked" or not os.path.isdir(RANK_BANNERS_DIR):
        return None
    try:
        dir_mtime = os.path.getmtime(RANK_BANNERS_DIR)
        if _CUSTOM_BANNER_DIR_CACHE["mtime"] != dir_mtime:
            mapping = {}
            for fn in os.listdir(RANK_BANNERS_DIR):
                ext = os.path.splitext(fn)[1].lower()
                if ext not in (".png", ".webp", ".jpg", ".jpeg"):
                    continue
                fp = os.path.join(RANK_BANNERS_DIR, fn)
                if os.path.isfile(fp) and os.path.getsize(fp) > 200:
                    stem = os.path.splitext(fn)[0].strip().lower()
                    stem_us = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
                    mapping[stem] = fp
                    mapping[stem_us] = fp
            _CUSTOM_BANNER_DIR_CACHE["mtime"] = dir_mtime
            _CUSTOM_BANNER_DIR_CACHE["files"] = mapping
    except Exception:
        return None

    files = _CUSTOM_BANNER_DIR_CACHE["files"]
    if not files:
        return None
    slug_us = re.sub(r"[^a-z0-9]+", "_", norm.lower()).strip("_")
    slug_sp = norm.lower().strip()
    slug_compact = slug_us.replace("_", "")
    rom = _DIGIT_TO_ROMAN.get(str(sub), "").lower() if sub else ""
    candidates = [slug_us, slug_sp, slug_compact]
    if rom:
        candidates.extend([f"{main.lower()}_{rom}", f"{main.lower()} {rom}"])
    for cand in candidates:
        fp = files.get(cand)
        if fp and os.path.exists(fp):
            return fp
    return None

def _file_to_image_data_uri(path):
    if not path or not os.path.exists(path):
        return ""
    try:
        mt = os.path.getmtime(path)
        cached = _CUSTOM_BANNER_URI_CACHE.get(path)
        if cached and cached[0] == mt:
            return cached[1]
        ext = os.path.splitext(path)[1].lower()
        mime = "image/webp" if ext == ".webp" else ("image/jpeg" if ext in (".jpg", ".jpeg") else "image/png")
        with open(path, "rb") as f:
            uri = f"data:{mime};base64,{base64.b64encode(f.read()).decode('ascii')}"
        _CUSTOM_BANNER_URI_CACHE[path] = (mt, uri)
        return uri
    except Exception:
        return ""

try:
    from rank_banners_data import EMBEDDED_RANK_BANNERS
except ImportError:
    EMBEDDED_RANK_BANNERS = {}

def get_embedded_rank_banner_uri(tier_label, elo=0):
    """Liefert das eingebettete Original-Brawlhalla-Banner in O(1) aus dem RAM-Cache."""
    main, sub, _ = _parse_rank_tier_parts(tier_label, elo)
    if main == "Unranked":
        return ""
    ml = main.lower()
    if ml in ("diamond", "valhallan"):
        key = ml
    else:
        sub_str = str(sub).strip() if str(sub).strip() in ("0", "1", "2", "3", "4", "5") else "0"
        key = f"{ml}_{sub_str}"
    cached = _EMBEDDED_URI_CACHE.get(key)
    if cached is not None:
        return cached
    b64 = EMBEDDED_RANK_BANNERS.get(key, "") or EMBEDDED_RANK_BANNERS.get(f"{ml}_0", "")
    uri = f"data:image/png;base64,{b64}" if b64 else ""
    _EMBEDDED_URI_CACHE[key] = uri
    return uri

def get_rank_badge_info(tier_label, elo=0, allow_fetch=False):
    """
    Optimierte Rang-Banner-Auflösung (sofort & 100 % offline):
      1) Optionaler lokaler Override in rank_banners/ (mtime-gecacht)
      2) Alle 32 verlustfrei eingebetteten Original-Brawlhalla-Banner (RAM-gecacht)
    """
    custom_p = _get_custom_rank_banner_path(tier_label, elo)
    if custom_p:
        uri = _file_to_image_data_uri(custom_p)
        if uri:
            return uri, f"Lokal (rank_banners/{os.path.basename(custom_p)})"

    emb_uri = get_embedded_rank_banner_uri(tier_label, elo)
    if emb_uri:
        return emb_uri, "Original-Banner (In-Game)"

    return "", ""


class _ReplayBitReader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.total = len(data) * 8

    def read_bits(self, n: int) -> int:
        if self.pos + n > self.total:
            raise EOFError("Bitstream end")
        val = 0
        for _ in range(n):
            b = (self.data[self.pos >> 3] >> (7 - (self.pos & 7))) & 1
            val = (val << 1) | b
            self.pos += 1
        return val

    def read_bool(self) -> bool:
        return self.read_bits(1) == 1

    def read_uint16(self) -> int:
        return self.read_bits(16)

    def read_uint32(self) -> int:
        return self.read_bits(32)

    def read_string(self) -> str:
        ln = self.read_uint16()
        if ln > 256:
            raise ValueError("Invalid string length")
        raw = bytes(self.read_bits(8) for _ in range(ln))
        return raw.decode("utf-8", errors="replace")

def _parse_patch11_header_exact(plain: bytes):
    """Liest Level-ID, Playlist (inkl. Custom mit playlist_id=0) sowie pro Spieler Name, ID, Legende, Skin, Stance & Farbe bitgenau aus."""
    br = _ReplayBitReader(plain)
    _version = br.read_uint32()
    pkt3 = br.read_bits(4)
    if pkt3 != 3:
        return None
    _seed = br.read_uint32()
    playlist_id = br.read_uint32()
    playlist_name = br.read_string() if playlist_id != 0 else ""
    _online = br.read_bool()
    pkt4 = br.read_bits(4)
    if pkt4 != 4:
        return None
    settings = [br.read_uint32() for _ in range(16)]
    level_id = settings[-1]
    starting_stocks = settings[4] if (1 <= settings[4] <= 99) else 3
    _hero_count = br.read_uint16()

    players = {}
    for _ in range(8):
        if not br.read_bool():
            break
        ent_id = br.read_uint32()
        _acc_id = br.read_uint32()
        name = br.read_string().strip()
        color_id = br.read_uint32()
        _spawn_bot = br.read_uint32()
        _companion = br.read_uint32()
        _emitter = br.read_uint32()
        _theme = br.read_uint32()
        _taunts = [br.read_uint32() for _ in range(8)]
        _win_t = br.read_uint16()
        _lose_t = br.read_uint16()
        _u1 = br.read_uint16()
        _u2 = br.read_uint16()
        _b1 = br.read_bool()
        rem_32 = [br.read_uint32() for _ in range(12)]
        _tail_24 = br.read_bits(24)
        hero_id = rem_32[9] >> 10
        costume_id = rem_32[10] >> 10
        stance = rem_32[11] >> 10
        if name:
            players[ent_id] = {
                "name": name,
                "acc_id": _acc_id,
                "color_id": color_id,
                "hero_id": hero_id,
                "costume_id": costume_id,
                "stance": stance
            }
    if not players:
        return None
    return {
        "level_id": level_id,
        "playlist_id": playlist_id,
        "playlist": playlist_name,
        "starting_stocks": starting_stocks,
        "player_count": len(players),
        "players": players
    }


# ================= HINTERGRUND- & FARB-THEMES (DEFAULT + MAP-FARBEN + CUSTOM) =================
def _is_valid_hex(color_str):
    return isinstance(color_str, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", color_str.strip()))

def _hex_to_rgb(hex_col):
    h = hex_col.strip().lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

def _rgb_to_hex(r, g, b):
    return f"#{max(0, min(255, int(round(r)))):02x}{max(0, min(255, int(round(g)))):02x}{max(0, min(255, int(round(b)))):02x}"

def _blend_hex(c1, c2, ratio):
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex(r1 + (r2 - r1) * ratio, g1 + (g2 - g1) * ratio, b1 + (b2 - b1) * ratio)

def _is_light_color(hex_col):
    r, g, b = _hex_to_rgb(hex_col)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return lum > 0.60


def build_custom_theme(custom_bg, custom_fg, custom_accent=None):
    bg = custom_bg.strip() if _is_valid_hex(custom_bg) else "#0b132b"
    fg = custom_fg.strip() if _is_valid_hex(custom_fg) else "#1c2541"
    acc = custom_accent.strip() if _is_valid_hex(custom_accent) else "#38bdf8"

    light_fg = _is_light_color(fg)
    text_main = "#0f172a" if light_fg else "#f8fafc"
    text_muted = "#334155" if light_fg else _blend_hex(fg, "#e2e8f0", 0.58)
    bg_mode = _blend_hex(bg, fg, 0.45)
    bg_btn = _blend_hex(fg, "#000000" if light_fg else "#ffffff", 0.14)
    border = _blend_hex(fg, acc, 0.55)
    bg_sub = _blend_hex(bg, fg, 0.25)
    active_btn_end = _blend_hex(acc, "#000000", 0.30)
    active_btn_text = "#0f172a" if _is_light_color(acc) else "#ffffff"

    return {
        "name": "Custom (Eigene Farben)",
        "bg_main": bg,
        "bg_mode": bg_mode,
        "bg_panel": fg,
        "bg_card": fg,
        "bg_sub": bg_sub,
        "bg_btn": bg_btn,
        "border": border,
        "accent": acc,
        "active_btn": acc,
        "active_btn_end": active_btn_end,
        "active_btn_text": active_btn_text,
        "text_main": text_main,
        "text_muted": text_muted,
        "motif": "arena"
    }

def get_bg_theme(theme_key, cfg=None):
    if theme_key == "custom":
        cfg = cfg or {}
        return build_custom_theme(
            cfg.get("custom_bg", "#0b132b"),
            cfg.get("custom_fg", "#1c2541"),
            cfg.get("custom_accent", "#38bdf8")
        )
    return BACKGROUND_THEMES.get(theme_key or "default", BACKGROUND_THEMES["default"])

def _fast_xor_64(data: bytes, key64: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return b""
    full_key = (key64 * ((n // 64) + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(full_key, "big")).to_bytes(n, "big")

BRAWLHALLA_XOR_KEY = bytes.fromhex(
    "6b10de3c444bd146a01052c1b231d36afbac11de066808788cd5b3f96a40d613"
    "0cae9dc5d46b5472fc575d1a0673c2514bb0c98c7804117aef743e4639a0c7a6"
)

def _shift_bytes(data: bytes, shift: int) -> bytes:
    """Verschiebt einen Byte-Puffer um 0..7 Bits für nicht byte-ausgerichtete Bitstreams."""
    if shift == 0 or not data:
        return data
    inv = 8 - shift
    n = len(data)
    out = bytearray(n)
    for i in range(n - 1):
        out[i] = ((data[i] << shift) | (data[i + 1] >> inv)) & 0xFF
    out[n - 1] = (data[n - 1] << shift) & 0xFF
    return bytes(out)

def _decode_deaths_packet(plain: bytes, valid_eids=None):
    """
    Dekodiert das exakte Brawlhalla Patch-11.01 Packet 5 (Deaths) direkt vor Packet 2 (End = 0010)
    am Ende der entschlüsselten Replay-Datei (unterstützt auch Custom-Slot-IDs 1..8 & hohe Stock-Zahlen).
    Struktur: [0101] + N * (1 Bit Flag + 5 Bit Entity-ID + 32 Bit Timestamp) + [0] + [0010] + Padding.
    """
    allowed = set(valid_eids) if valid_eids else {1, 2, 3, 4, 5, 6, 7, 8}
    tail_bytes = plain[-256:] if len(plain) > 256 else plain
    all_bits = "".join(f"{b:08b}" for b in tail_bytes)

    for pad in range(8):
        if pad == 0:
            candidate = all_bits
        else:
            if any(ch != "0" for ch in all_bits[-pad:]):
                continue
            candidate = all_bits[:-pad]

        if not candidate.endswith("00010"):
            continue

        pos = len(candidate) - 5  # direkt vor Stop-Bit '0' + Packet 2 '0010'
        deaths = []
        prev_ts = -1
        while pos >= 38:
            chunk = candidate[pos - 38 : pos]
            flag = chunk[0]
            eid = int(chunk[1:6], 2)
            ts = int(chunk[6:38], 2)
            if flag == "1" and eid in allowed and ts >= prev_ts and ts < 5000000:
                deaths.append((eid, ts))
                prev_ts = ts
                pos -= 38
            else:
                break

        # Prüfe ob direkt vor den Death-Einträgen der Packet-5-Header "0101" steht
        if pos >= 4 and candidate[pos - 4 : pos] == "0101":
            return deaths, True

    return [], False

# Brawlhalla-ID -> Profilname (v0.91). Das Replay speichert neben dem Namen auch die Account-ID jedes Spielers.
# So wird man auch erkannt, wenn der Profilname nicht exakt dem Ingame-Namen entspricht oder der Name geändert wurde.
PROFILE_ID_MAP = {}


def set_profile_id_map(profiles):
    m = {}
    for pname, pdata in (profiles or {}).items():
        bid = re.sub(r"\D+", "", str((pdata or {}).get("brawlhalla_id") or "") if isinstance(pdata, dict) else "")
        if bid:
            try:
                m[int(bid)] = pname
            except ValueError:
                pass
    PROFILE_ID_MAP.clear()
    PROFILE_ID_MAP.update(m)


def parse_brawlhalla_replay_pure_python(replay_path, known_profiles, fallback_profile=""):
    """
    Vollautomatischer Brawlhalla Patch-11.01 Replay-Decoder (reines Python: zlib + 64-Byte XOR + Bitstream).
    Liest automatisch: Profilname, Gegnername, Spielmodus, Map, Legenden-ID, Skin-ID, Stance, Farbe,
    Stock-Stand, Match-Dauer, KO-Zeitpunkte und WIN/LOSS!
    """
    with open(replay_path, "rb") as f:
        raw = f.read()
    if len(raw) < 20:
        return None, "Datei zu klein / leer"

    try:
        dec = zlib.decompress(raw)
    except zlib.error as ze:
        return None, f"Zlib-Fehler: {ze}"

    plain = _fast_xor_64(dec, BRAWLHALLA_XOR_KEY)

    exact_hdr = None
    try:
        exact_hdr = _parse_patch11_header_exact(plain)
    except Exception:
        exact_hdr = None

    playlist_raw = ""
    playlist_id = None
    level_id = None
    starting_stocks = 3
    players = {}
    player_meta = {}

    if exact_hdr:
        playlist_raw = exact_hdr.get("playlist", "")
        playlist_id = exact_hdr.get("playlist_id")
        level_id = exact_hdr.get("level_id")
        starting_stocks = int(exact_hdr.get("starting_stocks") or 3)
        if int(exact_hdr.get("player_count") or 0) > 2:
            return {"ignored": True, "reason": f"Kein 1v1-Match ({exact_hdr.get('player_count')} Spieler)"}, ""
        for eid, pinfo in exact_hdr.get("players", {}).items():
            players[eid] = pinfo["name"]
            player_meta[eid] = pinfo
    else:
        header = plain[:1200]
        s4 = _shift_bytes(header, 4)
        m_pl = re.search(rb"PlaylistType_[A-Za-z0-9_]+", s4)
        if m_pl:
            playlist_raw = m_pl.group(0).decode("ascii", errors="ignore")

        shifted_headers = {sh: _shift_bytes(header, sh) for sh in range(8)}
        for ent_id, pref_shifts in [(1, [2, 0, 1, 3, 4, 5, 6, 7]), (2, [4, 0, 1, 2, 3, 5, 6, 7])]:
            marker = ent_id.to_bytes(4, "big")
            for sh in pref_shifts:
                sb = shifted_headers[sh]
                pos = sb.find(marker)
                while pos != -1 and pos < 900:
                    if pos + 10 < len(sb):
                        str_len = (sb[pos + 8] << 8) | sb[pos + 9]
                        if 1 <= str_len <= 40 and pos + 10 + str_len <= len(sb):
                            name_bytes = sb[pos + 10 : pos + 10 + str_len]
                            if all(32 <= b <= 126 or b >= 192 for b in name_bytes):
                                try:
                                    name_str = name_bytes.decode("utf-8").strip()
                                    if name_str and any(c.isalnum() for c in name_str):
                                        players[ent_id] = name_str
                                        fb_acc_id = int.from_bytes(sb[pos + 4 : pos + 8], "big")
                                        if 1000 <= fb_acc_id <= 999999999:
                                            player_meta[ent_id] = {"name": name_str, "acc_id": fb_acc_id}
                                        break
                                except UnicodeDecodeError:
                                    pass
                    pos = sb.find(marker, pos + 1)
                if ent_id in players:
                    break

    pl_low = playlist_raw.lower()
    if any(k in pl_low for k in ["2v2", "ffa", "freeforall", "brawl"]):
        return {"ignored": True, "reason": f"Kein 1v1-Modus ({playlist_raw})"}, ""

    is_ranked = ("ranked" in pl_low) and ("unranked" not in pl_low)
    is_custom = (playlist_id == 0) or ("custom" in pl_low) or (not playlist_raw.strip())
    mode_str = "Ranked" if is_ranked else ("Custom" if is_custom else "Unranked")
    if is_custom and not playlist_raw:
        playlist_raw = "Custom 1v1"

    map_name = BRAWLHALLA_MAPS.get(level_id) if level_id in BRAWLHALLA_MAPS else clean_map_name_from_filename(replay_path)

    matched_profile = None
    my_entity_id = None
    opponent_name = "Gegner"
    prof_map = {p.strip().lower(): p for p in known_profiles if p.strip()}
    known_set = set(known_profiles)
    id_map = {aid: pn for aid, pn in PROFILE_ID_MAP.items() if pn in known_set}

    # 1) Über die Brawlhalla-ID (eindeutig, unabhängig von Schreibweise/Namensänderung)
    if id_map:
        for eid in players.keys():
            try:
                aid = int((player_meta.get(eid) or {}).get("acc_id") or 0)
            except (TypeError, ValueError):
                aid = 0
            if aid and aid in id_map:
                matched_profile = id_map[aid]
                my_entity_id = eid
                break
    # 2) Über den Namen (Groß-/Kleinschreibung egal)
    if my_entity_id is None:
        for eid, pname in players.items():
            if pname.strip().lower() in prof_map:
                matched_profile = prof_map[pname.strip().lower()]
                my_entity_id = eid
                break

    other_entity_id = None
    if matched_profile and my_entity_id is not None:
        others = [eid for eid in players.keys() if eid != my_entity_id]
        other_entity_id = others[0] if others else (2 if my_entity_id == 1 else 1)
        opponent_name = players.get(other_entity_id, "Gegner")
    else:
        matched_profile = fallback_profile or (known_profiles[0] if known_profiles else None)
        if not matched_profile:
            return {"ignored": True, "reason": "Kein Profil angelegt"}, ""

    def _build_meta(eid):
        pm = player_meta.get(eid) if eid in player_meta else {}
        hid = pm.get("hero_id")
        cid = pm.get("costume_id")
        col_id = pm.get("color_id")
        st_id = pm.get("stance")
        col_name, col_hex = get_color_info(col_id)
        return {
            "acc_id": pm.get("acc_id"),
            "hero_id": hid,
            "legend": get_legend_name(hid),
            "costume_id": cid,
            "skin": get_skin_name(cid, hid),
            "stance_id": st_id,
            "stance": get_stance_name(hid, st_id),
            "color_id": col_id,
            "color": col_name,
            "color_hex": col_hex
        }

    my_meta = _build_meta(my_entity_id)
    opp_meta = _build_meta(other_entity_id)

    deaths, pkt5_ok = _decode_deaths_packet(plain, valid_eids=set(players.keys()) or {1, 2})
    is_win = None
    outcome = "OFFEN"
    early_exit = False
    stocks_me = None
    stocks_opp = None
    duration_sec = 0
    ko_events = []

    if pkt5_ok and my_entity_id is not None and other_entity_id is not None:
        other_id = other_entity_id
        my_deaths = sum(1 for eid, _ in deaths if eid == my_entity_id)
        opp_deaths = sum(1 for eid, _ in deaths if eid == other_id)
        stocks_me = max(0, starting_stocks - my_deaths)
        stocks_opp = max(0, starting_stocks - opp_deaths)
        if deaths:
            duration_sec = int(round(max(ts for _, ts in deaths) / 1000.0))
            for eid, ts in sorted(deaths, key=lambda x: x[1]):
                ko_events.append({
                    "time_sec": round(ts / 1000.0, 1),
                    "victim": "me" if eid == my_entity_id else "opp"
                })

        if my_deaths != opp_deaths:
            is_win = (my_deaths < opp_deaths)
            outcome = "WIN" if is_win else "LOSS"
            if max(my_deaths, opp_deaths) < starting_stocks:
                early_exit = True
        else:
            early_exit = True
    else:
        early_exit = True

    return {
        "ignored": False,
        "profile": matched_profile,
        "auto_matched": (my_entity_id is not None),
        "mode": mode_str,
        "outcome": outcome,
        "is_win": is_win,
        "early_exit": early_exit,
        "opponent": opponent_name,
        "playlist": playlist_raw or f"{mode_str} 1v1",
        "replay_elo": 0,
        "level_id": level_id,
        "map_name": map_name,
        "my_meta": my_meta,
        "opp_meta": opp_meta,
        "stocks_me": stocks_me,
        "stocks_opp": stocks_opp,
        "duration_sec": duration_sec,
        "ko_events": ko_events
    }, ""




def _extract_replay_players_light(replay_path):
    """Liest blitzschnell alle (name, acc_id)-Paare aus einer .replay-Datei (auch 2v2/FFA/Custom) für die lokale Spielersuche."""
    try:
        with open(replay_path, "rb") as f:
            raw = f.read()
        if len(raw) < 20:
            return []
        dec = zlib.decompress(raw)
        plain = _fast_xor_64(dec[:2048], BRAWLHALLA_XOR_KEY)
        hdr = _parse_patch11_header_exact(plain)
        out = []
        if hdr and isinstance(hdr.get("players"), dict):
            for pinfo in hdr["players"].values():
                nm = str(pinfo.get("name") or "").strip()
                aid = int(pinfo.get("acc_id") or 0)
                if nm and aid >= 1000:
                    out.append((nm, str(aid)))
        return out
    except Exception:
        return []


# Sprachdatei (DE/EN) für das OBS-Overlay
try:
    I18N_JS = _read_ui_asset("i18n.js")
except FileNotFoundError:
    I18N_JS = "window.I18N={tr:function(t){return t},setLang:function(){},getLang:function(){return 'de'}};"


# ================= OBS STREAM-OVERLAY (LOKALE BROWSERQUELLE) =================
OBS_OVERLAY_PRESETS = {
    "valhalla_blue": "Valhalla Blue (Brawlhalla-Look)",
    "cyber_neon": "Cyber Neon (Cyan & Violett)",
    "demonisle": "Demonisle Crimson (Rot & Glut)",
    "goldforged": "Goldforged Esports (Schwarz & Gold)",
    "clean_glass": "Clean Glass (Minimalistisch)"
}

OBS_OVERLAY_HTML = _read_ui_asset("obs_overlay.html")


def _is_local_port_open(port, host="127.0.0.1", timeout=0.25):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False


class OBSOverlayServer:
    """Dedicated, ultraleichter Localhost-HTTP-Server (127.0.0.1) für die OBS Browserquelle."""
    def __init__(self, app):
        self._app = app
        self._server = None
        self._thread = None
        self.running = False
        self.port = 5055
        self.preferred_port = 5055
        self.port_conflict = False
        self.port_conflict_msg = ""
        self.instance_id = f"{os.getpid()}_{time.time_ns()}"
        self._lock = threading.Lock()

    def _try_request_handoff(self, port):
        """Bittet eine ggf. noch laufende andere Tracker-Instanz auf demselben Port freundlich, Port 5055 freizugeben."""
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{int(port)}/api/obs/handoff?from={urllib.parse.quote(self.instance_id)}",
                headers={"Cache-Control": "no-store"}
            )
            with urllib.request.urlopen(req, timeout=0.6) as resp:
                if resp.status == 200:
                    for _ in range(12):
                        time.sleep(0.1)
                        if not _is_local_port_open(port, timeout=0.15):
                            return True
        except Exception:
            pass
        return False

    def start(self, preferred_port=5055):
        with self._lock:
            if self.running and self._server is not None:
                return True, self.port
            app_ref = self._app
            srv_ref = self
            chosen_port = int(preferred_port or 5055)
            self.preferred_port = chosen_port
            self.port_conflict = False
            self.port_conflict_msg = ""

            if _is_local_port_open(chosen_port):
                self._try_request_handoff(chosen_port)

            class _ObsHandler(BaseHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

                def _send_bytes(self, status, ctype, data_bytes, cache_hdr="no-store"):
                    try:
                        self.send_response(status)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(data_bytes)))
                        self.send_header("Cache-Control", cache_hdr)
                        if "no-store" in cache_hdr or "no-cache" in cache_hdr:
                            self.send_header("Pragma", "no-cache")
                            self.send_header("Expires", "0")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        self.wfile.write(data_bytes)
                    except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError):
                        pass

                def _send_json(self, obj, status=200):
                    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                    self._send_bytes(status, "application/json; charset=utf-8", raw, "no-store, no-cache, must-revalidate")

                def do_GET(self):
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    qs = urllib.parse.parse_qs(parsed.query)
                    try:
                        if path in ("/", "/obs", "/obs/"):
                            self._send_bytes(200, "text/html; charset=utf-8", OBS_OVERLAY_HTML.encode("utf-8"), "no-cache, no-store, must-revalidate")
                        elif path == "/i18n.js":
                            self._send_bytes(200, "application/javascript; charset=utf-8", I18N_JS.encode("utf-8"), "public, max-age=300")
                        elif path == "/api/obs/state":
                            app_ref._last_obs_poll_ts = time.monotonic()
                            raw_bytes = app_ref.build_obs_overlay_payload(
                                server_id=srv_ref.instance_id, as_json_bytes=True
                            )
                            self._send_bytes(
                                200, "application/json; charset=utf-8", raw_bytes,
                                "no-store, no-cache, must-revalidate"
                            )
                        elif path == "/api/obs/handoff":
                            caller = (qs.get("from", [""])[0] or "").strip()
                            if caller and caller != srv_ref.instance_id:
                                self._send_json({"ok": True, "releasing": srv_ref.port})
                                threading.Thread(target=srv_ref.stop, daemon=True).start()
                            else:
                                self._send_json({"ok": False})
                        elif path == "/api/obs/bg":
                            img_bytes, mime = app_ref.get_obs_bg_image_bytes()
                            if img_bytes:
                                self._send_bytes(200, mime, img_bytes, "public, max-age=60")
                            else:
                                self._send_bytes(404, "text/plain; charset=utf-8", b"No background image", "no-store")
                        else:
                            self._send_json({"error": "Not found"}, status=404)
                    except Exception as ex:
                        self._send_json({"error": str(ex)}, status=500)

            class _ExclusiveObsServer(ThreadingHTTPServer):
                allow_reuse_address = not sys.platform.startswith("win")
                daemon_threads = True

                def server_bind(self):
                    if sys.platform.startswith("win") and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                        try:
                            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                        except OSError:
                            pass
                    super().server_bind()

            last_err = None
            for p in range(chosen_port, chosen_port + 11):
                if _is_local_port_open(p, timeout=0.15):
                    continue
                try:
                    srv = _ExclusiveObsServer(("127.0.0.1", p), _ObsHandler)
                    self._server = srv
                    self.port = p
                    self.running = True
                    if p == chosen_port:
                        self.port_conflict = False
                        self.port_conflict_msg = ""
                    else:
                        self.port_conflict = True
                        self.port_conflict_msg = (
                            f"Port {chosen_port} wird noch von einer anderen/älteren Tracker-Instanz belegt! "
                            f"Deshalb läuft diese Vorschau vorübergehend auf Port {p}, während OBS unter Port {chosen_port} "
                            f"noch alte Werte sieht. Schließe bitte die alte Instanz (ggf. im Task-Manager unter 'Brawlhalla' / 'Python') "
                            f"und klicke dann auf '🔄 Port {chosen_port} übernehmen'."
                        )
                    self._thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
                    self._thread.start()
                    return True, p
                except OSError as oe:
                    last_err = oe
                    continue
            self.running = False
            return False, str(last_err or "Port belegt")

    def stop(self):
        with self._lock:
            self.running = False
            srv = self._server
            self._server = None
            if srv is not None:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass


HTML_APP_TEMPLATE = _load_main_html_template()


class TrackerBackendApi:
    def __init__(self, app):
        self._app = app

    def get_state(self):
        self._app.ui_ready = True
        self._app.start_watcher()
        return self._app.build_ui_state_payload(include_bg_image=True)

    def select_profile(self, name):
        return self._app.select_profile(name)

    def add_profile(self, name, brawlhalla_id=""):
        return self._app.add_profile(name, brawlhalla_id)

    def delete_profile(self, name):
        return self._app.delete_profile(name)

    def set_auto_switch(self, flag):
        return self._app.set_auto_switch(bool(flag))

    def switch_mode(self, mode_key):
        return self._app.switch_mode(mode_key)

    def switch_view(self, view_key):
        return self._app.switch_view(view_key)

    def set_manual_elo(self, raw_elo):
        return self._app.set_manual_elo(raw_elo)

    def dismiss_ranked_id_prompt(self):
        return self._app.dismiss_ranked_id_prompt()

    def open_corehalla_search(self, query=""):
        return self._app.open_corehalla_search(query)

    def launch_brawlhalla(self):
        return self._app.launch_brawlhalla()

    def test_latest_replay(self):
        return self._app.test_latest_replay()

    def choose_replay_dir(self):
        return self._app.choose_replay_dir()

    def set_theme(self, theme_key):
        return self._app.set_theme(theme_key)

    def set_custom_colors(self, bg_hex, fg_hex, acc_hex):
        return self._app.set_custom_colors(bg_hex, fg_hex, acc_hex)

    def save_theme_preset(self, name, bg_hex, fg_hex, acc_hex):
        return self._app.save_theme_preset(name, bg_hex, fg_hex, acc_hex)

    def apply_theme_preset(self, preset_id):
        return self._app.apply_theme_preset(preset_id)

    def delete_theme_preset(self, preset_id):
        return self._app.delete_theme_preset(preset_id)

    def get_theme_preset_thumbs(self):
        return self._app.get_theme_preset_thumbs()

    def resolve_pending(self, pid, decision):
        return self._app.resolve_pending(pid, decision)

    def export_data(self, fmt):
        return self._app.export_data(fmt)

    def import_json_dialog(self):
        return self._app.import_json_dialog()

    def import_txt_dialog(self):
        return self._app.import_txt_dialog()

    def save_and_sync_api(self, bid, akey=""):
        return self._app.save_and_sync_api(bid, akey)

    def sync_elo_now(self):
        return self._app.sync_profile_elo_v1()

    def get_match_detail(self, match_id):
        return self._app.get_match_detail_payload(match_id)

    def refresh_opponent_elo(self, match_id):
        return self._app.refresh_opponent_elo(match_id)

    def get_recent_opponents(self):
        return self._app.get_recent_opponents_payload()

    def search_player_stats(self, query, region="EU", force_refresh=False):
        return self._app.search_player_stats(query, region, force_refresh=bool(force_refresh))

    def load_player_profile_by_id(self, brawlhalla_id, force_refresh=False):
        return self._app.load_player_profile_by_id(brawlhalla_id, force_refresh=bool(force_refresh))

    def save_skin_name_api(self, costume_id, skin_name):
        save_skin_mapping(costume_id, skin_name)
        return {"ok": True}

    def save_stance_name_api(self, hero_id, stance_id, stance_label):
        save_stance_mapping(hero_id, stance_id, stance_label)
        return {"ok": True}

    def add_manual_match(self, outcome, opponent, reason):
        return self._app.add_manual_match(outcome, opponent, reason)

    def correct_match(self, match_id, new_outcome, new_reason):
        return self._app.correct_match(match_id, new_outcome, new_reason)

    def delete_match(self, match_id):
        return self._app.delete_match(match_id)

    def choose_bg_image(self):
        return self._app.choose_bg_image()

    def clear_bg_image(self):
        return self._app.clear_bg_image()

    def set_bg_image_dim(self, dim_pct):
        return self._app.set_bg_image_dim(dim_pct)

    def set_chart_blur(self, blur_px):
        return self._app.set_chart_blur(blur_px)

    def set_chart_opacity(self, opacity_pct):
        return self._app.set_chart_opacity(opacity_pct)

    def set_modal_opacity(self, opacity_pct):
        return self._app.set_modal_opacity(opacity_pct)

    def set_modal_blur(self, blur_px):
        return self._app.set_modal_blur(blur_px)

    def sync_modal_from_dashboard(self):
        return self._app.sync_modal_from_dashboard()

    def set_bg_acc_open(self, open_ids):
        return self._app.set_bg_acc_open(open_ids)

    def set_contour_level(self, level):
        return self._app.set_contour_level(level)

    def set_contour_opacity(self, opacity_pct):
        return self._app.set_contour_opacity(opacity_pct)

    def set_contour_speed(self, speed_pct):
        return self._app.set_contour_speed(speed_pct)

    def set_contour_blur(self, blur_px):
        return self._app.set_contour_blur(blur_px)

    def set_contour_thickness(self, thickness_px):
        return self._app.set_contour_thickness(thickness_px)

    def get_bg_image(self):
        return {"data_uri": self._app._get_bg_image_data_uri()}

    def save_color_name_api(self, color_id, color_name, color_hex):
        save_color_mapping(color_id, color_name, color_hex)
        return {"ok": True}

    def export_mappings_json(self):
        return self._app.export_mappings_json()

    def import_mappings_dialog(self):
        return self._app.import_mappings_dialog()

    def get_account_stats(self, mode_filter="All"):
        return self._app.get_account_stats_payload(mode_filter)

    def get_changelog(self):
        return {"version": APP_VERSION, "entries": CHANGELOG_ENTRIES}

    def copy_to_clipboard(self, text):
        return {"ok": copy_text_to_clipboard(text)}

    def list_replay_folder(self, run_sort=False):
        return self._app.list_replay_folder_payload(run_sort=bool(run_sort))

    def set_replay_dir_path(self, path_str):
        return self._app.set_replay_dir_path(path_str)

    def open_replay_in_explorer(self, filename=""):
        return self._app.open_replay_in_explorer(filename)

    def get_replay_file_detail(self, filename):
        return self._app.get_replay_file_detail_payload(filename)

    def import_single_replay(self, filename):
        return self._app.import_single_replay(filename)

    def get_history_import_info(self):
        return self._app.get_history_import_info()

    def start_history_import(self, key):
        return self._app.start_history_import(key)

    def get_history_import_progress(self):
        return self._app.get_history_import_progress()

    def dismiss_history_import(self):
        return self._app.dismiss_history_import()
    def get_obs_info(self):
        return self._app.get_obs_info()

    def set_obs_enabled(self, enabled):
        return self._app.set_obs_enabled(bool(enabled))

    def obs_reset_session(self):
        return self._app.obs_reset_session()

    def obs_adjust_manual(self, field, delta):
        return self._app.obs_adjust_manual(field, delta)

    def obs_update_setting(self, key, value):
        return self._app.obs_update_setting(key, value)

    def obs_choose_bg_image(self):
        return self._app.obs_choose_bg_image()

    def obs_clear_bg_image(self):
        return self._app.obs_clear_bg_image()

    def obs_reclaim_port(self):
        return self._app.obs_reclaim_port()

    def set_ui_layout(self, layout_mode):
        return self._app.set_ui_layout(layout_mode)

    def set_ui_language(self, lang):
        return self._app.set_ui_language(lang)

    def check_for_update(self, force=False):
        return self._app.check_for_update(bool(force))

    def set_update_check_enabled(self, enabled):
        return self._app.set_update_check_enabled(bool(enabled))

    def skip_update_version(self, version):
        return self._app.skip_update_version(version)

    def open_update_page(self, url=""):
        return self._app.open_update_page(url)



class BrawlhallaWebviewApp:
    def __init__(self):
        self.state_lock = threading.RLock()
        self.config = self.load_config()
        self.state = self.load_state()
        self.migrate_to_multi_profile()
        set_profile_id_map(self.state.get("profiles"))
        self.migrate_custom_matches_from_replays()
        self._detect_first_run_history()

        self.active_profile = self.config.get("active_profile", "")
        if not self.active_profile and self.state.get("profiles"):
            self.active_profile = sorted(self.state["profiles"].keys(), key=lambda s: s.lower())[0]
            self.config["active_profile"] = self.active_profile
            self.save_config()

        self.active_mode = "Unranked"
        self.current_view = "Tag"
        self.active_ui_layout = "new"
        self.entries = []
        self.agg_data = []
        self.pending_checks = []
        self.status_text = "Live-Überwachung aktiv"
        self.status_color = "#22c55e"
        self.watcher_running = True
        self.window = None
        self.ui_ready = False
        self.is_closing = False
        self.ui_js_lock = threading.Lock()
        self.watcher_thread = None
        self._bg_img_cache = {}  # Bounded LRU-Cache: (path, mtime) -> full data_uri (max 6)
        self._bg_thumb_cache = {}  # Bounded LRU-Cache: (path, mtime) -> 240x110 thumb data_uri (max 24)
        self._obs_bg_cache = (None, None, b'', 'image/jpeg')
        self.obs_server = OBSOverlayServer(self)
        self._replay_explorer_cache = {}
        self._last_obs_poll_ts = 0.0
        self._elo_sync_seq = {}
        self._elo_sync_active = set()
        self._elo_sync_lock = threading.Lock()
        self._bg_watchdog_inflight = False
        self._last_bg_elo_watchdog_ts = 0.0
        self._state_rev = 0
        self._obs_payload_cache = None
        self._ensure_obs_session_initialized()

        self.reload_from_disk()

    def start_watcher(self):
        """Startet die Replay-Überwachung erst, nachdem WebView2 vollständig geladen ist."""
        with self.state_lock:
            if self.is_closing or (self.watcher_thread and self.watcher_thread.is_alive()):
                return
            self.watcher_running = True
            self.watcher_thread = threading.Thread(target=self.watch_replays_loop, daemon=True)
            self.watcher_thread.start()
            threading.Thread(target=ensure_legends_synced_v1, daemon=True).start()
            if self.config.get("obs_enabled", True):
                self.obs_server.start(int(self.config.get("obs_port", 5055) or 5055))

    def on_window_loaded(self):
        self.ui_ready = True
        self.start_watcher()

    def on_window_closing(self):
        self.is_closing = True
        self.ui_ready = False
        self.watcher_running = False
        try:
            if hasattr(self, "obs_server") and self.obs_server:
                self.obs_server.stop()
        except Exception:
            pass
        try:
            _BH_API_CLIENT.close_all()
        except Exception:
            pass

    def load_config(self):
        default_cfg = {
            "active_profile": "",
            "auto_launch": False,
            "auto_switch_profile": True,
            "auto_popup_unclear": True,
            "bg_theme": "custom",
            "custom_bg": "#000000",
            "custom_fg": "#291500",
            "custom_accent": "#dd8508",
            "bg_image_path": "preset://campfire_winter.jpg",
            "bg_image_dim": 50,
            "chart_blur": 6,
            "chart_opacity": 47,
            "modal_opacity": 10,
            "modal_blur": 20,
            "contour_level": 0,
            "contour_opacity": 45,
            "contour_speed": 100,
            "contour_blur": 4,
            "contour_thickness": 2.0,
            "saved_theme_presets": [],
            "active_theme_preset": "builtin_campfire_winter",
            "bg_acc_open": list(BG_ACC_DEFAULT_OPEN),
            "obs_enabled": True,
            "obs_port": 5055,
            "obs_mode_filter": "ranked_unranked",
            "obs_preset": "valhalla_blue",
            "obs_bg_path": "",
            "obs_bg_dim": 44,
            "obs_bg_blur": 2,
            "obs_card_opacity": 96,
            "obs_glow_strength": 70,
            "obs_show_elo": True,
            "obs_animate": True,
            "replay_dir": REPLAY_DIR
        }
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    default_cfg.update(data)
            except Exception:
                pass
        default_cfg.pop("ui_layout", None)
        default_cfg.pop("ask_layout_on_start", None)
        if not isinstance(default_cfg.get("saved_theme_presets"), list):
            default_cfg["saved_theme_presets"] = []
        raw_acc = default_cfg.get("bg_acc_open")
        if isinstance(raw_acc, list):
            valid_set = set(BG_ACC_VALID_IDS)
            default_cfg["bg_acc_open"] = [x for x in BG_ACC_VALID_IDS if x in raw_acc and x in valid_set]
        else:
            default_cfg["bg_acc_open"] = list(BG_ACC_DEFAULT_OPEN)
        raw_bg = str(default_cfg.get("bg_image_path") or "").strip()
        if raw_bg and not raw_bg.startswith(PRESET_URI_PREFIX) and not os.path.isfile(raw_bg):
            healed_ref = _match_bundled_preset_ref_from_filename(raw_bg)
            if not healed_ref:
                act_pid = str(default_cfg.get("active_theme_preset") or "").strip()
                if act_pid in _BUILTIN_PRESET_BY_ID:
                    healed_ref = _BUILTIN_PRESET_BY_ID[act_pid]["bg_image_path"]
                elif act_pid:
                    for item in default_cfg.get("saved_theme_presets", []):
                        if isinstance(item, dict) and str(item.get("id") or "").strip() == act_pid:
                            bp_by_name = _BUILTIN_PRESET_BY_NAME.get(str(item.get("name") or "").strip().lower())
                            if bp_by_name:
                                healed_ref = bp_by_name["bg_image_path"]
                            break
            if healed_ref and _resolve_bg_image_path(healed_ref):
                default_cfg["bg_image_path"] = healed_ref
        cur_rd = str(default_cfg.get("replay_dir") or "").strip()
        if (not cur_rd or not os.path.isdir(cur_rd)) and os.path.isdir(USER_DEFAULT_REPLAY_DIR):
            default_cfg["replay_dir"] = USER_DEFAULT_REPLAY_DIR
        return default_cfg

    def _bump_state_rev(self):
        with self.state_lock:
            self._state_rev = getattr(self, "_state_rev", 0) + 1
            self._obs_payload_cache = None

    def save_config(self):
        with self.state_lock:
            _atomic_write_json(CONFIG_FILE, self.config)
            self._state_rev = getattr(self, "_state_rev", 0) + 1
            self._obs_payload_cache = None

    def load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {"processed": [], "profiles": {}}

    def migrate_to_multi_profile(self):
        with self.state_lock:
            self.state.setdefault("processed", [])
            self.state.setdefault("profiles", {})
            old_name = self.config.get("player_name", "").strip()
            if not self.state["profiles"] and old_name:
                pdata = default_profile_data()
                pdata["daily_unranked"] = self.state.pop("daily_unranked", self.state.pop("daily", {}))
                pdata["daily_ranked"] = self.state.pop("daily_ranked", {})
                pdata["matches"] = self.state.pop("matches", [])
                pdata["elo_history"] = self.state.pop("elo_history", [])
                pdata["current_elo"] = self.state.pop("current_elo", 0)
                pdata["peak_elo"] = self.state.pop("peak_elo", 0)
                pdata["brawlhalla_id"] = self.config.get("brawlhalla_id", "")
                pdata["api_key"] = self.config.get("api_key", "")
                self.state["profiles"][old_name] = pdata
                self.config["active_profile"] = old_name
                self.save_config()
                self.save_state()

    def _candidate_replay_dirs(self):
        dirs = []
        for d in (self.config.get("replay_dir", ""), USER_DEFAULT_REPLAY_DIR, REPLAY_DIR):
            d_clean = str(d or "").strip()
            if d_clean and os.path.isdir(d_clean) and d_clean not in dirs:
                dirs.append(d_clean)
        return dirs

    def _find_replay_file(self, replay_ref):
        rfn = str(replay_ref or "").strip()
        if not rfn:
            return ""
        if os.path.isabs(rfn) and os.path.exists(rfn):
            return rfn
        base = os.path.basename(rfn)
        for d in self._candidate_replay_dirs():
            fp = os.path.join(d, base)
            if os.path.exists(fp):
                return fp
        return ""

    def _reconcile_daily_counters(self, pdata):
        """Stellt sicher, dass daily_custom mit den gespeicherten Custom-Matches übereinstimmt."""
        for dkey in ("daily_unranked", "daily_ranked", "daily_custom"):
            pdata.setdefault(dkey, {})
        custom_by_day = defaultdict(lambda: {"wins": 0, "losses": 0})
        for m in pdata.get("matches", []):
            if not isinstance(m, dict) or m.get("mode") != "Custom":
                continue
            d_str = m.get("date", "")
            if not d_str:
                continue
            if m.get("outcome") == "WIN" or m.get("is_win") is True:
                custom_by_day[d_str]["wins"] += 1
            elif m.get("outcome") == "LOSS" or m.get("is_win") is False:
                custom_by_day[d_str]["losses"] += 1
        pdata["daily_custom"] = {d: dict(v) for d, v in custom_by_day.items()}

    def migrate_custom_matches_from_replays(self):
        r"""
        Prüft gespeicherte Matches beim Start (und auf Wunsch im Replay-Ordner):
        - Sucht die .replay-Datei im konfigurierten Ordner sowie im Standard-Replay-Ordner des Benutzers.
        - Erkennt Custom-Matches (playlist_id == 0) zuverlässig über die .replay-Datei ODER über die
          eindeutige alte Custom-Signatur (falls Brawlhalla das Replay bereits überschrieben hat).
        - Verschiebt Custom-Matches sofort nach 'Custom', bucht daily_unranked -> daily_custom um
          und füllt fehlende Metadaten (Legende, Skin, Stance, Farbe, Gegner-ID) nach.
        """
        moved_count = 0
        changed = False
        with self.state_lock:
            known = list(self.state.get("profiles", {}).keys())
            for pname, pdata in self.state.get("profiles", {}).items():
                if not isinstance(pdata, dict):
                    continue
                pdata.setdefault("daily_custom", {})
                pdata.setdefault("daily_unranked", {})
                pdata.setdefault("daily_ranked", {})
                for m in pdata.get("matches", []):
                    if not isinstance(m, dict):
                        continue
                    rfn = str(m.get("replay") or "").strip()
                    cur_mode = m.get("mode", "Unranked")
                    if cur_mode not in ("Unranked", "Custom"):
                        continue

                    pl_str = str(m.get("playlist") or "").strip()
                    pl_low = pl_str.lower()
                    has_my_hero = bool((m.get("my_meta") or {}).get("hero_id"))
                    has_opp_hero = bool((m.get("opp_meta") or {}).get("hero_id"))
                    has_opp_acc = bool((m.get("opp_meta") or {}).get("acc_id"))

                    if cur_mode == "Unranked" and pl_str.startswith("PlaylistType_1v1Unranked") and has_my_hero and has_opp_acc:
                        continue
                    if cur_mode == "Custom" and has_my_hero and has_opp_acc:
                        continue

                    fp = self._find_replay_file(rfn) if rfn else ""
                    detected_mode = None
                    info = None

                    if fp:
                        try:
                            info, err = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=pname)
                        except Exception:
                            info, err = None, "parse error"
                        if not err and info and not info.get("ignored"):
                            detected_mode = info.get("mode", "Unranked")
                    else:
                        is_old_custom_sig = (
                            cur_mode == "Unranked"
                            and bool(rfn)
                            and (not pl_str or "custom" in pl_low)
                            and not has_my_hero
                            and not has_opp_hero
                            and (m.get("stocks_me") is not None or bool(m.get("ko_events")))
                        )
                        if is_old_custom_sig:
                            detected_mode = "Custom"

                    if detected_mode == "Custom":
                        if cur_mode != "Custom":
                            d_str = m.get("date", "")
                            is_w = (m.get("outcome") == "WIN" or m.get("is_win") is True)
                            is_l = (m.get("outcome") == "LOSS" or m.get("is_win") is False)
                            if d_str and (is_w or is_l):
                                old_dk = mode_to_daily_key(cur_mode)
                                old_map = pdata.setdefault(old_dk, {}).get(d_str)
                                if isinstance(old_map, dict):
                                    if is_w and old_map.get("wins", 0) > 0:
                                        old_map["wins"] -= 1
                                    elif is_l and old_map.get("losses", 0) > 0:
                                        old_map["losses"] -= 1
                                    if old_map.get("wins", 0) <= 0 and old_map.get("losses", 0) <= 0:
                                        pdata[old_dk].pop(d_str, None)
                                new_map = pdata.setdefault("daily_custom", {}).setdefault(d_str, {"wins": 0, "losses": 0})
                                if is_w:
                                    new_map["wins"] += 1
                                else:
                                    new_map["losses"] += 1
                            m["mode"] = "Custom"
                            m["playlist"] = "Custom 1v1"
                            moved_count += 1
                            changed = True
                        if info:
                            if not has_my_hero or not has_opp_acc:
                                m["my_meta"] = info.get("my_meta", m.get("my_meta", {}))
                                m["opp_meta"] = info.get("opp_meta", m.get("opp_meta", {}))
                                changed = True
                            if info.get("map_name"):
                                m["map_name"] = info["map_name"]
                            if info.get("level_id") is not None:
                                m["level_id"] = info["level_id"]
                            if m.get("stocks_me") is None and info.get("stocks_me") is not None:
                                m["stocks_me"] = info.get("stocks_me")
                                m["stocks_opp"] = info.get("stocks_opp")
                    elif info and detected_mode == "Unranked" and cur_mode == "Unranked":
                        if not pl_str and info.get("playlist"):
                            m["playlist"] = info["playlist"]
                            changed = True
                        if (not has_my_hero or not has_opp_acc) and info.get("my_meta"):
                            m["my_meta"] = info.get("my_meta", m.get("my_meta", {}))
                            m["opp_meta"] = info.get("opp_meta", m.get("opp_meta", {}))
                            changed = True

                self._reconcile_daily_counters(pdata)
            if changed:
                self.save_state()
        return moved_count

    def get_profile_data(self, profile_name):
        with self.state_lock:
            profiles = self.state.setdefault("profiles", {})
            if profile_name not in profiles:
                profiles[profile_name] = default_profile_data()
            else:
                p = profiles[profile_name]
                for k, v in default_profile_data().items():
                    if k not in p:
                        p[k] = v
            return profiles[profile_name]

    def save_state(self):
        with self.state_lock:
            set_profile_id_map(self.state.get("profiles"))
            _atomic_write_json(STATE_FILE, self.state)
            self._state_rev = getattr(self, "_state_rev", 0) + 1
            self._obs_payload_cache = None

    def set_status(self, text, color="#22c55e"):
        self.status_text = text
        self.status_color = color
        self.push_state_to_ui()

    def push_state_to_ui(self):
        if not self.ui_ready or self.is_closing or not self.window or not HAS_WEBVIEW:
            return
        if not self.ui_js_lock.acquire(blocking=False):
            return
        try:
            payload = json.dumps(self.build_ui_state_payload(), ensure_ascii=False)
            payload = payload.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            self.window.evaluate_js(f"if (typeof renderState === 'function') renderState({payload});")
        except Exception:
            pass
        finally:
            self.ui_js_lock.release()

    def reload_from_disk(self):
        if not self.active_profile:
            self.entries = []
            self.agg_data = []
            self._bump_state_rev()
            return
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile)
            daily_key = mode_to_daily_key(self.active_mode)
            daily = dict(pdata.get(daily_key, {}))

        parsed = []
        for date_str, vals in sorted(daily.items()):
            try:
                dt = datetime.strptime(date_str, "%Y-%m-%d")
                parsed.append((dt, date_str, int(vals.get("wins", 0)), int(vals.get("losses", 0))))
            except ValueError:
                continue
        self.entries = parsed
        self.agg_data = self.get_aggregated_data()
        self._bump_state_rev()

    def get_aggregated_data(self):
        groups = defaultdict(lambda: {"wins": 0, "losses": 0, "sort_key": None})
        for dt, _, w, l in self.entries:
            if self.current_view == "Tag":
                key = dt.strftime("%d.%m.%Y")
                sort_key = dt.strftime("%Y-%m-%d")
            elif self.current_view == "Woche":
                iso_y, iso_w, _ = dt.isocalendar()
                key = f"KW {iso_w:02d} ({iso_y})"
                sort_key = f"{iso_y}-W{iso_w:02d}"
            else:
                key = dt.strftime("%m/%Y")
                sort_key = dt.strftime("%Y-%m")

            groups[key]["wins"] += w
            groups[key]["losses"] += l
            groups[key]["sort_key"] = sort_key

        sorted_items = sorted(groups.items(), key=lambda x: x[1]["sort_key"])
        result = []
        cum_w, cum_l = 0, 0
        for label, vals in sorted_items:
            w, l = vals["wins"], vals["losses"]
            m = w + l
            wr = (w / m * 100) if m > 0 else 0.0
            net = w - l
            cum_w += w
            cum_l += l
            result.append({
                "label": label,
                "sort_key": vals["sort_key"],
                "matches": m,
                "wins": w,
                "losses": l,
                "winrate": wr,
                "netto": net,
                "cum_wins": cum_w,
                "cum_losses": cum_l
            })
        return result

    def build_ui_state_payload(self, include_bg_image=False):
        with self.state_lock:
            profiles = sorted(self.state.get("profiles", {}).keys(), key=lambda s: s.lower())
            pdata = dict(self.get_profile_data(self.active_profile)) if self.active_profile else default_profile_data()

        matches_mode = [dict(m) for m in pdata.get("matches", []) if m.get("mode", "Unranked") == self.active_mode]
        grouped_matches = defaultdict(list)
        for m in matches_mode:
            try:
                mdt = datetime.strptime(m.get("date", ""), "%Y-%m-%d")
            except ValueError:
                continue
            if self.current_view == "Tag":
                gkey = mdt.strftime("%Y-%m-%d")
            elif self.current_view == "Woche":
                iy, iw, _ = mdt.isocalendar()
                gkey = f"{iy}-W{iw:02d}"
            else:
                gkey = mdt.strftime("%Y-%m")
            grouped_matches[gkey].append(m)

        agg_rows = []
        for d in self.agg_data:
            row = dict(d)
            row["matches_list"] = [
                {
                    "id": m.get("id", ""),
                    "time": m.get("time", ""),
                    "opponent": m.get("opponent", "Gegner"),
                    "outcome": m.get("outcome", "OFFEN"),
                    "stocks_me": m.get("stocks_me"),
                    "stocks_opp": m.get("stocks_opp"),
                    "map_name": m.get("map_name", "")
                }
                for m in reversed(grouped_matches.get(d.get("sort_key"), []))
            ]
            agg_rows.append(row)

        total_w = sum(d["wins"] for d in self.agg_data)
        total_l = sum(d["losses"] for d in self.agg_data)
        total_m = total_w + total_l
        total_wr = (total_w / total_m * 100) if total_m > 0 else 0.0
        total_net = total_w - total_l
        ns = "+" if total_net > 0 else ""

        cur_elo = int(pdata.get("current_elo", 0) or 0)
        peak_elo = int(pdata.get("peak_elo", 0) or cur_elo)
        raw_tier = str(pdata.get("rank_tier") or "").strip()
        _, _, norm_tier = _parse_rank_tier_parts(raw_tier, cur_elo)
        rank_tier = norm_tier if (cur_elo > 0 and norm_tier != "Unranked") else raw_tier
        rank_badge_uri = ""
        if cur_elo > 0 and rank_tier and rank_tier != "Unranked":
            rank_badge_uri, _ = get_rank_badge_info(rank_tier, cur_elo)
        if self.active_mode == "Ranked":
            extra_str = f"{cur_elo} ({rank_tier})" if cur_elo > 0 else "Noch keine Elo"
        else:
            own_q = sum(1 for m in matches_mode if m.get("reason") == "Eigener Quit")
            opp_q = sum(1 for m in matches_mode if m.get("reason") == "Gegner Quit")
            dcs = sum(1 for m in matches_mode if m.get("reason") == "Disconnect")
            extra_str = f"{own_q + opp_q} Q / {dcs} DC"

        series = [{"idx": 0, "val": 0, "is_win": None, "opponent": "", "date": "", "time": "", "outcome": "START"}]
        run_net = 0
        for idx_m, m in enumerate([x for x in matches_mode if x.get("is_win") is not None], start=1):
            w_flag = bool(m.get("is_win"))
            run_net += 1 if w_flag else -1
            series.append({
                "idx": idx_m,
                "val": run_net,
                "is_win": w_flag,
                "opponent": str(m.get("opponent") or "Gegner"),
                "date": str(m.get("date") or ""),
                "time": str(m.get("time") or "")[:5],
                "outcome": "WIN" if w_flag else "LOSS"
            })

        theme_key = self.config.get("bg_theme", "default")
        theme_obj = get_bg_theme(theme_key, self.config)

        return {
            "profiles": profiles,
            "active_profile": self.active_profile,
            "active_mode": self.active_mode,
            "current_view": self.current_view,
            "season": estimate_brawlhalla_season(),
            "current_elo": cur_elo,
            "peak_elo": peak_elo,
            "rank_tier": rank_tier,
            "rank_badge_uri": rank_badge_uri,
            "brawlhalla_id": pdata.get("brawlhalla_id", ""),
            "needs_ranked_id_prompt": bool(pdata.get("needs_ranked_id_prompt", False) and not (pdata.get("brawlhalla_id") or "").strip()),
            "api_key": pdata.get("api_key", ""),
            "auto_switch_profile": bool(self.config.get("auto_switch_profile", True)),
            "bg_theme": theme_key,
            "custom_bg": self.config.get("custom_bg", "#0b132b"),
            "custom_fg": self.config.get("custom_fg", "#1c2541"),
            "custom_accent": self.config.get("custom_accent", "#38bdf8"),
            "saved_theme_presets": self._build_saved_theme_presets_payload(),
            "active_theme_preset": str(self.config.get("active_theme_preset") or ""),
            "theme": theme_obj,
            "bg_image_token": self._get_bg_image_token(),
            "bg_image_data_uri": self._get_bg_image_data_uri() if include_bg_image else "",
            "bg_image_name": _bg_image_display_name(self._get_active_bg_ref()) or "Kein Bild gewählt",
            "bg_image_dim": int(self.config.get("bg_image_dim", 50)),
            "chart_blur": int(self.config.get("chart_blur", 6)),
            "chart_opacity": int(self.config.get("chart_opacity", 47)),
            "modal_opacity": max(0, min(100, int(self.config.get("modal_opacity", 10)))),
            "modal_blur": max(0, min(24, int(self.config.get("modal_blur", 20)))),
            "bg_acc_open": list(self.config.get("bg_acc_open", BG_ACC_DEFAULT_OPEN)),
            "contour_level": int(self.config.get("contour_level", 0)),
            "contour_opacity": int(self.config.get("contour_opacity", 45)),
            "contour_speed": int(self.config.get("contour_speed", 100)),
            "contour_blur": max(0, min(16, int(self.config.get("contour_blur", 4)))),
            "contour_thickness": max(1.0, min(5.0, float(self.config.get("contour_thickness", 2.0)))),
            "ui_layout": self.active_ui_layout,
            "ui_language": "de" if self.config.get("ui_language") == "de" else "en",
            "update_check_enabled": bool(self.config.get("update_check_enabled", True)),
            "obs_running": bool(self.obs_server and self.obs_server.running),
            "status_text": self.status_text,
            "status_color": self.status_color,
            "kpis": {
                "matches": total_m,
                "wins": total_w,
                "losses": total_l,
                "winrate_str": f"{total_wr:.1f} % ({ns}{total_net})",
                "extra_str": extra_str
            },
            "agg_rows": agg_rows,
            "recent_matches": [
                {
                    "id": m.get("id", ""),
                    "date": m.get("date", ""),
                    "time": m.get("time", ""),
                    "outcome": m.get("outcome", "OFFEN"),
                    "reason": m.get("reason", "Normal"),
                    "opponent": m.get("opponent", "Gegner"),
                    "stocks_me": m.get("stocks_me"),
                    "stocks_opp": m.get("stocks_opp"),
                    "map_name": m.get("map_name", "")
                }
                for m in matches_mode[-80:]
            ],
            "stock_series": series[-31:],
            "elo_series": self._build_elo_series(pdata),
            "pending_checks": list(self.pending_checks)
        }

    def select_profile(self, name):
        if name:
            self.active_profile = name
            self.config["active_profile"] = name
            self.save_config()
            self.reload_from_disk()
        return self.build_ui_state_payload()

    def add_profile(self, name, brawlhalla_id=""):
        clean = (name or "").strip()
        raw_bid = str(brawlhalla_id or "").strip()
        clean_bid = extract_brawlhalla_id_from_query(raw_bid) if raw_bid else ""
        if raw_bid and not clean_bid:
            clean_bid = re.sub(r"\D+", "", raw_bid)
        should_sync = False
        if clean:
            with self.state_lock:
                profs = self.state.setdefault("profiles", {})
                is_brand_new = clean not in profs
                pdata = self.get_profile_data(clean)
                if clean_bid:
                    pdata["brawlhalla_id"] = clean_bid
                    pdata["needs_ranked_id_prompt"] = False
                    should_sync = True
                elif is_brand_new and not (pdata.get("brawlhalla_id") or "").strip():
                    pdata["needs_ranked_id_prompt"] = True
                self.active_profile = clean
                self.config["active_profile"] = clean
                self.save_config()
                self.save_state()
            self.reload_from_disk()
            if should_sync and not self.is_closing:
                def _bg_initial_elo_sync(p_name=clean):
                    try:
                        res = self.sync_profile_elo_v1(profile_name=p_name, force_refresh=True, silent=False)
                        if res and res.get("ok"):
                            self.push_state_to_ui()
                    except Exception:
                        pass
                threading.Thread(target=_bg_initial_elo_sync, daemon=True).start()
        return self.build_ui_state_payload()

    def dismiss_ranked_id_prompt(self):
        if self.active_profile:
            with self.state_lock:
                p = self.get_profile_data(self.active_profile)
                p["needs_ranked_id_prompt"] = False
                self.save_state()
        return self.build_ui_state_payload()

    def delete_profile(self, name):
        with self.state_lock:
            profs = self.state.get("profiles", {})
            if name in profs:
                del profs[name]
                if self.active_profile == name:
                    remaining = sorted(profs.keys(), key=lambda s: s.lower())
                    self.active_profile = remaining[0] if remaining else ""
                    self.config["active_profile"] = self.active_profile
                self.save_config()
                self.save_state()
        self.reload_from_disk()
        return self.build_ui_state_payload()

    def set_auto_switch(self, flag):
        self.config["auto_switch_profile"] = bool(flag)
        self.save_config()
        return self.build_ui_state_payload()

    def switch_mode(self, mode_key):
        if mode_key in ("Unranked", "Ranked", "Custom"):
            self.active_mode = mode_key
            self.reload_from_disk()
        return self.build_ui_state_payload()

    def switch_view(self, view_key):
        if view_key in ("Tag", "Woche", "Monat"):
            self.current_view = view_key
            self.agg_data = self.get_aggregated_data()
            self._bump_state_rev()
        return self.build_ui_state_payload()

    def _build_elo_series(self, pdata):
        hist = list(pdata.get("elo_history") or [])
        pts = []
        for idx, entry in enumerate(hist[-30:], start=1):
            if isinstance(entry, dict) and int(entry.get("elo", 0) or 0) > 0:
                d_str = str(entry.get("date") or "").strip()
                t_str = str(entry.get("time") or "").strip()
                t_lbl = t_str[:5] or d_str[-5:] or f"#{idx}"
                pts.append({
                    "elo": int(entry["elo"]),
                    "label": t_lbl,
                    "date": d_str,
                    "time": t_str[:5],
                    "tier": str(entry.get("tier") or "").strip()
                })
        if not pts:
            ce = int(pdata.get("current_elo", 0) or 0)
            if ce > 0:
                pts.append({
                    "elo": ce,
                    "label": "Aktuell",
                    "date": "",
                    "time": "",
                    "tier": str(pdata.get("rank_tier") or "").strip()
                })
        return pts

    def _record_elo_point(self, pdata, elo_val, peak_val=None, tier_str="", source="manual"):
        val = int(elo_val or 0)
        if val <= 0:
            return
        pdata["current_elo"] = val
        pdata["peak_elo"] = max(int(pdata.get("peak_elo", 0) or 0), int(peak_val or val), val)
        pdata["rank_tier"] = tier_str or elo_to_detailed_rank_tier(val)
        hist = pdata.setdefault("elo_history", [])
        now_dt = datetime.now()
        if not hist or int(hist[-1].get("elo", 0) or 0) != val:
            hist.append({
                "date": now_dt.strftime("%Y-%m-%d"),
                "time": now_dt.strftime("%H:%M:%S"),
                "elo": val,
                "peak": pdata["peak_elo"],
                "tier": pdata["rank_tier"],
                "source": source
            })

    def set_manual_elo(self, raw_elo):
        try:
            val = int(str(raw_elo).strip())
            if val > 0 and self.active_profile:
                with self.state_lock:
                    p = self.get_profile_data(self.active_profile)
                    p["needs_ranked_id_prompt"] = False
                    self._record_elo_point(p, val, source="manual")
                    self.save_state()
        except Exception:
            pass
        return self.build_ui_state_payload()

    def _resolve_preset_bg_ref(self, item):
        """Liefert die gültige Bild-Referenz eines Presets (mit Fallback auf app/presets/ bei altem lokalem Pfad)."""
        raw = str(item.get("bg_image_path") or "").strip()
        if raw and _resolve_bg_image_path(raw):
            if not raw.startswith(PRESET_URI_PREFIX) and not os.path.isfile(raw):
                healed = _match_bundled_preset_ref_from_filename(raw)
                if healed:
                    return healed
            return raw
        pname = str(item.get("name") or "").strip().lower()
        bp = _BUILTIN_PRESET_BY_NAME.get(pname)
        if bp and _resolve_bg_image_path(bp["bg_image_path"]):
            return bp["bg_image_path"]
        return raw

    def _get_active_bg_ref(self):
        """Löst das aktuell aktive Hintergrundbild inkl. Fallback über Dateiname & aktives Preset auf."""
        raw = str(self.config.get("bg_image_path") or "").strip()
        if raw:
            if _resolve_bg_image_path(raw):
                if not raw.startswith(PRESET_URI_PREFIX) and not os.path.isfile(raw):
                    healed = _match_bundled_preset_ref_from_filename(raw)
                    if healed:
                        return healed
                return raw
        act_pid = str(self.config.get("active_theme_preset") or "").strip()
        if act_pid:
            for item in self._get_effective_theme_presets():
                if isinstance(item, dict) and str(item.get("id") or "").strip() == act_pid:
                    ref = self._resolve_preset_bg_ref(item)
                    if ref and _resolve_bg_image_path(ref):
                        return ref
                    break
        return raw

    def _get_effective_theme_presets(self):
        """
        Kombiniert die vorinstallierten Designs mit benutzerdefinierten Presets –
        ohne unnötige Duplikate oder Kopien in tracker_config.json zu speichern.
        """
        hidden_raw = self.config.get("hidden_builtin_presets")
        hidden_ids = {str(x).strip() for x in hidden_raw if str(x).strip()} if isinstance(hidden_raw, list) else set()
        user_list = self.config.get("saved_theme_presets")
        user_presets = [p for p in user_list if isinstance(p, dict)] if isinstance(user_list, list) else []
        user_names = {str(p.get("name") or "").strip().lower() for p in user_presets if str(p.get("name") or "").strip()}
        combined = []
        for bp in BUILTIN_THEME_PRESETS:
            if bp["id"] in hidden_ids or bp["name"].lower() in user_names:
                continue
            combined.append(bp)
        combined.extend(user_presets)
        return combined

    def _make_path_token(self, img_path):
        raw = str(img_path or "").strip()
        p = _resolve_bg_image_path(raw)
        if not p:
            return ""
        try:
            key_label = raw if raw.startswith(PRESET_URI_PREFIX) else p
            return f"{key_label}|{int(os.path.getmtime(p))}"
        except OSError:
            return ""

    def _get_bg_thumb_data_uri(self, img_path):
        """Erzeugt eine winzige ~3-KB-Vorschau (240x110 JPEG) mit begrenztem RAM-LRU-Cache (max 24)."""
        p = _resolve_bg_image_path(img_path)
        if not p:
            return ""
        try:
            mt = int(os.path.getmtime(p))
            ckey = (p, mt)
            cached = self._bg_thumb_cache.get(ckey)
            if cached is not None:
                self._bg_thumb_cache[ckey] = self._bg_thumb_cache.pop(ckey)
                return cached
            raw_bytes = None
            mime = "image/jpeg"
            if HAS_PIL:
                try:
                    import io
                    with Image.open(p) as im:
                        im = im.convert("RGB")
                        tw, th = 240, 110
                        iw, ih = im.size
                        if iw > 0 and ih > 0:
                            target_ratio = tw / float(th)
                            src_ratio = iw / float(ih)
                            if src_ratio > target_ratio:
                                new_w = max(1, int(ih * target_ratio))
                                left = (iw - new_w) // 2
                                im = im.crop((left, 0, left + new_w, ih))
                            else:
                                new_h = max(1, int(iw / target_ratio))
                                top = (ih - new_h) // 2
                                im = im.crop((0, top, iw, top + new_h))
                            im = im.resize((tw, th), Image.LANCZOS)
                        buf = io.BytesIO()
                        im.save(buf, format="JPEG", quality=68, optimize=True)
                        raw_bytes = buf.getvalue()
                except Exception:
                    raw_bytes = None
            if raw_bytes is None:
                if os.path.getsize(p) <= 250 * 1024:
                    ext = os.path.splitext(p)[1].lower()
                    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
                    with open(p, "rb") as f:
                        raw_bytes = f.read()
                else:
                    raw_bytes = b""
            uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}" if raw_bytes else ""
            self._bg_thumb_cache[ckey] = uri
            while len(self._bg_thumb_cache) > 24:
                self._bg_thumb_cache.pop(next(iter(self._bg_thumb_cache)))
            return uri
        except Exception:
            return ""

    def get_theme_preset_thumbs(self):
        """Liefert Mini-Vorschaubilder on-demand fuer alle aktiven Designs (0 Overhead im normalen Betrieb)."""
        thumbs = {}
        for item in self._get_effective_theme_presets():
            img_ref = self._resolve_preset_bg_ref(item)
            tok = self._make_path_token(img_ref)
            if tok and tok not in thumbs:
                thumbs[tok] = self._get_bg_thumb_data_uri(img_ref)
        return {"thumbs": thumbs}

    def _build_saved_theme_presets_payload(self):
        out = []
        for item in self._get_effective_theme_presets():
            pid = str(item.get("id") or "").strip()
            pname = str(item.get("name") or "").strip()
            if not pid or not pname:
                continue
            img_ref = self._resolve_preset_bg_ref(item)
            img_tok = self._make_path_token(img_ref)
            out.append({
                "id": pid,
                "name": pname,
                "custom_bg": str(item.get("custom_bg") or "#0b132b"),
                "custom_fg": str(item.get("custom_fg") or "#1c2541"),
                "custom_accent": str(item.get("custom_accent") or "#38bdf8"),
                "has_bg_image": bool(img_tok),
                "bg_image_token": img_tok,
                "bg_image_name": _bg_image_display_name(img_ref),
                "bg_image_dim": int(item.get("bg_image_dim", 50)),
                "chart_blur": int(item.get("chart_blur", 6)),
                "chart_opacity": int(item.get("chart_opacity", 47))
            })
        return out

    def set_theme(self, theme_key):
        if theme_key in BACKGROUND_THEMES:
            self.config["bg_theme"] = theme_key
            self.config["active_theme_preset"] = ""
            self.save_config()
        return self.build_ui_state_payload()

    def set_custom_colors(self, bg_hex, fg_hex, acc_hex):
        if _is_valid_hex(bg_hex):
            self.config["custom_bg"] = bg_hex.strip()
        if _is_valid_hex(fg_hex):
            self.config["custom_fg"] = fg_hex.strip()
        if _is_valid_hex(acc_hex):
            self.config["custom_accent"] = acc_hex.strip()
        self.config["bg_theme"] = "custom"
        self.config["active_theme_preset"] = ""
        self.save_config()
        return self.build_ui_state_payload()

    def save_theme_preset(self, name, bg_hex="", fg_hex="", acc_hex=""):
        clean_name = re.sub(r"\s+", " ", str(name or "").strip())[:36]
        if not clean_name:
            return {"ok": False, "message": "Bitte einen Namen eingeben."}
        bg_val = bg_hex.strip() if _is_valid_hex(bg_hex) else str(self.config.get("custom_bg") or "#0b132b")
        fg_val = fg_hex.strip() if _is_valid_hex(fg_hex) else str(self.config.get("custom_fg") or "#1c2541")
        acc_val = acc_hex.strip() if _is_valid_hex(acc_hex) else str(self.config.get("custom_accent") or "#38bdf8")
        img_path = self._get_active_bg_ref()
        dim_val = max(0, min(95, int(self.config.get("bg_image_dim", 50))))
        blur_val = max(0, min(24, int(self.config.get("chart_blur", 6))))
        op_val = max(0, min(100, int(self.config.get("chart_opacity", 47))))
        m_op_val = max(0, min(100, int(self.config.get("modal_opacity", 10))))
        m_blur_val = max(0, min(24, int(self.config.get("modal_blur", 20))))

        presets = self.config.get("saved_theme_presets")
        if not isinstance(presets, list):
            presets = []
            self.config["saved_theme_presets"] = presets

        bp_match = _BUILTIN_PRESET_BY_NAME.get(clean_name.lower())
        updated = False
        target_id = ""
        for p in presets:
            if isinstance(p, dict) and str(p.get("name") or "").strip().lower() == clean_name.lower():
                target_id = str(p.get("id") or f"p_{int(time.time() * 1000)}")
                p.update({
                    "id": target_id,
                    "name": clean_name,
                    "custom_bg": bg_val,
                    "custom_fg": fg_val,
                    "custom_accent": acc_val,
                    "bg_image_path": img_path,
                    "bg_image_dim": dim_val,
                    "chart_blur": blur_val,
                    "chart_opacity": op_val,
                    "modal_opacity": m_op_val,
                    "modal_blur": m_blur_val
                })
                updated = True
                break

        if not updated:
            target_id = f"p_{int(time.time() * 1000)}_{len(presets)}"
            presets.append({
                "id": target_id,
                "name": clean_name,
                "custom_bg": bg_val,
                "custom_fg": fg_val,
                "custom_accent": acc_val,
                "bg_image_path": img_path,
                "bg_image_dim": dim_val,
                "chart_blur": blur_val,
                "chart_opacity": op_val,
                "modal_opacity": m_op_val,
                "modal_blur": m_blur_val
            })
            if bp_match and isinstance(self.config.get("hidden_builtin_presets"), list):
                rem = [x for x in self.config["hidden_builtin_presets"] if x != bp_match["id"]]
                if rem:
                    self.config["hidden_builtin_presets"] = rem
                else:
                    self.config.pop("hidden_builtin_presets", None)

        self.config["custom_bg"] = bg_val
        self.config["custom_fg"] = fg_val
        self.config["custom_accent"] = acc_val
        self.config["bg_theme"] = "custom"
        self.config["active_theme_preset"] = target_id
        self.save_config()

        thumb_tok = self._make_path_token(img_path)
        thumb_uri = self._get_bg_thumb_data_uri(img_path) if thumb_tok else ""
        img_note = " (inkl. Hintergrundbild)" if thumb_tok else " (Farben)"
        verb = "aktualisiert" if (updated or bp_match is not None) else "gespeichert"
        return {
            "ok": True,
            "id": target_id,
            "thumb_token": thumb_tok,
            "thumb_uri": thumb_uri,
            "message": f"✅ Design '{clean_name}'{img_note} {verb}!",
            "state": self.build_ui_state_payload(include_bg_image=True)
        }

    def apply_theme_preset(self, preset_id):
        pid = str(preset_id or "").strip()
        found = None
        for p in self._get_effective_theme_presets():
            if isinstance(p, dict) and str(p.get("id") or "").strip() == pid:
                found = p
                break
        if found:
            bg_val = str(found.get("custom_bg") or "#0b132b")
            fg_val = str(found.get("custom_fg") or "#1c2541")
            acc_val = str(found.get("custom_accent") or "#38bdf8")
            if _is_valid_hex(bg_val):
                self.config["custom_bg"] = bg_val
            if _is_valid_hex(fg_val):
                self.config["custom_fg"] = fg_val
            if _is_valid_hex(acc_val):
                self.config["custom_accent"] = acc_val
            self.config["bg_theme"] = "custom"
            self.config["active_theme_preset"] = pid
            self.config["bg_image_path"] = self._resolve_preset_bg_ref(found)
            self.config["bg_image_dim"] = max(0, min(95, int(found.get("bg_image_dim", 50))))
            self.config["chart_blur"] = max(0, min(24, int(found.get("chart_blur", 6))))
            self.config["chart_opacity"] = max(0, min(100, int(found.get("chart_opacity", 47))))
            if "modal_opacity" in found:
                self.config["modal_opacity"] = max(0, min(100, int(found.get("modal_opacity", 10))))
            if "modal_blur" in found:
                self.config["modal_blur"] = max(0, min(24, int(found.get("modal_blur", 20))))
            self.save_config()
        return self.build_ui_state_payload(include_bg_image=True)

    def delete_theme_preset(self, preset_id):
        pid = str(preset_id or "").strip()
        changed = False
        hide_id = pid if pid in _BUILTIN_PRESET_BY_ID else ""
        presets = self.config.get("saved_theme_presets")
        if isinstance(presets, list):
            new_presets = []
            for p in presets:
                if isinstance(p, dict) and str(p.get("id") or "").strip() == pid:
                    changed = True
                    bp_same = _BUILTIN_PRESET_BY_NAME.get(str(p.get("name") or "").strip().lower())
                    if bp_same:
                        hide_id = bp_same["id"]
                else:
                    new_presets.append(p)
            if changed:
                self.config["saved_theme_presets"] = new_presets
        if hide_id:
            hidden = self.config.get("hidden_builtin_presets")
            hidden_list = list(hidden) if isinstance(hidden, list) else []
            if hide_id not in hidden_list:
                hidden_list.append(hide_id)
                self.config["hidden_builtin_presets"] = hidden_list
                changed = True
        if str(self.config.get("active_theme_preset") or "").strip() == pid:
            self.config["active_theme_preset"] = ""
            changed = True
        if changed:
            self.save_config()
        return self.build_ui_state_payload()

    def _get_bg_image_token(self):
        return self._make_path_token(self._get_active_bg_ref())

    def _get_bg_image_data_uri(self):
        raw_ref = self._get_active_bg_ref()
        p = _resolve_bg_image_path(raw_ref)
        if not p:
            return ""
        try:
            mt = os.path.getmtime(p)
            ckey = (p, mt)
            cached_uri = self._bg_img_cache.get(ckey)
            if cached_uri:
                self._bg_img_cache[ckey] = self._bg_img_cache.pop(ckey)
                return cached_uri
            raw_bytes = None
            mime = "image/jpeg"
            if raw_ref.startswith(PRESET_URI_PREFIX):
                ext = os.path.splitext(p)[1].lower()
                mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
                with open(p, "rb") as f:
                    raw_bytes = f.read()
            elif HAS_PIL:
                try:
                    import io
                    with Image.open(p) as im:
                        im = im.convert("RGB")
                        if im.width > 1920 or im.height > 1080:
                            im.thumbnail((1920, 1080), Image.LANCZOS)
                        buf = io.BytesIO()
                        im.save(buf, format="JPEG", quality=82, optimize=True)
                        raw_bytes = buf.getvalue()
                except Exception:
                    raw_bytes = None
            if raw_bytes is None:
                ext = os.path.splitext(p)[1].lower()
                mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
                with open(p, "rb") as f:
                    raw_bytes = f.read()
            b64 = base64.b64encode(raw_bytes).decode("ascii")
            uri = f"data:{mime};base64,{b64}"
            self._bg_img_cache[ckey] = uri
            while len(self._bg_img_cache) > 6:
                self._bg_img_cache.pop(next(iter(self._bg_img_cache)))
            return uri
        except Exception:
            return ""

    def choose_bg_image(self):
        if not self.window or not HAS_WEBVIEW:
            return self.build_ui_state_payload(include_bg_image=True)
        try:
            files = self.window.create_file_dialog(
                webview.OPEN_DIALOG,
                file_types=("Bilder (*.png;*.jpg;*.jpeg;*.webp)", "Alle Dateien (*.*)")
            )
            if files and len(files) > 0:
                self.config["bg_image_path"] = files[0]
                self.config["active_theme_preset"] = ""
                self.save_config()
        except Exception:
            pass
        return self.build_ui_state_payload(include_bg_image=True)

    def clear_bg_image(self):
        self.config["bg_image_path"] = ""
        self.config["active_theme_preset"] = ""
        self.save_config()
        return self.build_ui_state_payload()

    def set_bg_image_dim(self, dim_pct):
        try:
            val = max(0, min(95, int(round(float(dim_pct)))))
        except Exception:
            val = 65
        self.config["bg_image_dim"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_chart_blur(self, blur_px):
        try:
            val = max(0, min(24, int(round(float(blur_px)))))
        except Exception:
            val = 12
        self.config["chart_blur"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_chart_opacity(self, opacity_pct):
        try:
            val = max(0, min(100, int(round(float(opacity_pct)))))
        except Exception:
            val = 47
        self.config["chart_opacity"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_modal_opacity(self, opacity_pct):
        try:
            val = max(0, min(100, int(round(float(opacity_pct)))))
        except Exception:
            val = 10
        self.config["modal_opacity"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_modal_blur(self, blur_px):
        try:
            val = max(0, min(24, int(round(float(blur_px)))))
        except Exception:
            val = 20
        self.config["modal_blur"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def sync_modal_from_dashboard(self):
        self.config["modal_opacity"] = max(0, min(100, int(self.config.get("chart_opacity", 47))))
        self.config["modal_blur"] = max(0, min(24, int(self.config.get("chart_blur", 6))))
        self.save_config()
        return self.build_ui_state_payload()

    def set_bg_acc_open(self, open_ids):
        """Speichert aufgeklappte Bereiche der Hintergrundeinstellungen leichtgewichtig (ohne UI-Redraw)."""
        raw = open_ids if isinstance(open_ids, list) else []
        cleaned = [x for x in BG_ACC_VALID_IDS if x in raw]
        if self.config.get("bg_acc_open") != cleaned:
            self.config["bg_acc_open"] = cleaned
            self.save_config()
        return {"ok": True, "bg_acc_open": cleaned}

    def set_contour_level(self, level):
        try:
            val = max(0, min(4, int(round(float(level)))))
        except Exception:
            val = 0
        self.config["contour_level"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_contour_opacity(self, opacity_pct):
        try:
            val = max(10, min(100, int(round(float(opacity_pct)))))
        except Exception:
            val = 45
        self.config["contour_opacity"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_contour_speed(self, speed_pct):
        try:
            val = max(25, min(250, int(round(float(speed_pct)))))
        except Exception:
            val = 100
        self.config["contour_speed"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_contour_blur(self, blur_px):
        try:
            val = max(0, min(16, int(round(float(blur_px)))))
        except Exception:
            val = 4
        self.config["contour_blur"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_contour_thickness(self, thickness_px):
        try:
            val = max(1.0, min(5.0, round(float(thickness_px) * 2.0) / 2.0))
        except Exception:
            val = 2.0
        self.config["contour_thickness"] = val
        self.save_config()
        return self.build_ui_state_payload()

    def set_ui_layout(self, layout_mode):
        self.active_ui_layout = "classic" if str(layout_mode or "").strip().lower() == "classic" else "new"
        return self.build_ui_state_payload()

    # ================= UPDATE-PRÜFUNG ÜBER GITHUB (v0.90) =================
    @staticmethod
    def _version_tuple(v):
        nums = re.findall(r"\d+", str(v or ""))
        return tuple(int(n) for n in nums[:4]) if nums else (0,)

    def check_for_update(self, force=False):
        """Fragt das neueste GitHub-Release ab und vergleicht es mit APP_VERSION.
        Sendet keine Nutzerdaten – nur eine normale Anfrage an die GitHub-API. Fehler blockieren nie den Start."""
        enabled = bool(self.config.get("update_check_enabled", True))
        res = {"ok": False, "current": APP_VERSION, "latest": "", "newer": False, "skipped": False,
               "url": GITHUB_RELEASES_URL, "name": "", "notes": "", "enabled": enabled, "reason": ""}
        if not force and not enabled:
            res["reason"] = "disabled"
            return res
        cached = getattr(self, "_update_info", None)
        if cached and not force:
            out = dict(cached); out["enabled"] = enabled
            out["skipped"] = bool(out.get("latest")) and out["latest"] == str(self.config.get("update_skip_version") or "")
            return out
        try:
            req = urllib.request.Request(GITHUB_LATEST_API, headers={
                "User-Agent": f"BrawlhallaLiveTracker/{APP_VERSION}",
                "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            tag = str(data.get("tag_name") or "").strip()
            if not tag:
                res["reason"] = "no_release"
                return res
            url = str(data.get("html_url") or "")
            notes = str(data.get("body") or "").replace("\r\n", "\n").strip()
            if len(notes) > 900:
                notes = notes[:900].rsplit("\n", 1)[0] + "\n…"
            res.update({
                "ok": True, "latest": tag,
                "newer": self._version_tuple(tag) > self._version_tuple(APP_VERSION),
                "url": url if url.startswith("https://github.com/") else GITHUB_RELEASES_URL,
                "name": str(data.get("name") or tag)[:120], "notes": notes})
            res["skipped"] = tag == str(self.config.get("update_skip_version") or "")
            self._update_info = dict(res)
        except urllib.error.HTTPError as ex:
            res["reason"] = "no_release" if ex.code == 404 else f"http_{ex.code}"
        except Exception:
            res["reason"] = "offline"
        return res

    def set_update_check_enabled(self, enabled):
        self.config["update_check_enabled"] = bool(enabled)
        self.save_config()
        return self.build_ui_state_payload()

    def skip_update_version(self, version):
        self.config["update_skip_version"] = str(version or "").strip()[:40]
        self.save_config()
        return {"ok": True}

    def open_update_page(self, url=""):
        url = str(url or "")
        if not url.startswith(f"https://github.com/{GITHUB_REPO}/"):
            url = GITHUB_RELEASES_URL
        try:
            webbrowser.open(url)
            return {"ok": True}
        except Exception as ex:
            return {"ok": False, "message": str(ex)}

    def set_ui_language(self, lang):
        """Oberflächen-Sprache: 'en' (Standard) oder 'de' – gilt für Tracker und OBS-Overlay."""
        self.config["ui_language"] = "de" if str(lang or "").strip().lower() == "de" else "en"
        self.save_config()
        return self.build_ui_state_payload()

    def add_manual_match(self, outcome, opponent, reason):
        if not self.active_profile or outcome not in ("WIN", "LOSS"):
            return self.build_ui_state_payload()
        now_dt = datetime.now()
        d_str = now_dt.strftime("%Y-%m-%d")
        t_str = now_dt.strftime("%H:%M:%S")
        is_w = (outcome == "WIN")
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile)
            dkey = mode_to_daily_key(self.active_mode)
            dmap = pdata.setdefault(dkey, {}).setdefault(d_str, {"wins": 0, "losses": 0})
            if is_w:
                dmap["wins"] = int(dmap.get("wins", 0)) + 1
            else:
                dmap["losses"] = int(dmap.get("losses", 0)) + 1
            pdata.setdefault("matches", []).append({
                "id": f"man_{time.time_ns()}",
                "date": d_str,
                "time": t_str,
                "mode": self.active_mode,
                "outcome": outcome,
                "is_win": is_w,
                "reason": (reason or "Normal").strip(),
                "opponent": (opponent or "Gegner").strip(),
                "playlist": f"{self.active_mode} 1v1",
                "replay": "",
                "map_name": ""
            })
            self.save_state()
        self.reload_from_disk()
        return self.build_ui_state_payload()

    def correct_match(self, match_id, new_outcome, new_reason):
        if not self.active_profile:
            return self.build_ui_state_payload()
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile)
            target = None
            for m in pdata.get("matches", []):
                if m.get("id") == match_id:
                    target = m
                    break
            if target:
                old_is_w = target.get("is_win")
                new_is_w = True if new_outcome == "WIN" else (False if new_outcome == "LOSS" else old_is_w)
                mode = target.get("mode", "Unranked")
                d_str = target.get("date") or datetime.now().strftime("%Y-%m-%d")
                dkey = mode_to_daily_key(mode)
                dmap = pdata.setdefault(dkey, {}).setdefault(d_str, {"wins": 0, "losses": 0})

                if old_is_w != new_is_w and new_is_w is not None:
                    if old_is_w is True:
                        dmap["wins"] = max(0, int(dmap.get("wins", 0)) - 1)
                    elif old_is_w is False:
                        dmap["losses"] = max(0, int(dmap.get("losses", 0)) - 1)
                    if new_is_w is True:
                        dmap["wins"] = int(dmap.get("wins", 0)) + 1
                    elif new_is_w is False:
                        dmap["losses"] = int(dmap.get("losses", 0)) + 1

                if new_outcome in ("WIN", "LOSS"):
                    target["outcome"] = new_outcome
                    target["is_win"] = new_is_w
                if new_reason:
                    target["reason"] = new_reason.strip()
                self.save_state()
        self.reload_from_disk()
        return self.build_ui_state_payload()

    def delete_match(self, match_id):
        if not self.active_profile:
            return self.build_ui_state_payload()
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile)
            matches = pdata.get("matches", [])
            removed = None
            new_list = []
            for m in matches:
                if m.get("id") == match_id and removed is None:
                    removed = m
                else:
                    new_list.append(m)
            if removed is not None:
                pdata["matches"] = new_list
                old_is_w = removed.get("is_win")
                mode = removed.get("mode", "Unranked")
                d_str = removed.get("date")
                dkey = mode_to_daily_key(mode)
                daily = pdata.setdefault(dkey, {})
                if d_str in daily:
                    if old_is_w is True:
                        daily[d_str]["wins"] = max(0, int(daily[d_str].get("wins", 0)) - 1)
                    elif old_is_w is False:
                        daily[d_str]["losses"] = max(0, int(daily[d_str].get("losses", 0)) - 1)
                    if daily[d_str].get("wins", 0) == 0 and daily[d_str].get("losses", 0) == 0:
                        del daily[d_str]
                self.save_state()
        self.reload_from_disk()
        return self.build_ui_state_payload()

    def launch_brawlhalla(self):
        try:
            if sys.platform.startswith("win"):
                os.startfile(f"steam://rungameid/{BRAWLHALLA_STEAM_ID}")
            else:
                webbrowser.open(f"steam://rungameid/{BRAWLHALLA_STEAM_ID}")
        except Exception:
            pass

    def choose_replay_dir(self):
        if not self.window or not HAS_WEBVIEW:
            return self.build_ui_state_payload()
        try:
            cur_dir = self.config.get("replay_dir", REPLAY_DIR)
            if not os.path.isdir(cur_dir) and os.path.isdir(USER_DEFAULT_REPLAY_DIR):
                cur_dir = USER_DEFAULT_REPLAY_DIR
            chosen = self.window.create_file_dialog(webview.FOLDER_DIALOG, directory=cur_dir)
            if chosen and len(chosen) > 0:
                self.config["replay_dir"] = chosen[0]
                self.save_config()
                self._replay_explorer_cache.clear()
                self.migrate_custom_matches_from_replays()
                self.reload_from_disk()
                self.set_status(f"Replay-Ordner: {chosen[0]}", "#38bdf8")
        except Exception:
            pass
        return self.build_ui_state_payload()

    def set_replay_dir_path(self, path_str):
        clean = str(path_str or "").strip()
        if clean == "__DEFAULT__":
            clean = _detect_default_replay_dir()
        if clean:
            self.config["replay_dir"] = clean
            self.save_config()
            self._replay_explorer_cache.clear()
            self.migrate_custom_matches_from_replays()
            self.reload_from_disk()
            self.set_status(f"Replay-Ordner: {clean}", "#38bdf8")
        return {"ok": True, "replay_dir": self.config.get("replay_dir", REPLAY_DIR), "state": self.build_ui_state_payload()}

    def open_replay_in_explorer(self, filename=""):
        rdir = self.config.get("replay_dir", REPLAY_DIR)
        if not os.path.isdir(rdir) and os.path.isdir(USER_DEFAULT_REPLAY_DIR):
            rdir = USER_DEFAULT_REPLAY_DIR
        if not os.path.isdir(rdir):
            return {"ok": False, "message": f"Ordner nicht gefunden: {rdir}"}
        target_file = os.path.join(rdir, os.path.basename(filename)) if filename else ""
        try:
            if sys.platform.startswith("win"):
                if target_file and os.path.exists(target_file):
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(target_file)])
                else:
                    os.startfile(os.path.normpath(rdir))
            else:
                return {"ok": False, "message": f"Pfad: {target_file or rdir}"}
            return {"ok": True}
        except Exception as ex:
            return {"ok": False, "message": f"Explorer konnte nicht geöffnet werden: {ex}"}

    def list_replay_folder_payload(self, run_sort=False):
        sorted_count = 0
        if run_sort:
            sorted_count = self.migrate_custom_matches_from_replays()
            if sorted_count > 0:
                self.reload_from_disk()

        rdir = self.config.get("replay_dir", REPLAY_DIR)
        if (not rdir or not os.path.isdir(rdir)) and os.path.isdir(USER_DEFAULT_REPLAY_DIR):
            rdir = USER_DEFAULT_REPLAY_DIR
        if not rdir or not os.path.isdir(rdir):
            return {"exists": False, "replay_dir": rdir or USER_DEFAULT_REPLAY_DIR, "default_replay_dir": USER_DEFAULT_REPLAY_DIR, "total_files": 0, "sorted_count": sorted_count, "items": []}

        with self.state_lock:
            known = list(self.state.get("profiles", {}).keys())
            pdata = self.get_profile_data(self.active_profile) if self.active_profile else default_profile_data()
            tracked_by_fn = {}
            for m in pdata.get("matches", []):
                rfn = os.path.basename(str(m.get("replay") or ""))
                if rfn:
                    tracked_by_fn[rfn] = m

        try:
            entries = []
            for fn in os.listdir(rdir):
                if not fn.lower().endswith(".replay"):
                    continue
                fp = os.path.join(rdir, fn)
                try:
                    st = os.stat(fp)
                    entries.append((st.st_mtime, st.st_size, fn, fp))
                except OSError:
                    continue
            entries.sort(key=lambda x: x[0], reverse=True)
        except Exception:
            entries = []

        total_files = len(entries)
        items = []
        for mtime, fsize, fn, fp in entries[:200]:
            ckey = (fp, mtime, fsize, self.active_profile)
            cached = self._replay_explorer_cache.get(ckey)
            if cached is None:
                try:
                    info, err = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=self.active_profile)
                except Exception as ex:
                    info, err = None, str(ex)
                if err or not info:
                    cached = {
                        "ignored": True,
                        "mode": "Other",
                        "mode_label": "Fehler",
                        "reason": err or "Nicht lesbar",
                        "opponent": "",
                        "outcome": "OFFEN",
                        "stocks_me": None,
                        "stocks_opp": None,
                        "map_name": clean_map_name_from_filename(fn),
                        "my_legend": "",
                        "opp_legend": ""
                    }
                elif info.get("ignored"):
                    cached = {
                        "ignored": True,
                        "mode": "Other",
                        "mode_label": "2v2 / FFA",
                        "reason": info.get("reason", "Kein 1v1"),
                        "opponent": "",
                        "outcome": "OFFEN",
                        "stocks_me": None,
                        "stocks_opp": None,
                        "map_name": clean_map_name_from_filename(fn),
                        "my_legend": "",
                        "opp_legend": ""
                    }
                else:
                    mode_v = info.get("mode", "Unranked")
                    my_m = info.get("my_meta") or {}
                    opp_m = info.get("opp_meta") or {}
                    cached = {
                        "ignored": False,
                        "mode": mode_v,
                        "mode_label": f"{mode_v} 1v1",
                        "reason": "",
                        "opponent": info.get("opponent", "Gegner"),
                        "outcome": info.get("outcome", "OFFEN"),
                        "stocks_me": info.get("stocks_me"),
                        "stocks_opp": info.get("stocks_opp"),
                        "map_name": info.get("map_name", ""),
                        "my_legend": get_legend_name(my_m.get("hero_id")) if my_m.get("hero_id") else (my_m.get("legend") or "?"),
                        "opp_legend": get_legend_name(opp_m.get("hero_id")) if opp_m.get("hero_id") else (opp_m.get("legend") or "?")
                    }
                if len(self._replay_explorer_cache) > 400:
                    self._replay_explorer_cache.clear()
                self._replay_explorer_cache[ckey] = cached

            tr_m = tracked_by_fn.get(fn)
            item = dict(cached)
            item["filename"] = fn
            item["mtime_str"] = datetime.fromtimestamp(mtime).strftime("%d.%m.%Y %H:%M")
            item["size_kb"] = round(fsize / 1024.0, 1)
            item["tracked"] = tr_m is not None
            item["match_id"] = tr_m.get("id", "") if tr_m else ""
            if tr_m and tr_m.get("mode"):
                item["mode"] = tr_m["mode"]
                item["mode_label"] = f"{tr_m['mode']} 1v1"
            items.append(item)

        return {
            "exists": True,
            "replay_dir": rdir,
            "default_replay_dir": USER_DEFAULT_REPLAY_DIR,
            "total_files": total_files,
            "sorted_count": sorted_count,
            "items": items
        }

    def get_replay_file_detail_payload(self, filename):
        """Lädt die vollständige Match-Detail-Vorschau direkt für eine .replay-Datei aus dem Ordner."""
        fp = self._find_replay_file(filename)
        if not fp or not os.path.exists(fp):
            return None
        with self.state_lock:
            known = list(self.state.get("profiles", {}).keys())
            p_cur = self.get_profile_data(self.active_profile) if self.active_profile else default_profile_data()
            my_cur_elo = int(p_cur.get("current_elo") or 0)
            my_peak_elo = int(p_cur.get("peak_elo") or my_cur_elo)
            my_tier = str(p_cur.get("rank_tier") or (elo_to_detailed_rank_tier(my_cur_elo) if my_cur_elo > 0 else "")).strip()
            pref_region = str(p_cur.get("rank_region") or "EU").strip().upper()
            base_fn = os.path.basename(fp)
            for m in p_cur.get("matches", []):
                if os.path.basename(str(m.get("replay") or "")) == base_fn:
                    return self.get_match_detail_payload(m.get("id"))

        info, err = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=self.active_profile)
        if err or not info or info.get("ignored"):
            return None

        mdt = datetime.fromtimestamp(os.path.getmtime(fp))
        preview_id = f"preview_{base_fn}"
        target = {
            "id": preview_id,
            "date": mdt.strftime("%Y-%m-%d"),
            "time": mdt.strftime("%H:%M:%S"),
            "mode": info.get("mode", "Unranked"),
            "outcome": info.get("outcome", "OFFEN"),
            "reason": "Normal" if not info.get("early_exit") else "Unklar / Quit",
            "opponent": info.get("opponent", "Gegner"),
            "replay": base_fn,
            "map_name": info.get("map_name", ""),
            "my_meta": dict(info.get("my_meta") or {}),
            "opp_meta": dict(info.get("opp_meta") or {}),
            "stocks_me": info.get("stocks_me"),
            "stocks_opp": info.get("stocks_opp"),
            "duration_sec": info.get("duration_sec", 0),
            "ko_events": info.get("ko_events", []),
            "my_elo_info": {"rating": my_cur_elo, "peak_rating": my_peak_elo, "tier": my_tier}
        }

        for side_key in ("my_meta", "opp_meta"):
            meta = target[side_key]
            hid = meta.get("hero_id")
            cid = meta.get("costume_id")
            sid = meta.get("stance_id")
            if hid:
                meta["legend"] = get_legend_name(hid)
            if cid is not None:
                meta["skin"] = get_skin_name(cid, hid)
            if sid is not None:
                meta["stance"] = get_stance_name(hid, sid)
                meta["stance_exact"] = bool(hid and get_stance_info(hid, sid))
            col_id = meta.get("color_id")
            if col_id is not None:
                c_name, c_hex = get_color_info(col_id)
                meta["color"] = c_name
                meta["color_hex"] = c_hex
            img_path = get_local_cached_skin_image_path(meta.get("legend", ""), meta.get("skin", ""))
            if img_path and os.path.exists(img_path):
                try:
                    with open(img_path, "rb") as imf:
                        meta["image_data_uri"] = f"data:image/png;base64,{base64.b64encode(imf.read()).decode('ascii')}"
                except Exception:
                    meta["image_data_uri"] = ""
            else:
                meta["image_data_uri"] = ""
                lg_q, sk_q, skey_q, mid_q = meta.get("legend", ""), meta.get("skin", ""), side_key, preview_id
                def _bg_fetch_skin_p(lg=lg_q, sk=sk_q, skey=skey_q, mid=mid_q):
                    fetched = get_cached_skin_image_path(lg, sk)
                    if fetched and os.path.exists(fetched) and self.ui_ready and not self.is_closing and self.window and HAS_WEBVIEW:
                        try:
                            with open(fetched, "rb") as imf:
                                uri_f = f"data:image/png;base64,{base64.b64encode(imf.read()).decode('ascii')}"
                            self.window.evaluate_js(
                                f"if (typeof updateDetailSkinImage === 'function') updateDetailSkinImage({json.dumps(mid)}, {json.dumps(skey)}, {json.dumps(uri_f)});"
                            )
                        except Exception:
                            pass
                threading.Thread(target=_bg_fetch_skin_p, daemon=True).start()

        opp_name_val = (target.get("opponent") or "").strip()
        opp_acc_id = (target.get("opp_meta") or {}).get("acc_id")
        if (opp_acc_id and int(opp_acc_id) >= 1000) or (opp_name_val and opp_name_val.lower() != "gegner"):
            target["opp_elo_info"] = {
                "status": "loading",
                "brawlhalla_id": str(int(opp_acc_id)) if (opp_acc_id and str(opp_acc_id).isdigit() and int(opp_acc_id) >= 1000) else ""
            }
            def _bg_opp_p(mid=preview_id, oname=opp_name_val, aid=opp_acc_id, reg=pref_region):
                o_info = lookup_opponent_elo_v1(oname, acc_id=aid, preferred_region=reg, force_refresh=False)
                if self.ui_ready and not self.is_closing and self.window and HAS_WEBVIEW:
                    try:
                        self.window.evaluate_js(
                            f"if (typeof updateDetailOpponentElo === 'function') updateDetailOpponentElo({json.dumps(mid)}, {json.dumps(o_info, ensure_ascii=False)});"
                        )
                    except Exception:
                        pass
            threading.Thread(target=_bg_opp_p, daemon=True).start()
        else:
            target["opp_elo_info"] = {"status": "unranked", "message": "Unranked"}
        return target

    def import_single_replay(self, filename):
        """Importiert ein einzelnes .replay aus dem Ordner direkt in den passenden Modus (Unranked/Ranked/Custom)."""
        fp = self._find_replay_file(filename)
        if not fp or not os.path.exists(fp):
            return {"ok": False, "message": "Replay-Datei nicht gefunden."}
        res = self._import_replay_file(fp, save=True)
        if res.get("ok"):
            self.reload_from_disk()
        return res

    def _import_replay_file(self, fp, save=True, skip_unidentified=False):
        """Kern-Import eines Replays. save=False für Sammel-Importe (gespeichert wird dann gebündelt)."""
        base_fn = os.path.basename(fp)
        with self.state_lock:
            known = list(self.state.get("profiles", {}).keys())
        info, err = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=self.active_profile)
        if err or not info:
            return {"ok": False, "message": f"Fehler beim Lesen: {err}"}
        if info.get("ignored"):
            return {"ok": False, "message": f"Ignoriert: {info.get('reason')}", "kind": "ignored"}
        if skip_unidentified and info.get("outcome") == "OFFEN" and (info.get("opponent") or "Gegner") == "Gegner":
            # Eigener Spieler im Replay nicht gefunden (z. B. anderer Account) -> nicht raten
            return {"ok": False, "message": "Spieler nicht erkannt", "kind": "unidentified"}

        prof = info.get("profile") or self.active_profile
        if not prof:
            return {"ok": False, "message": "Kein Profil aktiv."}
        mdt = datetime.fromtimestamp(os.path.getmtime(fp))
        d_str = mdt.strftime("%Y-%m-%d")
        t_str = mdt.strftime("%H:%M:%S")
        mode = info.get("mode", "Unranked")
        is_w = info.get("is_win")
        outcome = info.get("outcome", "OFFEN")

        with self.state_lock:
            pdata = self.get_profile_data(prof)
            for m in pdata.get("matches", []):
                if os.path.basename(str(m.get("replay") or "")) == base_fn:
                    return {"ok": False, "message": "Dieses Replay ist bereits im Tracker gespeichert.", "kind": "duplicate"}
            processed = set(self.state.get("processed", []))
            processed.add(base_fn)
            self.state["processed"] = list(processed)
            if is_w is not None:
                dkey = mode_to_daily_key(mode)
                dmap = pdata.setdefault(dkey, {}).setdefault(d_str, {"wins": 0, "losses": 0})
                if is_w:
                    dmap["wins"] += 1
                else:
                    dmap["losses"] += 1
            pdata.setdefault("matches", []).append({
                "id": f"imp_{base_fn}_{time.time_ns()}",
                "date": d_str,
                "time": t_str,
                "mode": mode,
                "outcome": outcome,
                "is_win": is_w,
                "reason": "Normal" if not info.get("early_exit") else "Unklar / Quit",
                "opponent": info.get("opponent", "Gegner"),
                "playlist": info.get("playlist", ""),
                "replay": base_fn,
                "map_name": info.get("map_name", ""),
                "level_id": info.get("level_id"),
                "my_meta": info.get("my_meta", {}),
                "opp_meta": info.get("opp_meta", {}),
                "stocks_me": info.get("stocks_me"),
                "stocks_opp": info.get("stocks_opp"),
                "duration_sec": info.get("duration_sec", 0),
                "ko_events": info.get("ko_events", [])
            })
            if save:
                self.save_state()
        return {"ok": True, "profile": prof, "message": f"✅ '{base_fn}' erfolgreich in '{mode} 1v1' importiert!"}

    # ================= ALTE REPLAYS ÜBERNEHMEN (v0.85, überarbeitet v0.87) =================
    def _detect_first_run_history(self):
        """Erster Start = noch nie ein Replay verarbeitet und noch kein Match gespeichert, aber Replays vorhanden."""
        try:
            with self.state_lock:
                if self.state.get("history_import_pending") is not None:
                    return
                has_matches = any((p.get("matches") or []) for p in (self.state.get("profiles") or {}).values())
                if self.state.get("processed") or has_matches:
                    return
            rdir = self.config.get("replay_dir", REPLAY_DIR)
            if os.path.isdir(rdir) and any(fn.lower().endswith(".replay") for fn in os.listdir(rdir)):
                with self.state_lock:
                    self.state["history_import_pending"] = True
        except Exception as ex:
            _log_error("Erststart-Erkennung", ex)

    @staticmethod
    def _replay_patch_of(fn):
        m = re.match(r"\[(\d+)\.(\d+)\]", os.path.basename(str(fn or "")))
        return (int(m.group(1)), int(m.group(2))) if m else None

    def _scan_replay_history(self):
        """Sucht Replays, die noch nicht im Tracker sind (nur gleiche Haupt-Version wie das neueste Replay)."""
        rdir = self.config.get("replay_dir", REPLAY_DIR)
        files = []
        try:
            for fn in os.listdir(rdir):
                if fn.lower().endswith(".replay"):
                    fp = os.path.join(rdir, fn)
                    try:
                        files.append((fn, os.path.getmtime(fp), self._replay_patch_of(fn)))
                    except OSError:
                        pass
        except Exception:
            return {"files": [], "newest_patch": None, "rdir": rdir, "ignored": 0, "unidentified": 0, "needs_profile": False}
        patches = [f[2] for f in files if f[2]]
        newest = max(patches) if patches else None
        with self.state_lock:
            known = set()
            for pdata in (self.state.get("profiles") or {}).values():
                for m in pdata.get("matches", []) or []:
                    known.add(os.path.basename(str(m.get("replay") or "")))
        cands = []
        for fn, mt, pt in files:
            if fn in known:
                continue
            if newest and (not pt or pt[0] != newest[0]):
                continue  # ältere Spielversionen liest der Decoder nicht zuverlässig
            cands.append((fn, mt, pt))
        cands.sort(key=lambda x: x[1])

        # Jedes Replay einmal vorab prüfen (ca. 1 ms pro Datei, Ergebnis wird zwischengespeichert):
        # Nur echte 1v1-Matches, in denen ein eigenes Profil mitspielt, werden gezählt und angeboten.
        with self.state_lock:
            prof_names = tuple(sorted((self.state.get("profiles") or {}).keys()))
        if not prof_names:
            return {"files": [], "newest_patch": newest, "rdir": rdir, "ignored": 0, "unidentified": 0,
                    "needs_profile": True, "candidates": len(cands)}
        cache_key = (prof_names, tuple(sorted(PROFILE_ID_MAP.items())), os.path.normcase(os.path.abspath(rdir)))
        cache = getattr(self, "_hist_cls_cache", None)
        if not isinstance(cache, dict) or cache.get("__key__") != cache_key:
            cache = {"__key__": cache_key}
            self._hist_cls_cache = cache
        out, n_ignored, n_unident = [], 0, 0
        for fn, mt, pt in cands:
            hit = cache.get(fn)
            if hit and hit[0] == mt:
                cls = hit[1]
            else:
                cls = "error"
                try:
                    info, err = parse_brawlhalla_replay_pure_python(os.path.join(rdir, fn), list(prof_names),
                                                                     fallback_profile=self.active_profile)
                    if err or not info:
                        cls = "error"
                    elif info.get("ignored"):
                        cls = "ignored"
                    elif info.get("outcome") == "OFFEN" and (info.get("opponent") or "Gegner") == "Gegner":
                        cls = "unidentified"
                    else:
                        cls = "ok"
                except Exception:
                    cls = "error"
                cache[fn] = (mt, cls)
            if cls == "ok":
                out.append((fn, mt, pt))
            elif cls == "unidentified":
                n_unident += 1
            else:
                n_ignored += 1
        return {"files": out, "newest_patch": newest, "rdir": rdir,
                "ignored": n_ignored, "unidentified": n_unident, "needs_profile": False}

    def _history_options(self, scan):
        now = time.time()
        files = scan["files"]
        newest = scan["newest_patch"]
        opts = [
            {"key": "7d", "label": "Letzte 7 Tage", "count": sum(1 for f in files if now - f[1] <= 7 * 86400)},
            {"key": "30d", "label": "Letzte 30 Tage", "count": sum(1 for f in files if now - f[1] <= 30 * 86400)},
        ]
        if newest:
            opts.append({"key": "patch", "label": f"Aktueller Patch {newest[0]}.{newest[1]:02d}",
                         "count": sum(1 for f in files if f[2] == newest)})
            opts.append({"key": "all", "label": f"Alle von Patch {newest[0]}.x", "count": len(files)})
        return opts

    def _history_select(self, scan, key):
        now = time.time()
        files = scan["files"]
        if key == "7d":
            return [f for f in files if now - f[1] <= 7 * 86400]
        if key == "30d":
            return [f for f in files if now - f[1] <= 30 * 86400]
        if key == "patch":
            return [f for f in files if f[2] == scan["newest_patch"]]
        return list(files)

    def _history_profile_ready(self, scan):
        """Prüft an bis zu 6 neuen Replays, ob der Spieler eines Profils darin erkannt wird."""
        with self.state_lock:
            known = list((self.state.get("profiles") or {}).keys())
        if not known:
            return False
        for fn, _mt, _pt in list(reversed(scan["files"]))[:6]:
            try:
                info, err = parse_brawlhalla_replay_pure_python(os.path.join(scan["rdir"], fn), known,
                                                                 fallback_profile=self.active_profile)
            except Exception:
                continue
            if info and not err and not info.get("ignored") and not (
                    info.get("outcome") == "OFFEN" and (info.get("opponent") or "Gegner") == "Gegner"):
                return True
        return False

    def get_history_import_info(self):
        prog = dict(getattr(self, "_history_progress", None) or {})
        if prog.get("running"):
            return {"running": True, "progress": prog}
        scan = self._scan_replay_history()
        with self.state_lock:
            pending = bool(self.state.get("history_import_pending"))
        total = len(scan["files"])
        return {
            "running": False,
            "pending": pending and (total > 0 or scan.get("unidentified", 0) > 0 or bool(scan.get("needs_profile"))),
            "needs_profile": bool(scan.get("needs_profile")),
            "total": total,
            "options": self._history_options(scan),
            "newest_patch": f"{scan['newest_patch'][0]}.{scan['newest_patch'][1]:02d}" if scan["newest_patch"] else "",
            # Gesperrt nur, wenn es 1v1-Replays gibt, in denen aber kein eigenes Profil erkannt wird
            "profile_ready": not scan.get("needs_profile") and not (total == 0 and scan.get("unidentified", 0) > 0),
            "ignored_count": scan.get("ignored", 0),
            "unidentified_count": scan.get("unidentified", 0),
            "active_profile": self.active_profile or "",
            "last_result": prog if prog.get("finished") else None,
        }

    def dismiss_history_import(self):
        with self.state_lock:
            self.state["history_import_pending"] = False
            self.save_state()
        return True

    def start_history_import(self, key):
        lock = getattr(self, "_history_start_lock", None)
        if lock is None:
            lock = self._history_start_lock = threading.Lock()
        with lock:
            return self._start_history_import_locked(key)

    def _start_history_import_locked(self, key):
        prog = getattr(self, "_history_progress", None) or {}
        if prog.get("running"):
            return {"ok": False, "message": "Import läuft bereits."}
        scan = self._scan_replay_history()
        sel = self._history_select(scan, str(key or "all"))
        if not sel:
            return {"ok": False, "message": "Keine passenden Replays gefunden."}
        self._history_progress = {"running": True, "finished": False, "total": len(sel), "done": 0,
                                  "imported": 0, "skipped": 0, "unidentified": 0, "errors": 0}
        threading.Thread(target=self._history_import_worker, args=(scan["rdir"], sel), daemon=True).start()
        return {"ok": True, "total": len(sel)}

    def get_history_import_progress(self):
        return dict(getattr(self, "_history_progress", None) or {})

    def _sort_profile_matches(self, profile_names):
        """Matches chronologisch sortieren (wichtig für Serien, Verlauf & Session-Werte)."""
        for pname in profile_names:
            pdata = (self.state.get("profiles") or {}).get(pname)
            if pdata and isinstance(pdata.get("matches"), list):
                pdata["matches"].sort(key=lambda m: (str(m.get("date") or ""), str(m.get("time") or "")))

    def _history_import_worker(self, rdir, sel):
        prog = self._history_progress
        touched = set()
        try:
            for i, (fn, _mt, _pt) in enumerate(sel, start=1):
                try:
                    res = self._import_replay_file(os.path.join(rdir, fn), save=False, skip_unidentified=True)
                    if res.get("ok"):
                        prog["imported"] += 1
                        touched.add(res.get("profile"))
                    elif res.get("kind") == "unidentified":
                        prog["unidentified"] += 1
                    elif res.get("kind") in ("ignored", "duplicate"):
                        prog["skipped"] += 1
                    else:
                        prog["errors"] += 1
                except Exception as ex:
                    prog["errors"] += 1
                    _log_error("Replay-Sammelimport", ex)
                prog["done"] = i
                if i % 40 == 0:
                    with self.state_lock:
                        self._sort_profile_matches(touched)
                        self.save_state()
            with self.state_lock:
                self._sort_profile_matches(touched)
                self.state["history_import_pending"] = False
                self.save_state()
            self.reload_from_disk()
        finally:
            prog["running"] = False
            prog["finished"] = True

    def test_latest_replay(self):
        rdir = self.config.get("replay_dir", REPLAY_DIR)
        if not os.path.isdir(rdir):
            return {"message": f"Ordner nicht gefunden: {rdir}"}
        files = [os.path.join(rdir, f) for f in os.listdir(rdir) if f.endswith(".replay")]
        if not files:
            return {"message": "Keine .replay-Dateien im Ordner gefunden."}
        latest = max(files, key=os.path.getmtime)
        with self.state_lock:
            known = list(self.state.get("profiles", {}).keys())
        info, err = parse_brawlhalla_replay_pure_python(latest, known, fallback_profile=self.active_profile)
        if err:
            return {"message": f"Fehler beim Lesen: {err}"}
        if info.get("ignored"):
            return {"message": f"Ignoriert: {info.get('reason')}"}
        return {
            "message": (
                f"Datei: {os.path.basename(latest)}\n"
                f"Modus: {info.get('mode')} 1v1 | Profil: {info.get('profile')} | Gegner: {info.get('opponent')}\n"
                f"Map: {info.get('map_name')} | Ergebnis: {info.get('outcome')} "
                f"(Stocks {info.get('stocks_me')}:{info.get('stocks_opp')})\n"
                f"Du: {info.get('my_meta', {}).get('legend')} ({info.get('my_meta', {}).get('skin')}) [ID: {info.get('my_meta', {}).get('acc_id') or '-'}]\n"
                f"Gegner: {info.get('opp_meta', {}).get('legend')} [ID: {info.get('opp_meta', {}).get('acc_id') or '-'}]"
            )
        }

    def resolve_pending(self, pid, decision):
        found = None
        remaining = []
        for item in self.pending_checks:
            if item.get("id") == pid and found is None:
                found = item
            else:
                remaining.append(item)
        self.pending_checks = remaining
        if found and decision in ("WIN", "LOSS"):
            prof = found.get("profile") or self.active_profile
            mode = found.get("mode", "Unranked")
            date_str = found.get("date") or datetime.now().strftime("%Y-%m-%d")
            is_w = (decision == "WIN")
            with self.state_lock:
                pdata = self.get_profile_data(prof)
                dkey = mode_to_daily_key(mode)
                dmap = pdata.setdefault(dkey, {})
                dmap.setdefault(date_str, {"wins": 0, "losses": 0})
                if is_w:
                    dmap[date_str]["wins"] += 1
                else:
                    dmap[date_str]["losses"] += 1
                for m in pdata.get("matches", []):
                    if m.get("id") == pid:
                        m["outcome"] = decision
                        m["is_win"] = is_w
                        m["reason"] = "Manuell korrigiert"
                self.save_state()
            self.reload_from_disk()
        return self.build_ui_state_payload()

    def _compute_local_h2h(self, target_name="", target_id=""):
        t_name = (target_name or "").strip().lower()
        t_id = re.sub(r"\D+", "", str(target_id or "").strip())
        matched = []
        wins = losses = 0
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile) if self.active_profile else default_profile_data()
            for m in reversed(pdata.get("matches", [])):
                opp_n = (m.get("opponent") or "").strip().lower()
                opp_aid = str((m.get("opp_meta") or {}).get("acc_id") or "").strip()
                opp_elo_bid = str((m.get("opp_elo_info") or {}).get("brawlhalla_id") or "").strip()
                id_match = bool(t_id and (opp_aid == t_id or opp_elo_bid == t_id))
                name_match = bool(t_name and opp_n == t_name)
                if id_match or name_match:
                    out = m.get("outcome", "OFFEN")
                    if out == "WIN" or m.get("is_win") is True:
                        wins += 1
                    elif out == "LOSS" or m.get("is_win") is False:
                        losses += 1
                    sm, so = m.get("stocks_me"), m.get("stocks_opp")
                    stocks_str = f"{sm}:{so}" if (sm is not None and so is not None) else ""
                    opp_meta = m.get("opp_meta") or {}
                    opp_lg = get_legend_name(opp_meta.get("hero_id")) if opp_meta.get("hero_id") else (opp_meta.get("legend") or "-")
                    matched.append({
                        "id": m.get("id", ""),
                        "date": m.get("date", ""),
                        "mode": m.get("mode", "Unranked"),
                        "outcome": out,
                        "map_name": m.get("map_name", ""),
                        "stocks_str": stocks_str,
                        "opp_legend": opp_lg
                    })
        lg_counts = {}
        for hm in matched:
            lg_n = str(hm.get("opp_legend") or "").strip()
            if lg_n and lg_n != "-":
                lg_counts[lg_n] = lg_counts.get(lg_n, 0) + 1
        top_opp_legends = [
            {"name": k, "games": v}
            for k, v in sorted(lg_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        ]
        return {"games": len(matched), "wins": wins, "losses": losses, "matches": matched, "opp_legends": top_opp_legends}

    def _collect_local_player_directory(self, include_replay_scan=False):
        """
        Baut blitzschnell ein lokales Verzeichnis (Name <-> Brawlhalla-ID) aus:
          1) Allen eigenen Profilen
          2) Allen gespeicherten Matches über ALLE Profile
          3) Allen gecachten Profilen aus player_search_cache.json (inkl. Unranked!)
          4) Optional (lazy, mtime-gecacht): alle .replay-Dateien im BrawlhallaReplays-Ordner
        """
        entries = {}

        def _add(bid_raw, name_raw, source_lbl, rating=0, tier="", region=""):
            bid_s = re.sub(r"\D+", "", str(bid_raw or "").strip())
            if not bid_s or not bid_s.isdigit() or int(bid_s) < 1000:
                return
            nm = str(name_raw or "").strip()
            if not nm or nm.lower() == "gegner":
                return
            ex = entries.get(bid_s)
            if ex is None:
                entries[bid_s] = {
                    "brawlhalla_id": bid_s,
                    "name": nm,
                    "names_lower": {nm.lower()},
                    "rating": int(rating or 0),
                    "tier": str(tier or "").strip(),
                    "region": str(region or "").strip(),
                    "source": source_lbl,
                }
            else:
                ex["names_lower"].add(nm.lower())
                if int(rating or 0) > ex["rating"]:
                    ex["rating"] = int(rating or 0)
                    if tier:
                        ex["tier"] = str(tier).strip()
                if region and not ex["region"]:
                    ex["region"] = str(region).strip()

        with self.state_lock:
            for pname, pdata in (self.state.get("profiles") or {}).items():
                if not isinstance(pdata, dict):
                    continue
                _add(
                    pdata.get("brawlhalla_id"),
                    pname,
                    "Eigenes Profil",
                    rating=pdata.get("current_elo") or 0,
                    tier=pdata.get("rank_tier") or "",
                    region=pdata.get("rank_region") or "",
                )
                for m in reversed(pdata.get("matches", [])):
                    if not isinstance(m, dict):
                        continue
                    om = m.get("opp_meta") or {}
                    oe = m.get("opp_elo_info") or {}
                    aid = om.get("acc_id") or oe.get("brawlhalla_id")
                    _add(
                        aid,
                        m.get("opponent"),
                        "Match-Verlauf",
                        rating=oe.get("rating") if oe.get("status") == "found" else 0,
                        tier=oe.get("tier") if oe.get("status") == "found" else "",
                        region=oe.get("region") if oe.get("status") == "found" else "",
                    )

        with _PLAYER_CACHE_LOCK:
            _load_player_cache_once()
            for bid_k, centry in _PLAYER_CACHE_MEM.items():
                prof_c = (centry or {}).get("profile") or {}
                rk_c = prof_c.get("ranked") or {}
                _add(
                    prof_c.get("brawlhalla_id") or bid_k,
                    prof_c.get("name"),
                    "Profil-Cache",
                    rating=rk_c.get("rating") or 0,
                    tier=rk_c.get("tier") or "",
                    region=rk_c.get("region") or "",
                )

        if include_replay_scan:
            if not hasattr(self, "_replay_players_cache"):
                self._replay_players_cache = {}
            for rdir in self._candidate_replay_dirs():
                try:
                    rep_files = []
                    for fn in os.listdir(rdir):
                        if fn.lower().endswith(".replay"):
                            fp = os.path.join(rdir, fn)
                            try:
                                rep_files.append((os.path.getmtime(fp), fp))
                            except OSError:
                                pass
                    rep_files.sort(reverse=True)
                    for mt, fp in rep_files[:120]:
                        ckey = (fp, mt)
                        plist = self._replay_players_cache.get(ckey)
                        if plist is None:
                            plist = _extract_replay_players_light(fp)
                            if len(self._replay_players_cache) > 300:
                                self._replay_players_cache.clear()
                            self._replay_players_cache[ckey] = plist
                        for nm, aid in plist:
                            _add(aid, nm, "Replay-Ordner")
                except Exception:
                    continue

        return list(entries.values())

    def _search_local_players(self, query):
        q_low = (query or "").strip().lower()
        if not q_low:
            return [], []

        def _match_list(directory):
            ex_hits, part_hits = [], []
            for item in directory:
                nset = item["names_lower"]
                if q_low in nset:
                    ex_hits.append(item)
                elif any(q_low in n for n in nset):
                    part_hits.append(item)
            return ex_hits, part_hits

        dir_fast = self._collect_local_player_directory(include_replay_scan=False)
        exact, partial = _match_list(dir_fast)
        if not exact:
            dir_full = self._collect_local_player_directory(include_replay_scan=True)
            exact, partial = _match_list(dir_full)
        return exact, partial

    def get_recent_opponents_payload(self):
        with self.state_lock:
            if not self.active_profile:
                return {"my_profile": "", "my_brawlhalla_id": "", "opponents": []}
            p = self.get_profile_data(self.active_profile)
            my_bid = str(p.get("brawlhalla_id") or "").strip()
            matches = list(p.get("matches", []))

        local_name_to_id = {}
        for item in self._collect_local_player_directory(include_replay_scan=False):
            for nl in item["names_lower"]:
                local_name_to_id.setdefault(nl, item["brawlhalla_id"])

        seen = {}
        order = []
        for m in reversed(matches):
            oname = (m.get("opponent") or "").strip()
            if not oname or oname.lower() == "gegner":
                continue
            key = oname.lower()
            aid = (m.get("opp_meta") or {}).get("acc_id") or (m.get("opp_elo_info") or {}).get("brawlhalla_id") or ""
            aid_str = str(int(aid)) if (aid and str(aid).isdigit() and int(aid) >= 1000) else local_name_to_id.get(key, "")
            if key not in seen:
                seen[key] = {"name": oname, "acc_id": aid_str, "wins": 0, "losses": 0}
                order.append(key)
            elif aid_str and not seen[key]["acc_id"]:
                seen[key]["acc_id"] = aid_str
            if m.get("outcome") == "WIN" or m.get("is_win") is True:
                seen[key]["wins"] += 1
            elif m.get("outcome") == "LOSS" or m.get("is_win") is False:
                seen[key]["losses"] += 1

        return {
            "my_profile": self.active_profile,
            "my_brawlhalla_id": my_bid,
            "opponents": [seen[k] for k in order[:14]]
        }

    def _find_local_player_by_id(self, bid):
        bid_s = re.sub(r"\D+", "", str(bid or "").strip())
        if not bid_s:
            return None
        for item in self._collect_local_player_directory(include_replay_scan=False):
            if item.get("brawlhalla_id") == bid_s:
                return {
                    "brawlhalla_id": bid_s,
                    "name": item.get("name", ""),
                    "rating": int(item.get("rating") or 0),
                    "tier": str(item.get("tier") or "").strip(),
                    "region": str(item.get("region") or "").strip(),
                    "source": str(item.get("source") or "Lokal").strip(),
                }
        return None

    def load_player_profile_by_id(self, brawlhalla_id, force_refresh=False):
        bid = re.sub(r"\D+", "", str(brawlhalla_id or "").strip())
        local_meta = self._find_local_player_by_id(bid)
        profile, err, diag = fetch_brawlhalla_v1_player_full_detailed(bid, force_refresh=bool(force_refresh))
        if err or not profile:
            local_name = (local_meta or {}).get("name", "")
            h2h_fallback = self._compute_local_h2h(local_name, bid)
            return {
                "status": "error",
                "retry_id": bid,
                "message": err or "Spielerprofil konnte nicht geladen werden.",
                "diag": diag or "",
                "local_player": local_meta,
                "h2h": h2h_fallback
            }
        prof_out = dict(profile)
        if local_meta and local_meta.get("name") and str(prof_out.get("name") or "").startswith("Spieler #"):
            prof_out["name"] = local_meta["name"]
        rk_out = dict(prof_out.get("ranked") or {})
        rk_rating = int(rk_out.get("rating") or 0)
        rk_raw_tier = str(rk_out.get("tier") or "").strip()
        if rk_rating > 0:
            _, _, norm_t = _parse_rank_tier_parts(rk_raw_tier, rk_rating)
            if norm_t and norm_t != "Unranked":
                rk_out["tier"] = norm_t
            b_uri, _ = get_rank_badge_info(rk_out.get("tier", ""), rk_rating)
            rk_out["rank_badge_uri"] = b_uri
        else:
            rk_out["rank_badge_uri"] = ""
        prof_out["ranked"] = rk_out
        already_from_corehalla = str(prof_out.get("source") or "").strip().lower().startswith("corehalla")
        prof_out["level_source"] = "Corehalla" if already_from_corehalla else "API v1"
        # Account-Level-Korrektur für eigene Profile (API v1 liefert teils ein veraltetes Level)
        if not already_from_corehalla:
            with self.state_lock:
                own_ids = {str(p.get("brawlhalla_id") or "").strip() for p in (self.state.get("profiles") or {}).values()}
            if bid and bid in own_ids:
                lvl_fix = fetch_corehalla_account_level(bid, force_refresh=bool(force_refresh))
                if lvl_fix and int(lvl_fix.get("level") or 0) > 0:
                    if int(lvl_fix["level"]) != int(prof_out.get("level") or 0):
                        prof_out["level_api_v1"] = int(prof_out.get("level") or 0)
                    prof_out["level"] = int(lvl_fix["level"])
                    prof_out["xp"] = int(lvl_fix.get("xp") or prof_out.get("xp") or 0)
                    prof_out["level_source"] = "Corehalla"
                    if not prof_out.get("clan_name") and lvl_fix.get("clan_name"):
                        prof_out["clan_name"] = lvl_fix["clan_name"]
        try:
            self._record_weapon_snapshot(bid, profile)
        except Exception as sex:
            _log_error("Waffen-Schnappschuss", sex)
        eff_name = prof_out.get("name", "") or (local_meta or {}).get("name", "")
        h2h = self._compute_local_h2h(eff_name, prof_out.get("brawlhalla_id", ""))
        return {"status": "profile", "profile": prof_out, "h2h": h2h}

    def open_corehalla_search(self, query=""):
        """Öffnet Corehalla im Standardbrowser: bei ID/URL direkt das Profil, bei Namen die Startseite + Zwischenablage."""
        q = (query or "").strip()
        bid = extract_brawlhalla_id_from_query(q)
        if bid:
            url = f"https://corehalla.com/stats/player/{bid}"
            try:
                webbrowser.open(url)
                return {"ok": True, "url": url, "copied": False, "message": f"🌐 Corehalla-Profil #{bid} im Browser geöffnet."}
            except Exception as ex:
                return {"ok": False, "message": f"Browser konnte nicht geöffnet werden: {ex}"}
        copied = copy_text_to_clipboard(q) if q else False
        url = "https://corehalla.com/stats"
        try:
            webbrowser.open(url)
            if q and copied:
                msg = f"🌐 Corehalla im Browser geöffnet – '{q}' wurde in die Zwischenablage kopiert (dort Strg+V drücken und danach Link oder ID hier einfügen)."
            elif q:
                msg = f"🌐 Corehalla im Browser geöffnet – suche dort nach '{q}' und füge anschließend die Profil-URL oder ID hier ein."
            else:
                msg = "🌐 Corehalla im Browser geöffnet – kopiere dort eine Profil-URL oder Brawlhalla-ID und füge sie hier ein."
            return {"ok": True, "url": url, "copied": copied, "message": msg}
        except Exception as ex:
            return {"ok": False, "message": f"Browser konnte nicht geöffnet werden: {ex}"}

    def search_player_stats(self, query, region="EU", force_refresh=False):
        q = (query or "").strip()
        if not q:
            return {"status": "error", "message": "Bitte Namen, Brawlhalla-ID oder Corehalla-Link eingeben."}

        extracted_id = extract_brawlhalla_id_from_query(q)
        if extracted_id:
            res_id = self.load_player_profile_by_id(extracted_id, force_refresh=force_refresh)
            if res_id.get("status") == "profile" and not re.fullmatch(r"#?\d{4,12}", q):
                res_id["extracted_from_url"] = extracted_id
            return res_id

        # 2) Lokaler Smart-Spieler-Index (alle Profile, alle Matches, Profil-Cache & Replay-Ordner)
        #    Funktioniert 100 % zuverlässig auch für Unranked-Gegner!
        local_exact, local_partial = self._search_local_players(q)
        local_aid = local_exact[0]["brawlhalla_id"] if len(local_exact) == 1 else ""

        if len(local_exact) == 1:
            res_local = self.load_player_profile_by_id(local_aid, force_refresh=force_refresh)
            if res_local.get("status") == "profile":
                return res_local
            res_local["retry_id"] = local_aid
            return res_local

        candidates = []
        seen_ids = set()

        for loc in (local_exact + local_partial):
            bid = loc["brawlhalla_id"]
            if bid in seen_ids:
                continue
            seen_ids.add(bid)
            cr = int(loc.get("rating") or 0)
            candidates.append({
                "brawlhalla_id": bid,
                "name": loc["name"],
                "rating": cr,
                "tier": str(loc.get("tier") or (elo_to_detailed_rank_tier(cr) if cr > 0 else "Unranked")).strip(),
                "region": str(loc.get("region") or loc.get("source") or "Lokal").strip(),
                "is_local": True,
            })

        reg = (region or "EU").strip().upper()
        rows, diag = [], {"ok": True, "http_status": 0, "detail": ""}
        if not local_exact:
            rows, diag = _fetch_v1_leaderboard_by_name(q, region=reg, force_refresh=force_refresh, return_diag=True)
            if not rows and diag.get("ok") and reg != "ALL":
                rows, diag = _fetch_v1_leaderboard_by_name(q, region="ALL", force_refresh=force_refresh, return_diag=True)

            for r in rows:
                if not isinstance(r, dict):
                    continue
                bid = str(r.get("brawlhalla_id") or "").strip()
                if not bid or bid in seen_ids:
                    continue
                seen_ids.add(bid)
                rating = int(r.get("rating") or 0)
                candidates.append({
                    "brawlhalla_id": bid,
                    "name": str(r.get("name") or q).strip(),
                    "rating": rating,
                    "tier": str(r.get("tier") or (elo_to_detailed_rank_tier(rating) if rating > 0 else "Unranked")).strip(),
                    "region": str(r.get("region") or reg).strip(),
                    "is_local": False,
                })

        if len(candidates) == 1:
            return self.load_player_profile_by_id(candidates[0]["brawlhalla_id"], force_refresh=force_refresh)

        exact = [c for c in candidates if c["name"].lower() == q.lower()]
        if len(exact) == 1:
            return self.load_player_profile_by_id(exact[0]["brawlhalla_id"], force_refresh=force_refresh)

        if candidates:
            candidates.sort(key=lambda c: (-int(c["name"].lower() == q.lower()), -int(bool(c.get("is_local"))), -c["rating"]))
            top_cands = candidates[:12]
            for c in top_cands:
                cr = int(c.get("rating") or 0)
                if cr > 0:
                    _, _, cn = _parse_rank_tier_parts(c.get("tier", ""), cr)
                    if cn and cn != "Unranked":
                        c["tier"] = cn
                    c_uri, _ = get_rank_badge_info(c["tier"], cr)
                    c["rank_badge_uri"] = c_uri
                else:
                    c["rank_badge_uri"] = ""
            return {"status": "candidates", "candidates": top_cands}

        h2h_fallback = self._compute_local_h2h(q, local_aid or "")
        local_meta = self._find_local_player_by_id(local_aid) if local_aid else None
        if diag.get("ok"):
            err_msg = (
                f"Kein Spieler für '{q}' gefunden. Hinweis: Unranked-Spieler stehen nicht im Ranked-Leaderboard – "
                f"für eigene Gegner reicht der Replay-Name, für fremde Unranked-Spieler bitte Brawlhalla-ID oder Corehalla-Link einfügen."
            )
        else:
            err_msg = (
                f"Namenssuche für '{q}' über die Brawlhalla-API aktuell nicht möglich (Unranked-Spieler sind per Name generell nicht im Leaderboard). "
                f"Nutze '🌐 Corehalla' und füge die Profil-URL oder Brawlhalla-ID ein."
            )
        return {
            "status": "error",
            "retry_id": local_aid or "",
            "message": err_msg,
            "diag": diag.get("detail") or "",
            "http_status": diag.get("http_status", 0),
            "local_player": local_meta,
            "h2h": h2h_fallback
        }

    def _ensure_obs_session_initialized(self):
        """Stellt sicher, dass eine persistente OBS-Stream-Session existiert (ohne Alt-Matches zu zählen)."""
        with self.state_lock:
            sess = self.state.get("obs_session")
            if isinstance(sess, dict) and sess.get("initialized"):
                sess.setdefault("baseline_by_profile", {})
                sess.setdefault("baseline_elo_by_profile", {})
                sess.setdefault("manual_offsets_by_profile", {})
                sess.setdefault("started_at", time.time())
                return sess

            base_ids = {}
            base_elo = {}
            for pname, pdata in self.state.get("profiles", {}).items():
                if not isinstance(pdata, dict):
                    continue
                base_ids[pname] = [str(m.get("id") or "") for m in pdata.get("matches", []) if isinstance(m, dict) and m.get("id")]
                base_elo[pname] = int(pdata.get("current_elo") or 0)

            sess = {
                "initialized": True,
                "started_at": time.time(),
                "baseline_by_profile": base_ids,
                "baseline_elo_by_profile": base_elo,
                "manual_offsets_by_profile": {}
            }
            self.state["obs_session"] = sess
            self.save_state()
            return sess

    def _get_obs_bg_token(self):
        p = str(self.config.get("obs_bg_path") or "").strip()
        if not p or not os.path.isfile(p):
            return ""
        try:
            st = os.stat(p)
            return f"{os.path.basename(p)}_{int(st.st_mtime)}_{st.st_size}"
        except OSError:
            return ""

    def get_obs_bg_image_bytes(self):
        p = str(self.config.get("obs_bg_path") or "").strip()
        if not p or not os.path.isfile(p):
            return b"", "image/jpeg"
        try:
            mt = os.path.getmtime(p)
            c_path, c_mt, c_bytes, c_mime = self._obs_bg_cache
            if c_path == p and c_mt == mt and c_bytes:
                return c_bytes, c_mime
            raw_bytes = None
            mime = "image/jpeg"
            ext = os.path.splitext(p)[1].lower()
            if HAS_PIL:
                try:
                    import io
                    with Image.open(p) as im:
                        if im.width > 1280 or im.height > 720:
                            im.thumbnail((1280, 720), Image.LANCZOS)
                        buf = io.BytesIO()
                        if ext == ".png" and im.mode in ("RGBA", "LA", "P"):
                            im.convert("RGBA").save(buf, format="PNG", optimize=True)
                            mime = "image/png"
                        else:
                            im.convert("RGB").save(buf, format="JPEG", quality=88, optimize=True)
                            mime = "image/jpeg"
                        raw_bytes = buf.getvalue()
                except Exception:
                    raw_bytes = None
            if raw_bytes is None:
                mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
                with open(p, "rb") as f:
                    raw_bytes = f.read()
            self._obs_bg_cache = (p, mt, raw_bytes, mime)
            return raw_bytes, mime
        except Exception:
            return b"", "image/jpeg"

    def _compute_obs_session_counts(self):
        """Berechnet zuverlässig Session-Wins, Session-Losses & Session-Elo-Bilanz für das aktive Profil."""
        with self.state_lock:
            sess = self._ensure_obs_session_initialized()
            prof = self.active_profile
            mode_filter = str(self.config.get("obs_mode_filter") or "ranked_unranked").strip()
            allowed_modes = {
                "ranked_unranked": {"Ranked", "Unranked"},
                "ranked": {"Ranked"},
                "unranked": {"Unranked"},
                "all": {"Ranked", "Unranked", "Custom"}
            }.get(mode_filter, {"Ranked", "Unranked"})

            auto_w = 0
            auto_l = 0
            cur_elo = 0
            base_elo = 0
            sess_weapons = {}
            all_weapons = {}

            def _add_weapon_result(bucket, m):
                meta = m.get("my_meta") or {}
                pair = get_legend_weapons(meta.get("hero_id"), meta.get("legend") or "")
                if not pair:
                    return
                is_w = (m.get("outcome") == "WIN" or m.get("is_win") is True)
                is_l = (m.get("outcome") == "LOSS" or m.get("is_win") is False)
                if not (is_w or is_l):
                    return
                for wname in pair:
                    row = bucket.setdefault(wname, {"name": wname, "wins": 0, "losses": 0})
                    row["wins" if is_w else "losses"] += 1

            if prof:
                pdata = self.get_profile_data(prof)
                base_map = sess.setdefault("baseline_by_profile", {})
                base_cnt_map = sess.setdefault("baseline_count_by_profile", {})
                elo_map = sess.setdefault("baseline_elo_by_profile", {})

                matches_all = pdata.get("matches", [])
                if prof not in base_map:
                    base_map[prof] = [str(m.get("id") or "") for m in matches_all if isinstance(m, dict) and m.get("id")]
                    base_cnt_map[prof] = len(matches_all)
                baseline_ids = set(base_map.get(prof, []))
                base_cnt = int(base_cnt_map.get(prof, 0) or 0)

                for idx_m, m in enumerate(matches_all):
                    if not isinstance(m, dict):
                        continue
                    if m.get("mode", "Unranked") in allowed_modes:
                        _add_weapon_result(all_weapons, m)
                    mid = str(m.get("id") or "")
                    if mid:
                        if mid in baseline_ids:
                            continue
                    elif idx_m < base_cnt:
                        continue
                    if m.get("mode", "Unranked") not in allowed_modes:
                        continue
                    _add_weapon_result(sess_weapons, m)
                    out = m.get("outcome")
                    if out == "WIN" or m.get("is_win") is True:
                        auto_w += 1
                    elif out == "LOSS" or m.get("is_win") is False:
                        auto_l += 1

                cur_elo = int(pdata.get("current_elo") or 0)
                base_elo = int(elo_map.get(prof, 0) or 0)

                if cur_elo > 0 and base_elo <= 0:
                    elo_map[prof] = cur_elo
                    base_elo = cur_elo
                    self.save_state()

            prof_key = prof or "__default__"
            off_map = sess.setdefault("manual_offsets_by_profile", {})
            p_off = off_map.get(prof_key) if isinstance(off_map.get(prof_key), dict) else {}
            man_w = int(p_off.get("w", 0) or 0)
            man_l = int(p_off.get("l", 0) or 0)
            man_elo = int(p_off.get("elo", 0) or 0)

            wins = max(0, auto_w + man_w)
            losses = max(0, auto_l + man_l)
            auto_elo_delta = (cur_elo - base_elo) if (cur_elo > 0 and base_elo > 0) else 0
            elo_delta = auto_elo_delta + man_elo

            return {
                "profile": prof,
                "mode_filter": mode_filter,
                "wins": wins,
                "losses": losses,
                "auto_wins": auto_w,
                "auto_losses": auto_l,
                "elo_delta": elo_delta,
                "cur_elo": cur_elo,
                "baseline_elo": base_elo,
                "weapons_session": self._top_obs_weapons(sess_weapons),
                "weapons_all": self._top_obs_weapons(all_weapons)
            }

    @staticmethod
    def _top_obs_weapons(bucket, limit=3):
        rows = []
        for r in bucket.values():
            games = r["wins"] + r["losses"]
            rows.append({"name": r["name"], "wins": r["wins"], "losses": r["losses"], "games": games,
                         "winrate": round(r["wins"] / games * 100.0) if games else 0})
        rows.sort(key=lambda r: (-r["games"], -r["wins"], r["name"]))
        return rows[:limit]

    def build_obs_overlay_payload(self, server_id=None, as_json_bytes=False):
        bg_token = self._get_obs_bg_token()
        sid = str(server_id or "")
        cache_key = (self._state_rev, _LEGENDS_REV, self.active_profile, bg_token, sid)
        cached = self._obs_payload_cache
        if cached is not None and cached[0] == cache_key:
            return cached[2] if as_json_bytes else dict(cached[1])
        counts = self._compute_obs_session_counts()
        cache_key = (self._state_rev, _LEGENDS_REV, self.active_profile, bg_token, sid)
        payload = {
            "wins": counts["wins"],
            "losses": counts["losses"],
            "elo_delta": counts["elo_delta"],
            "cur_elo": counts["cur_elo"],
            "baseline_elo": counts["baseline_elo"],
            "profile": counts["profile"],
            "mode_filter": counts["mode_filter"],
            "preset": str(self.config.get("obs_preset") or "valhalla_blue"),
            "bg_token": bg_token,
            "bg_dim": int(self.config.get("obs_bg_dim", 44)),
            "bg_blur": int(self.config.get("obs_bg_blur", 2)),
            "card_opacity": int(self.config.get("obs_card_opacity", 96)),
            "glow_strength": int(self.config.get("obs_glow_strength", 70)),
            "show_elo": bool(self.config.get("obs_show_elo", True)),
            "animate": bool(self.config.get("obs_animate", True)),
            "session_started_at": float((self.state.get("obs_session") or {}).get("started_at") or 0),
            # Waffen im Overlay: Session-Waffen; vor dem ersten Match der Session die Top-Waffen insgesamt
            "weapon_mode": str(self.config.get("obs_weapon_mode") or "rotate"),
            "rotate_seconds": int(self.config.get("obs_rotate_seconds", 8) or 8),
            "ui_language": "de" if self.config.get("ui_language") == "de" else "en",
            "weapons": counts.get("weapons_session") or counts.get("weapons_all") or [],
            "weapons_scope": "session" if counts.get("weapons_session") else "all"
        }
        if sid:
            payload["server_id"] = sid
        raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._obs_payload_cache = (cache_key, payload, raw_bytes)
        return raw_bytes if as_json_bytes else dict(payload)

    def get_obs_info(self):
        running = bool(self.obs_server and self.obs_server.running)
        pref_port = int(self.config.get("obs_port", 5055) or 5055)
        port = int(self.obs_server.port if running else pref_port)
        payload = self.build_obs_overlay_payload()
        bg_path = str(self.config.get("obs_bg_path") or "").strip()
        bg_name = os.path.basename(bg_path) if (bg_path and os.path.isfile(bg_path)) else "Integriertes Brawlhalla-Design"
        payload.update({
            "running": running,
            "port": port,
            "preferred_port": pref_port,
            "port_conflict": bool(self.obs_server and self.obs_server.port_conflict),
            "port_conflict_msg": str(getattr(self.obs_server, "port_conflict_msg", "") or ""),
            "url": f"http://127.0.0.1:{port}/obs",
            "weapons_url": f"http://127.0.0.1:{port}/obs?view=weapons",
            "bg_name": bg_name,
            "presets": OBS_OVERLAY_PRESETS
        })
        return payload

    def set_obs_enabled(self, enabled):
        self.config["obs_enabled"] = bool(enabled)
        self.save_config()
        if enabled:
            self.obs_server.start(int(self.config.get("obs_port", 5055) or 5055))
        else:
            self.obs_server.stop()
        return self.get_obs_info()

    def obs_reclaim_port(self):
        """Startet den OBS-Server neu auf dem Wunsch-Port (5055), sobald eine alte Instanz geschlossen wurde."""
        self.obs_server.stop()
        if self.config.get("obs_enabled", True):
            self.obs_server.start(int(self.config.get("obs_port", 5055) or 5055))
        return self.get_obs_info()

    def obs_reset_session(self):
        reset_ts = time.time()
        with self.state_lock:
            base_ids = {}
            base_cnts = {}
            base_elo = {}
            for pname, pdata in self.state.get("profiles", {}).items():
                if not isinstance(pdata, dict):
                    continue
                matches_all = pdata.get("matches", [])
                ids_list = []
                for idx_m, m in enumerate(matches_all):
                    if not isinstance(m, dict):
                        continue
                    mid = str(m.get("id") or "").strip()
                    if not mid:
                        mid = f"leg_{int(reset_ts)}_{idx_m}"
                        m["id"] = mid
                    ids_list.append(mid)
                base_ids[pname] = ids_list
                base_cnts[pname] = len(matches_all)
                base_elo[pname] = int(pdata.get("current_elo") or 0)
            self.state["obs_session"] = {
                "initialized": True,
                "started_at": reset_ts,
                "baseline_by_profile": base_ids,
                "baseline_count_by_profile": base_cnts,
                "baseline_elo_by_profile": base_elo,
                "manual_offsets_by_profile": {}
            }
            self.save_state()
        if self.active_profile:
            prof_snap = self.active_profile
            def _refresh_reset_baseline(p_name=prof_snap, r_ts=reset_ts):
                res = self.sync_profile_elo_v1(profile_name=p_name, force_refresh=True, silent=True)
                if res.get("ok"):
                    new_r = int((res.get("data") or {}).get("rating") or 0)
                    if new_r > 0:
                        counts = self._compute_obs_session_counts()
                        if counts.get("profile") == p_name and counts.get("auto_wins", 0) == 0 and counts.get("auto_losses", 0) == 0:
                            with self.state_lock:
                                sess = self._ensure_obs_session_initialized()
                                if sess.get("started_at") == r_ts:
                                    sess.setdefault("baseline_elo_by_profile", {})[p_name] = new_r
                                    self.save_state()
                            self.push_state_to_ui()
            threading.Thread(target=_refresh_reset_baseline, daemon=True).start()
        return self.get_obs_info()

    def obs_adjust_manual(self, field, delta):
        try:
            d = int(delta)
        except Exception:
            d = 0
        if d == 0:
            return self.get_obs_info()
        counts = self._compute_obs_session_counts()
        with self.state_lock:
            sess = self._ensure_obs_session_initialized()
            prof_key = self.active_profile or "__default__"
            p_off = sess.setdefault("manual_offsets_by_profile", {}).setdefault(prof_key, {"w": 0, "l": 0, "elo": 0})
            if field == "wins":
                cur_eff = counts["wins"]
                new_eff = max(0, cur_eff + d)
                p_off["w"] = new_eff - counts["auto_wins"]
            elif field == "losses":
                cur_eff = counts["losses"]
                new_eff = max(0, cur_eff + d)
                p_off["l"] = new_eff - counts["auto_losses"]
            elif field == "elo":
                p_off["elo"] = int(p_off.get("elo", 0) or 0) + d
            self.save_state()
        return self.get_obs_info()

    def obs_update_setting(self, key, value):
        allowed_int = {
            "obs_bg_dim": (0, 90),
            "obs_bg_blur": (0, 18),
            "obs_card_opacity": (35, 100),
            "obs_glow_strength": (0, 100),
            "obs_rotate_seconds": (4, 30)
        }
        if key in allowed_int:
            lo, hi = allowed_int[key]
            try:
                self.config[key] = max(lo, min(hi, int(round(float(value)))))
            except Exception:
                pass
        elif key in ("obs_show_elo", "obs_animate"):
            self.config[key] = bool(value)
        elif key == "obs_preset" and str(value) in OBS_OVERLAY_PRESETS:
            self.config[key] = str(value)
        elif key == "obs_mode_filter" and str(value) in ("ranked_unranked", "ranked", "unranked", "all"):
            self.config[key] = str(value)
        elif key == "obs_weapon_mode" and str(value) in ("rotate", "line", "off"):
            self.config[key] = str(value)
        self.save_config()
        return self.get_obs_info()

    def obs_choose_bg_image(self):
        if not self.window or not HAS_WEBVIEW:
            return self.get_obs_info()
        try:
            files = self.window.create_file_dialog(
                webview.OPEN_DIALOG,
                file_types=("Bilder (*.png;*.jpg;*.jpeg;*.webp)", "Alle Dateien (*.*)")
            )
            if files and len(files) > 0:
                self.config["obs_bg_path"] = files[0]
                self._obs_bg_cache = (None, None, b"", "image/jpeg")
                self.save_config()
        except Exception:
            pass
        return self.get_obs_info()

    def obs_clear_bg_image(self):
        self.config["obs_bg_path"] = ""
        self._obs_bg_cache = (None, None, b"", "image/jpeg")
        self.save_config()
        return self.get_obs_info()

    def export_mappings_json(self):
        os.makedirs(EXPORTS_DIR, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_p = os.path.join(EXPORTS_DIR, f"mappings_backup_{ts}.json")
        payload = {
            "skins": load_skin_mappings(),
            "colors": {k: [v[0], v[1]] for k, v in load_color_mappings().items()},
            "stances": load_stance_mappings()
        }
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        return {"message": f"Mappings gespeichert: exports/{os.path.basename(out_p)}"}

    def import_mappings_from_file(self, filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            return {"message": "Ungültiges JSON-Format."}
        cnt_s = cnt_c = cnt_st = 0
        if any(k in loaded for k in ("skins", "colors", "stances")):
            for k, v in (loaded.get("skins") or {}).items():
                if str(k).isdigit() and isinstance(v, str) and v.strip():
                    save_skin_mapping(int(k), v.strip())
                    cnt_s += 1
            for k, v in (loaded.get("colors") or {}).items():
                if str(k).isdigit():
                    if isinstance(v, (list, tuple)) and len(v) >= 2:
                        save_color_mapping(int(k), str(v[0]), str(v[1]))
                        cnt_c += 1
                    elif isinstance(v, dict) and v.get("name"):
                        save_color_mapping(int(k), str(v["name"]), str(v.get("hex", "#38bdf8")))
                        cnt_c += 1
                    elif isinstance(v, str) and v.strip():
                        save_color_mapping(int(k), v.strip(), "#38bdf8")
                        cnt_c += 1
            for hid, smap in (loaded.get("stances") or {}).items():
                if str(hid).isdigit() and isinstance(smap, dict):
                    for sid, lbl in smap.items():
                        if str(sid).isdigit() and isinstance(lbl, str) and lbl.strip():
                            save_stance_mapping(int(hid), int(sid), lbl.strip())
                            cnt_st += 1
        else:
            for k, v in loaded.items():
                if not str(k).isdigit():
                    continue
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    save_color_mapping(int(k), str(v[0]), str(v[1]))
                    cnt_c += 1
                elif isinstance(v, dict) and v.get("name"):
                    save_color_mapping(int(k), str(v["name"]), str(v.get("hex", "#38bdf8")))
                    cnt_c += 1
                elif isinstance(v, str) and v.strip():
                    save_skin_mapping(int(k), v.strip())
                    cnt_s += 1
        return {"message": f"Importiert: {cnt_s} Skins, {cnt_c} Farben, {cnt_st} Stances"}

    def import_mappings_dialog(self):
        if not self.window or not HAS_WEBVIEW:
            return {"message": "Dialog nicht verfügbar."}
        try:
            files = self.window.create_file_dialog(webview.OPEN_DIALOG, file_types=("JSON files (*.json)",))
            if files and len(files) > 0:
                return self.import_mappings_from_file(files[0])
        except Exception as ex:
            return {"message": f"Import-Fehler: {ex}"}
        return {"message": "Abgebrochen."}

    def export_data(self, fmt):
        if not self.active_profile:
            return {"message": "Kein aktives Profil ausgewählt."}
        with self.state_lock:
            pdata = self.get_profile_data(self.active_profile)
            matches = list(pdata.get("matches", []))
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_p = sanitize_filename(self.active_profile)
        os.makedirs(EXPORTS_DIR, exist_ok=True)
        if fmt == "csv":
            out_p = os.path.join(EXPORTS_DIR, f"export_{safe_p}_{ts}.csv")
            with open(out_p, "w", newline="", encoding="utf-8") as cf:
                w = csv.writer(cf, delimiter=";")
                w.writerow(["Datum", "Uhrzeit", "Modus", "Ergebnis", "Grund", "Gegner", "Karte"])
                for m in matches:
                    w.writerow([m.get("date"), m.get("time"), m.get("mode"), m.get("outcome"), m.get("reason"), m.get("opponent"), m.get("map_name")])
            return {"message": f"CSV gespeichert: exports/{os.path.basename(out_p)}"}
        else:
            out_p = os.path.join(EXPORTS_DIR, f"backup_{safe_p}_{ts}.json")
            with open(out_p, "w", encoding="utf-8") as jf:
                json.dump(pdata, jf, indent=2, ensure_ascii=False)
            return {"message": f"JSON gespeichert: exports/{os.path.basename(out_p)}"}

    def import_json_from_file(self, filepath):
        """Importiert ein JSON-Profil-Backup dedupliziert und aktualisiert alle daily_*-Zähler sauber."""
        if not self.active_profile:
            return 0
        with open(filepath, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            return 0
        src_matches = loaded.get("matches")
        if not isinstance(src_matches, list):
            profs = loaded.get("profiles")
            if isinstance(profs, dict) and self.active_profile in profs and isinstance(profs[self.active_profile], dict):
                src_matches = profs[self.active_profile].get("matches", [])
            else:
                return 0
        added = 0
        with self.state_lock:
            p = self.get_profile_data(self.active_profile)
            existing_ids = {str(m.get("id") or "") for m in p.get("matches", []) if isinstance(m, dict) and m.get("id")}
            for m in src_matches:
                if not isinstance(m, dict):
                    continue
                mid = str(m.get("id") or "").strip()
                if mid and mid in existing_ids:
                    continue
                if not mid:
                    mid = f"impjson_{time.time_ns()}_{added}"
                    m = dict(m, id=mid)
                existing_ids.add(mid)
                p.setdefault("matches", []).append(m)
                added += 1
                d_str = str(m.get("date") or "").strip()
                out = m.get("outcome")
                is_w = (out == "WIN" or m.get("is_win") is True)
                is_l = (out == "LOSS" or m.get("is_win") is False)
                if d_str and (is_w or is_l):
                    dkey = mode_to_daily_key(m.get("mode", "Unranked"))
                    dmap = p.setdefault(dkey, {}).setdefault(d_str, {"wins": 0, "losses": 0})
                    if is_w:
                        dmap["wins"] = int(dmap.get("wins", 0)) + 1
                    else:
                        dmap["losses"] = int(dmap.get("losses", 0)) + 1
            if added > 0:
                self.save_state()
        if added > 0:
            self.reload_from_disk()
        return added

    def import_json_dialog(self):
        if not self.window or not HAS_WEBVIEW:
            return self.build_ui_state_payload()
        try:
            files = self.window.create_file_dialog(webview.OPEN_DIALOG, file_types=("JSON files (*.json)",))
            if files and len(files) > 0:
                added = self.import_json_from_file(files[0])
                self.set_status(f"JSON-Import: {added} neue Match(es) geladen", "#4ade80" if added > 0 else "#38bdf8")
        except Exception as ex:
            _log_error("import_json_dialog", ex)
        return self.build_ui_state_payload()

    def import_txt_dialog(self):
        if not self.window or not HAS_WEBVIEW:
            return self.build_ui_state_payload()
        try:
            files = self.window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Text files (*.txt)",))
            if files and len(files) > 0 and self.active_profile:
                today = datetime.now().strftime("%Y-%m-%d")
                now_t = datetime.now().strftime("%H:%M:%S")
                with open(files[0], "r", encoding="utf-8", errors="ignore") as tf:
                    lines = [ln.strip() for ln in tf if ln.strip()]
                parsed_rows = []
                for ln in lines:
                    up = ln.upper()
                    if "WIN" in up:
                        parsed_rows.append((True, ln[:32]))
                    elif "LOSS" in up:
                        parsed_rows.append((False, ln[:32]))
                if parsed_rows:
                    mode_now = self.active_mode if self.active_mode in ("Unranked", "Ranked", "Custom") else "Unranked"
                    dkey = mode_to_daily_key(mode_now)
                    with self.state_lock:
                        p = self.get_profile_data(self.active_profile)
                        dmap = p.setdefault(dkey, {}).setdefault(today, {"wins": 0, "losses": 0})
                        for idx_t, (is_w, opp_txt) in enumerate(parsed_rows):
                            if is_w:
                                dmap["wins"] = int(dmap.get("wins", 0)) + 1
                            else:
                                dmap["losses"] = int(dmap.get("losses", 0)) + 1
                            p.setdefault("matches", []).append({
                                "id": f"txt_{time.time_ns()}_{idx_t}",
                                "date": today,
                                "time": now_t,
                                "mode": mode_now,
                                "outcome": "WIN" if is_w else "LOSS",
                                "is_win": is_w,
                                "reason": "TXT-Import",
                                "opponent": opp_txt
                            })
                        self.save_state()
                    self.reload_from_disk()
        except Exception as ex:
            _log_error("import_txt_dialog", ex)
        return self.build_ui_state_payload()

    def sync_profile_elo_v1(self, profile_name=None, attach_match_id=None, force_refresh=True, silent=False):
        prof = profile_name or self.active_profile
        if not prof:
            return {"ok": False, "kind": "invalid", "message": "Kein Profil aktiv.", "changed": False}
        with self.state_lock:
            p = self.get_profile_data(prof)
            bid = str(p.get("brawlhalla_id") or "").strip()
            had_elo = int(p.get("current_elo") or 0) > 0
        if not bid:
            return {"ok": False, "kind": "invalid", "message": "Bitte zuerst deine Brawlhalla ID eintragen.", "changed": False}

        info, err, kind = _fetch_brawlhalla_v1_ranked_1v1_detailed(
            bid, retry_on_404=False, force_refresh=bool(force_refresh), retries=2
        )
        # Falls v1 HTTP 404 meldet (z. B. fehlender v1-Eintrag), einmalig Corehalla-Fallback nutzen
        if kind == "unranked" and info and int(info.get("http_status") or 0) == 404 and (not silent or had_elo):
            ch_prof, _, ch_kind = fetch_corehalla_player_fallback(bid, force_refresh=bool(force_refresh))
            if ch_kind == "ok" and ch_prof:
                rk_ch = ch_prof.get("ranked") or {}
                if int(rk_ch.get("rating") or 0) > 0:
                    info = {
                        "brawlhalla_id": bid,
                        "name": ch_prof.get("name", ""),
                        "rating": int(rk_ch.get("rating") or 0),
                        "peak_rating": int(rk_ch.get("peak_rating") or rk_ch.get("rating") or 0),
                        "tier": str(rk_ch.get("tier") or "").strip(),
                        "region": str(rk_ch.get("region") or "").strip(),
                        "global_rank": int(rk_ch.get("global_rank") or 0),
                        "region_rank": int(rk_ch.get("region_rank") or 0),
                        "games": int(rk_ch.get("games") or 0),
                        "wins": int(rk_ch.get("wins") or 0),
                    }
                    err = None
                    kind = "ok"

        if kind != "ok" or not info:
            return {"ok": False, "kind": kind, "message": err or "Abruf fehlgeschlagen.", "changed": False}

        changed = False
        elo_changed = False
        with self.state_lock:
            p = self.get_profile_data(prof)
            old_rating = int(p.get("current_elo") or 0)
            old_peak = int(p.get("peak_elo") or 0)
            old_tier = str(p.get("rank_tier") or "")
            old_games = int(p.get("ranked_games") or 0)

            rating = int(info.get("rating") or 0)
            peak = int(info.get("peak_rating") or rating)
            tier = str(info.get("tier") or "").strip()
            games = int(info.get("games") or 0)
            wins = int(info.get("wins") or 0)

            if rating > 0 and (rating != old_rating or peak > old_peak or (tier and tier != old_tier)):
                self._record_elo_point(p, rating, peak_val=peak, tier_str=tier, source="api_v1")
                changed = True
                if rating != old_rating:
                    elo_changed = True
            if games > 0 and games != old_games:
                p["ranked_games"] = games
                p["ranked_wins"] = wins
                changed = True
            if info.get("region") and p.get("rank_region") != info["region"]:
                p["rank_region"] = info["region"]
                changed = True
            if info.get("global_rank") and p.get("global_rank") != info["global_rank"]:
                p["global_rank"] = info["global_rank"]
                changed = True
            if info.get("region_rank") and p.get("region_rank") != info["region_rank"]:
                p["region_rank"] = info["region_rank"]
                changed = True
            if attach_match_id and rating > 0:
                for m in reversed(p.get("matches", [])):
                    if m.get("id") == attach_match_id:
                        if m.get("elo") != rating:
                            m["elo"] = rating
                            changed = True
                        break
            if changed:
                self.save_state()

        if elo_changed:
            _invalidate_cached_player(bid)

        reg_txt = f" | {info['region']}" if info.get("region") else ""
        msg = f"✅ {info['rating']} Elo ({info['tier']}) | Peak: {info['peak_rating']}{reg_txt}"
        if not silent or elo_changed:
            self.set_status(f"Elo aktualisiert: {info['rating']} ({info['tier']})", "#facc15")
        return {"ok": True, "kind": "ok", "message": msg, "data": info, "changed": changed, "elo_changed": elo_changed}

    def _schedule_post_match_elo_sync(self, prof, match_id, old_elo, old_games, delays=(3.5, 5.0, 7.5, 10.0, 14.0, 20.0)):
        """
        Gestaffelter Live-Elo-Abruf nach einem Ranked-Match (umgeht 20s-RAM-Cache & respektiert 429-Cooldowns).
        Stoppt sofort, sobald Elo oder Matchzahl aktualisiert ist.
        """
        with self._elo_sync_lock:
            seq = self._elo_sync_seq.get(prof, 0) + 1
            self._elo_sync_seq[prof] = seq
            self._elo_sync_active.add(prof)

        def _sleep_interruptible(total_s):
            slept = 0.0
            step = min(0.25, max(0.05, total_s))
            while slept < total_s:
                if self.is_closing:
                    return False
                with self._elo_sync_lock:
                    if self._elo_sync_seq.get(prof) != seq:
                        return False
                dt = min(step, total_s - slept)
                time.sleep(dt)
                slept += dt
            return True

        def _worker():
            try:
                for wait_s in delays:
                    if not _sleep_interruptible(wait_s):
                        return

                    res = self.sync_profile_elo_v1(
                        profile_name=prof,
                        attach_match_id=match_id,
                        force_refresh=True,
                        silent=True
                    )
                    if res.get("kind") == "rate_limit":
                        extra_cool = max(4.0, _BH_API_CLIENT.cooldown_remaining() + 1.0)
                        if not _sleep_interruptible(extra_cool):
                            return
                        continue
                    if res.get("ok"):
                        data = res.get("data") or {}
                        new_elo = int(data.get("rating") or 0)
                        new_games = int(data.get("games") or 0)
                        if res.get("changed"):
                            self.push_state_to_ui()
                        elo_updated = (old_elo > 0 and new_elo > 0 and new_elo != old_elo) or (old_elo == 0 and new_elo > 0)
                        games_updated = (old_games > 0 and new_games > old_games)
                        if elo_updated or games_updated:
                            return
            finally:
                with self._elo_sync_lock:
                    if self._elo_sync_seq.get(prof) == seq:
                        self._elo_sync_active.discard(prof)

        threading.Thread(target=_worker, daemon=True).start()

    def _maybe_run_obs_elo_watchdog(self):
        """
        Hintergrund-Absicherung (alle 20s), NUR solange OBS das Overlay aktiv abruft
        und kein API-Rate-Limit-Cooldown aktiv ist.
        """
        if self.is_closing or self._bg_watchdog_inflight:
            return
        if _BH_API_CLIENT.is_rate_limited():
            return
        if not (self.obs_server and self.obs_server.running):
            return
        if not self.config.get("obs_show_elo", True):
            return
        if str(self.config.get("obs_mode_filter") or "ranked_unranked") == "unranked":
            return
        now_m = time.monotonic()
        # Nur aktiv, wenn OBS (oder Vorschau) innerhalb der letzten 18s tatsächlich gepollt hat
        if self._last_obs_poll_ts <= 0 or (now_m - self._last_obs_poll_ts) > 18.0:
            return
        if (now_m - self._last_bg_elo_watchdog_ts) < 20.0:
            return
        prof = self.active_profile
        if not prof:
            return
        with self._elo_sync_lock:
            if prof in self._elo_sync_active:
                return
        with self.state_lock:
            bid = str(self.get_profile_data(prof).get("brawlhalla_id") or "").strip()
        if not bid:
            return

        self._last_bg_elo_watchdog_ts = now_m
        self._bg_watchdog_inflight = True

        def _wd_worker(p_name=prof):
            try:
                res = self.sync_profile_elo_v1(profile_name=p_name, force_refresh=True, silent=True)
                if res.get("ok") and res.get("changed"):
                    self.push_state_to_ui()
            finally:
                self._bg_watchdog_inflight = False

        threading.Thread(target=_wd_worker, daemon=True).start()

    def save_and_sync_api(self, bid, akey=""):
        if not self.active_profile:
            return {"ok": False, "message": "Kein Profil aktiv."}
        raw_bid = str(bid or "").strip()
        clean_bid = extract_brawlhalla_id_from_query(raw_bid) or re.sub(r"\D+", "", raw_bid)
        with self.state_lock:
            p = self.get_profile_data(self.active_profile)
            p["brawlhalla_id"] = clean_bid
            p["api_key"] = str(akey or "").strip()
            if clean_bid:
                p["needs_ranked_id_prompt"] = False
            self.save_state()
        if not clean_bid:
            return {"ok": False, "message": "Brawlhalla ID geleert. Bitte eine gültige Zahlen-ID eingeben."}
        return self.sync_profile_elo_v1(self.active_profile)

    def get_account_stats_payload(self, mode_filter="All"):
        if not self.active_profile:
            return None
        with self.state_lock:
            pdata = dict(self.get_profile_data(self.active_profile))
            all_matches = [dict(m) for m in pdata.get("matches", [])]

        if mode_filter in ("Unranked", "Ranked", "Custom"):
            matches = [m for m in all_matches if m.get("mode", "Unranked") == mode_filter]
        else:
            matches = all_matches

        wins = sum(1 for m in matches if m.get("outcome") == "WIN" or m.get("is_win") is True)
        losses = sum(1 for m in matches if m.get("outcome") == "LOSS" or m.get("is_win") is False)
        total = wins + losses
        winrate = (wins / total * 100.0) if total > 0 else 0.0

        stock_3_0 = stock_2_0 = stock_1_0 = stock_0_3 = 0
        legend_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0})
        map_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0})
        weapon_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0, "kos": 0, "falls": 0, "recent": []})
        pair_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0})
        vs_weapon_stats = defaultdict(lambda: {"games": 0, "wins": 0, "losses": 0})
        unmapped_legends = set()
        durations = []
        opp_quits = 0

        best_win_streak = 0
        cur_win_run = 0
        cur_streak_type = ""
        cur_streak_count = 0

        for m in matches:
            is_w = True if (m.get("outcome") == "WIN" or m.get("is_win") is True) else (
                False if (m.get("outcome") == "LOSS" or m.get("is_win") is False) else None
            )
            if is_w is True:
                cur_win_run += 1
                if cur_win_run > best_win_streak:
                    best_win_streak = cur_win_run
                if cur_streak_type == "WIN":
                    cur_streak_count += 1
                else:
                    cur_streak_type = "WIN"
                    cur_streak_count = 1
            elif is_w is False:
                cur_win_run = 0
                if cur_streak_type == "LOSS":
                    cur_streak_count += 1
                else:
                    cur_streak_type = "LOSS"
                    cur_streak_count = 1

            sm = m.get("stocks_me")
            so = m.get("stocks_opp")
            if sm is not None and so is not None:
                try:
                    smi, soi = int(sm), int(so)
                    if smi == 3 and soi == 0:
                        stock_3_0 += 1
                    elif smi == 2 and soi == 0:
                        stock_2_0 += 1
                    elif smi == 1 and soi == 0:
                        stock_1_0 += 1
                    elif smi == 0 and soi == 3:
                        stock_0_3 += 1
                except Exception:
                    pass

            my_meta = m.get("my_meta") or {}
            hid = my_meta.get("hero_id")
            lg_name = get_legend_name(hid) if hid else (my_meta.get("legend") or "")
            if lg_name and lg_name != "Unbekannt":
                legend_stats[lg_name]["games"] += 1
                if is_w is True:
                    legend_stats[lg_name]["wins"] += 1
                elif is_w is False:
                    legend_stats[lg_name]["losses"] += 1

                # Waffen: Ein Match zählt für beide Waffen der gespielten Legende
                # (das Replay verrät nicht, welche Waffe wie lange in der Hand war).
                w_pair = get_legend_weapons(hid, lg_name)
                if w_pair:
                    my_kos = sum(1 for ev in (m.get("ko_events") or []) if ev.get("victim") == "opp")
                    my_falls = sum(1 for ev in (m.get("ko_events") or []) if ev.get("victim") == "me")
                    for wname in w_pair:
                        ws = weapon_stats[wname]
                        ws["games"] += 1
                        ws["kos"] += my_kos
                        ws["falls"] += my_falls
                        if is_w is True:
                            ws["wins"] += 1
                        elif is_w is False:
                            ws["losses"] += 1
                        if is_w is not None:
                            ws["recent"].append(1 if is_w else 0)
                    pair_key = " + ".join(w_pair)
                    pair_stats[pair_key]["games"] += 1
                    if is_w is True:
                        pair_stats[pair_key]["wins"] += 1
                    elif is_w is False:
                        pair_stats[pair_key]["losses"] += 1
                else:
                    unmapped_legends.add(lg_name)

            opp_meta_m = m.get("opp_meta") or {}
            opp_hid = opp_meta_m.get("hero_id")
            opp_pair = get_legend_weapons(opp_hid, opp_meta_m.get("legend") or "") if (opp_hid or opp_meta_m.get("legend")) else None
            if opp_pair:
                for wname in set(opp_pair):
                    vs = vs_weapon_stats[wname]
                    vs["games"] += 1
                    if is_w is True:
                        vs["wins"] += 1
                    elif is_w is False:
                        vs["losses"] += 1

            m_name = (m.get("map_name") or "").strip()
            if m_name and m_name != "Unbekannte Map":
                map_stats[m_name]["games"] += 1
                if is_w is True:
                    map_stats[m_name]["wins"] += 1
                elif is_w is False:
                    map_stats[m_name]["losses"] += 1

            dur = m.get("duration_sec")
            if dur and int(dur) > 0:
                durations.append(int(dur))

            if m.get("reason") == "Gegner Quit":
                opp_quits += 1

        top_legends = sorted(
            [
                {
                    "name": k,
                    "games": v["games"],
                    "wins": v["wins"],
                    "losses": v["losses"],
                    "winrate": (v["wins"] / max(1, v["wins"] + v["losses"])) * 100.0
                }
                for k, v in legend_stats.items()
            ],
            key=lambda x: (-x["games"], -x["winrate"])
        )[:4]

        top_maps = sorted(
            [
                {
                    "name": k,
                    "games": v["games"],
                    "wins": v["wins"],
                    "losses": v["losses"],
                    "winrate": (v["wins"] / max(1, v["wins"] + v["losses"])) * 100.0
                }
                for k, v in map_stats.items()
            ],
            key=lambda x: (-x["winrate"], -x["games"])
        )[:5]

        avg_dur = int(round(sum(durations) / len(durations))) if durations else 0

        weapons_payload = self._build_weapon_payload(pdata, weapon_stats, pair_stats, vs_weapon_stats, unmapped_legends)

        return {
            "profile": self.active_profile,
            "mode_filter": mode_filter,
            "total_matches": total,
            "wins": wins,
            "losses": losses,
            "netto": wins - losses,
            "winrate": winrate,
            "stock_3_0": stock_3_0,
            "stock_2_0": stock_2_0,
            "stock_1_0": stock_1_0,
            "stock_0_3": stock_0_3,
            "top_legends": top_legends,
            "top_maps": top_maps,
            "best_win_streak": best_win_streak,
            "current_streak_type": cur_streak_type,
            "current_streak_count": cur_streak_count,
            "avg_duration_sec": avg_dur,
            "opp_quits": opp_quits,
            "weapons": weapons_payload
        }

    def _build_weapon_payload(self, pdata, weapon_stats, pair_stats, vs_weapon_stats, unmapped_legends):
        """Fügt lokale Replay-Werte (Winrate) und API-Werte (Haltezeit, Schaden, KOs) pro Waffe zusammen."""
        def _wr(w, l):
            return (w / (w + l) * 100.0) if (w + l) > 0 else 0.0

        def _smoothed(w, l):
            # Gegen Zufall bei wenigen Spielen: 5 virtuelle Siege + 5 virtuelle Niederlagen
            return (w + 5.0) / (w + l + 10.0) * 100.0

        api_rows, api_meta, api_cached_at = {}, {}, 0
        bid = str(pdata.get("brawlhalla_id") or "").strip()
        if bid:
            entry, _fresh = _get_cached_player(bid)
            prof = (entry or {}).get("profile") if isinstance(entry, dict) else None
            if isinstance(prof, dict):
                api_rows = {r["name"]: r for r in (prof.get("weapons") or []) if isinstance(r, dict) and r.get("name")}
                api_meta = prof.get("weapons_meta") or {}
                api_cached_at = float(entry.get("cached_at") or prof.get("cached_at") or 0)

        trend = self._weapon_trend_from_snapshots(pdata)

        names = set(weapon_stats.keys()) | set(api_rows.keys())
        rows = []
        for wname in names:
            ls = weapon_stats.get(wname) or {"games": 0, "wins": 0, "losses": 0, "kos": 0, "falls": 0, "recent": []}
            ar = api_rows.get(wname) or {}
            recent = ls["recent"][-20:]
            rows.append({
                "name": wname,
                "games": ls["games"],
                "wins": ls["wins"],
                "losses": ls["losses"],
                "winrate": round(_wr(ls["wins"], ls["losses"]), 1),
                "winrate_smoothed": round(_smoothed(ls["wins"], ls["losses"]), 1),
                "recent_games": len(recent),
                "recent_winrate": round(sum(recent) / len(recent) * 100.0, 1) if recent else 0.0,
                "kos_per_game": round(ls["kos"] / ls["games"], 2) if ls["games"] else 0.0,
                "falls_per_game": round(ls["falls"] / ls["games"], 2) if ls["games"] else 0.0,
                "api": bool(ar),
                "time_held_sec": int(ar.get("time_held_sec") or 0),
                "time_share": float(ar.get("time_share") or 0.0),
                "damage": int(ar.get("damage") or 0),
                "kos": int(ar.get("kos") or 0),
                "dmg_per_min": float(ar.get("dmg_per_min") or 0.0),
                "kos_per_hour": float(ar.get("kos_per_hour") or 0.0),
                "top_legends": ar.get("top_legends") or [],
                "trend_time_sec": int((trend.get(wname) or {}).get("time_sec") or 0),
                "trend_damage": int((trend.get(wname) or {}).get("damage") or 0),
            })
        has_api = any(r["api"] for r in rows)
        rows.sort(key=lambda r: (-(r["time_held_sec"] if has_api else 0), -r["games"], -r["winrate"]))

        local_games_total = sum(r["games"] for r in rows) or 0
        for r in rows:
            r["pick_share"] = round(r["games"] / local_games_total * 100.0, 1) if local_games_total else 0.0

        highlights = {}
        if rows:
            most = max(rows, key=lambda r: (r["time_held_sec"], r["games"])) if has_api else max(rows, key=lambda r: (r["games"], r["winrate"]))
            highlights["most_played"] = most["name"]
            elig = [r for r in rows if (r["wins"] + r["losses"]) >= 5]
            if elig:
                highlights["best_winrate"] = max(elig, key=lambda r: r["winrate_smoothed"])["name"]
            dmg_elig = [r for r in rows if r["time_held_sec"] >= 600]
            if dmg_elig:
                highlights["most_dangerous"] = max(dmg_elig, key=lambda r: r["dmg_per_min"])["name"]

        pairs = sorted(
            [{"name": k, "games": v["games"], "wins": v["wins"], "losses": v["losses"],
              "winrate": round(_wr(v["wins"], v["losses"]), 1)} for k, v in pair_stats.items()],
            key=lambda x: (-x["games"], -x["winrate"])
        )[:8]
        vs = sorted(
            [{"name": k, "games": v["games"], "wins": v["wins"], "losses": v["losses"],
              "winrate": round(_wr(v["wins"], v["losses"]), 1)} for k, v in vs_weapon_stats.items() if v["games"] > 0],
            key=lambda x: (x["winrate"], -x["games"])
        )
        return {
            "rows": rows,
            "pairs": pairs,
            "vs": vs,
            "highlights": highlights,
            "has_api": has_api,
            "api_cached_at": api_cached_at,
            "api_has_fields": bool(api_meta.get("has_weapon_fields")) if api_meta else None,
            "api_extras": api_meta.get("extras") or [] if api_meta else [],
            "unmapped_legends": sorted(set(unmapped_legends) | set(api_meta.get("unmapped_legends") or [])),
            "brawlhalla_id": bid,
            "trend_days": trend.get("__days__", 0) if trend else 0,
        }

    def _weapon_trend_from_snapshots(self, pdata):
        """Vergleicht den neuesten API-Schnappschuss mit einem ca. 7 Tage alten -> Zuwachs pro Waffe."""
        snaps = pdata.get("weapon_snapshots") or []
        if len(snaps) < 2:
            return {}
        newest = snaps[-1]
        target_ts = float(newest.get("ts") or 0) - 7 * 86400
        base = None
        for s in snaps[:-1]:
            if float(s.get("ts") or 0) <= target_ts:
                base = s
        if base is None:
            base = snaps[0]
        days = max(0.0, (float(newest.get("ts") or 0) - float(base.get("ts") or 0)) / 86400.0)
        if days < 0.5:
            return {}
        out = {"__days__": round(days, 1)}
        base_w = base.get("w") or {}
        for wname, vals in (newest.get("w") or {}).items():
            b = base_w.get(wname) or [0, 0, 0]
            out[wname] = {"time_sec": max(0, int(vals[0]) - int(b[0])), "damage": max(0, int(vals[1]) - int(b[1]))}
        return out

    def _record_weapon_snapshot(self, bid, profile):
        """Speichert nach jedem erfolgreichen API-Abruf des eigenen Profils einen kompakten Waffen-Schnappschuss."""
        weapons = (profile or {}).get("weapons") or []
        if not bid or not weapons or (profile or {}).get("from_cache"):
            return
        snap_w = {w["name"]: [int(w.get("time_held_sec") or 0), int(w.get("damage") or 0), int(w.get("kos") or 0)]
                  for w in weapons if w.get("name")}
        with self.state_lock:
            changed = False
            for _pname, pdata in (self.state.get("profiles") or {}).items():
                if str(pdata.get("brawlhalla_id") or "").strip() != str(bid):
                    continue
                snaps = pdata.setdefault("weapon_snapshots", [])
                if snaps and snaps[-1].get("w") == snap_w:
                    continue
                if snaps and (time.time() - float(snaps[-1].get("ts") or 0)) < 3 * 3600:
                    snaps[-1] = {"ts": time.time(), "w": snap_w}
                else:
                    snaps.append({"ts": time.time(), "w": snap_w})
                del snaps[:-60]
                changed = True
            if changed:
                self.save_state()

    def get_match_detail_payload(self, match_id):
        if not self.active_profile:
            return None
        with self.state_lock:
            p = self.get_profile_data(self.active_profile)
            target = None
            for m in p.get("matches", []):
                if m.get("id") == match_id:
                    target = dict(m)
                    break
        if not target:
            return None

        needs_replay_enrich = (
            not (target.get("my_meta") or {}).get("hero_id")
            or not (target.get("opp_meta") or {}).get("acc_id")
            or not (target.get("my_meta") or {}).get("acc_id")
        )
        if needs_replay_enrich:
            rfn = target.get("replay", "")
            fp = self._find_replay_file(rfn)
            if fp and os.path.exists(fp):
                with self.state_lock:
                    known = list(self.state.get("profiles", {}).keys())
                info, err = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=target.get("profile", self.active_profile))
                if not err and info and not info.get("ignored"):
                    target["map_name"] = info.get("map_name", target.get("map_name", ""))
                    target["my_meta"] = info.get("my_meta", {})
                    target["opp_meta"] = info.get("opp_meta", {})
                    if target.get("stocks_me") is None:
                        target["stocks_me"] = info.get("stocks_me")
                        target["stocks_opp"] = info.get("stocks_opp")
                    if not target.get("duration_sec"):
                        target["duration_sec"] = info.get("duration_sec", 0)
                    if not target.get("ko_events"):
                        target["ko_events"] = info.get("ko_events", [])
                    with self.state_lock:
                        my_aid = (target.get("my_meta") or {}).get("acc_id")
                        if my_aid and int(my_aid) >= 1000 and not p.get("brawlhalla_id"):
                            p["brawlhalla_id"] = str(int(my_aid))
                        for m in p.get("matches", []):
                            if m.get("id") == match_id:
                                m.update(target)
                        self.save_state()

        for side_key in ("my_meta", "opp_meta"):
            meta = dict(target.get(side_key) or {})
            hid = meta.get("hero_id")
            cid = meta.get("costume_id")
            sid = meta.get("stance_id")
            if hid:
                meta["legend"] = get_legend_name(hid)
            if cid is not None:
                meta["skin"] = get_skin_name(cid, hid)
            if sid is not None:
                meta["stance"] = get_stance_name(hid, sid)
                meta["stance_exact"] = bool(hid and get_stance_info(hid, sid))
            col_id = meta.get("color_id")
            if col_id is not None:
                c_name, c_hex = get_color_info(col_id)
                meta["color"] = c_name
                meta["color_hex"] = c_hex
            img_path = get_local_cached_skin_image_path(meta.get("legend", ""), meta.get("skin", ""))
            if img_path and os.path.exists(img_path):
                try:
                    with open(img_path, "rb") as imf:
                        b64 = base64.b64encode(imf.read()).decode("ascii")
                    meta["image_data_uri"] = f"data:image/png;base64,{b64}"
                except Exception:
                    meta["image_data_uri"] = ""
            else:
                meta["image_data_uri"] = ""
                lg_q, sk_q, skey_q, mid_q = meta.get("legend", ""), meta.get("skin", ""), side_key, match_id
                def _bg_fetch_skin(lg=lg_q, sk=sk_q, skey=skey_q, mid=mid_q):
                    fetched = get_cached_skin_image_path(lg, sk)
                    if fetched and os.path.exists(fetched) and self.ui_ready and not self.is_closing and self.window and HAS_WEBVIEW:
                        try:
                            with open(fetched, "rb") as imf:
                                b64_f = base64.b64encode(imf.read()).decode("ascii")
                            uri_f = f"data:image/png;base64,{b64_f}"
                            self.window.evaluate_js(
                                f"if (typeof updateDetailSkinImage === 'function') updateDetailSkinImage({json.dumps(mid)}, {json.dumps(skey)}, {json.dumps(uri_f)});"
                            )
                        except Exception:
                            pass
                threading.Thread(target=_bg_fetch_skin, daemon=True).start()
            target[side_key] = meta

        # Eigene Ranked-1v1-Elo als Vergleichs-Bei-Info (für Unranked & Ranked)
        with self.state_lock:
            p_cur = self.get_profile_data(self.active_profile)
            my_cur_elo = int(target.get("elo") or p_cur.get("current_elo") or 0)
            my_peak_elo = int(p_cur.get("peak_elo") or my_cur_elo)
            my_tier = str(p_cur.get("rank_tier") or (elo_to_detailed_rank_tier(my_cur_elo) if my_cur_elo > 0 else "")).strip()
            pref_region = str(p_cur.get("rank_region") or "EU").strip().upper()
        target["my_elo_info"] = {
            "rating": my_cur_elo,
            "peak_rating": my_peak_elo,
            "tier": my_tier
        }

        # Gegner-Elo als Bei-Info (sofort aus Cache/Match oder asynchron im Hintergrund)
        existing_opp_elo = target.get("opp_elo_info")
        opp_name_val = (target.get("opponent") or "").strip()
        opp_acc_id = (target.get("opp_meta") or {}).get("acc_id")
        can_reuse_existing = False
        if existing_opp_elo and isinstance(existing_opp_elo, dict):
            if existing_opp_elo.get("status") == "found":
                can_reuse_existing = True
            elif (
                existing_opp_elo.get("status") == "unranked"
                and existing_opp_elo.get("confirmed")
                and (time.time() - float(existing_opp_elo.get("checked_at") or 0)) < _OPP_ELO_CACHE_TTL
            ):
                can_reuse_existing = True
        if can_reuse_existing:
            target["opp_elo_info"] = existing_opp_elo
        elif (opp_acc_id and int(opp_acc_id) >= 1000) or (opp_name_val and opp_name_val.lower() != "gegner"):
            target["opp_elo_info"] = {"status": "loading", "brawlhalla_id": str(int(opp_acc_id)) if (opp_acc_id and str(opp_acc_id).isdigit() and int(opp_acc_id) >= 1000) else ""}
            prof_snap = self.active_profile
            def _bg_fetch_opp_elo(mid=match_id, prof=prof_snap, oname=opp_name_val, aid=opp_acc_id, reg=pref_region):
                info = lookup_opponent_elo_v1(oname, acc_id=aid, preferred_region=reg, force_refresh=False)
                if info.get("status") == "found" or (info.get("status") == "unranked" and info.get("confirmed")):
                    with self.state_lock:
                        p_obj = self.get_profile_data(prof)
                        for m in p_obj.get("matches", []):
                            if m.get("id") == mid:
                                m["opp_elo_info"] = info
                                break
                        self.save_state()
                if self.ui_ready and not self.is_closing and self.window and HAS_WEBVIEW:
                    try:
                        self.window.evaluate_js(
                            f"if (typeof updateDetailOpponentElo === 'function') updateDetailOpponentElo({json.dumps(mid)}, {json.dumps(info, ensure_ascii=False)});"
                        )
                    except Exception:
                        pass
            threading.Thread(target=_bg_fetch_opp_elo, daemon=True).start()
        else:
            target["opp_elo_info"] = {"status": "unranked", "message": "Unranked"}

        return target

    def refresh_opponent_elo(self, match_id):
        if not self.active_profile:
            return {"status": "unranked", "message": "Kein Profil aktiv"}
        with self.state_lock:
            p = self.get_profile_data(self.active_profile)
            pref_region = str(p.get("rank_region") or "EU").strip().upper()
            target = None
            for m in p.get("matches", []):
                if m.get("id") == match_id:
                    target = dict(m)
                    break
            if not target and str(match_id or "").startswith("preview_"):
                prev_fn = str(match_id)[len("preview_"):]
                fp_prev = self._find_replay_file(prev_fn)
                if fp_prev and os.path.exists(fp_prev):
                    rinfo_p, rerr_p = parse_brawlhalla_replay_pure_python(fp_prev, list(self.state.get("profiles", {}).keys()), fallback_profile=self.active_profile)
                    if not rerr_p and rinfo_p and not rinfo_p.get("ignored"):
                        target = {
                            "opponent": rinfo_p.get("opponent", ""),
                            "opp_meta": rinfo_p.get("opp_meta") or {},
                            "replay": prev_fn
                        }
            if not target:
                return {"status": "unranked", "message": "Match nicht gefunden"}
            opp_name = (target.get("opponent") or "").strip()
            opp_acc_id = (target.get("opp_meta") or {}).get("acc_id")
            rfn = target.get("replay", "")
            known = list(self.state.get("profiles", {}).keys())

        if not opp_acc_id and rfn:
            fp = self._find_replay_file(rfn)
            if os.path.exists(fp):
                rinfo, rerr = parse_brawlhalla_replay_pure_python(fp, known, fallback_profile=self.active_profile)
                if not rerr and rinfo and not rinfo.get("ignored"):
                    opp_acc_id = (rinfo.get("opp_meta") or {}).get("acc_id")
                    if opp_acc_id:
                        with self.state_lock:
                            p = self.get_profile_data(self.active_profile)
                            for m in p.get("matches", []):
                                if m.get("id") == match_id:
                                    m.setdefault("opp_meta", {})["acc_id"] = opp_acc_id
                                    break
                            self.save_state()

        info = lookup_opponent_elo_v1(opp_name, acc_id=opp_acc_id, preferred_region=pref_region, force_refresh=True)
        if info.get("status") == "found" or (info.get("status") == "unranked" and info.get("confirmed")):
            with self.state_lock:
                p = self.get_profile_data(self.active_profile)
                for m in p.get("matches", []):
                    if m.get("id") == match_id:
                        m["opp_elo_info"] = info
                        break
                self.save_state()
        return info

    def watch_replays_loop(self):
        time.sleep(0.6)
        rdir = self.config.get("replay_dir", REPLAY_DIR)
        if not os.path.exists(rdir):
            try:
                os.makedirs(rdir, exist_ok=True)
            except Exception:
                pass

        with self.state_lock:
            processed = set(self.state.get("processed", []))
            if not processed and os.path.exists(rdir):
                for fn in os.listdir(rdir):
                    if fn.endswith(".replay"):
                        processed.add(fn)
                self.state["processed"] = list(processed)
                # Erster Start: Alte Replays werden nicht still übersprungen, sondern zum Import angeboten
                if processed and self.state.get("history_import_pending") is None:
                    self.state["history_import_pending"] = True
                self.save_state()

        fail_counts = {}
        while self.watcher_running:
            try:
                rdir = self.config.get("replay_dir", REPLAY_DIR)
                if not os.path.exists(rdir):
                    time.sleep(3)
                    continue
                with self.state_lock:
                    known_profiles = list(self.state.get("profiles", {}).keys())
                    processed.update(self.state.get("processed", []))
                if not known_profiles:
                    time.sleep(3)
                    continue

                cand_files = []
                for fn in os.listdir(rdir):
                    if not fn.lower().endswith(".replay") or fn in processed:
                        continue
                    fp_c = os.path.join(rdir, fn)
                    try:
                        cand_files.append((os.path.getmtime(fp_c), fn, fp_c))
                    except OSError:
                        continue
                cand_files.sort(key=lambda x: x[0])

                for _mt, fn, full_path in cand_files:
                    try:
                        s1 = os.path.getsize(full_path)
                        time.sleep(0.4)
                        s2 = os.path.getsize(full_path)
                        if s1 != s2 or s2 < 32:
                            continue
                    except OSError:
                        continue

                    info, err = parse_brawlhalla_replay_pure_python(full_path, known_profiles, fallback_profile=self.active_profile)
                    if err or not info:
                        fail_counts[fn] = fail_counts.get(fn, 0) + 1
                        if fail_counts[fn] >= 5:
                            processed.add(fn)
                            with self.state_lock:
                                self.state["processed"] = list(processed)
                                self.save_state()
                        continue

                    processed.add(fn)
                    with self.state_lock:
                        merged_proc = set(self.state.get("processed", []))
                        merged_proc.update(processed)
                        processed = merged_proc
                        self.state["processed"] = list(processed)
                        if info.get("ignored"):
                            self.save_state()
                            continue

                        prof = info.get("profile") or self.active_profile
                        if info.get("auto_matched") and self.config.get("auto_switch_profile", True):
                            self.active_profile = prof
                            self.config["active_profile"] = prof
                            self.save_config()

                        pdata = self.get_profile_data(prof)
                        my_aid_w = (info.get("my_meta") or {}).get("acc_id")
                        if my_aid_w and int(my_aid_w) >= 1000 and not pdata.get("brawlhalla_id"):
                            pdata["brawlhalla_id"] = str(int(my_aid_w))
                        mode = info.get("mode", "Unranked")
                        now_dt = datetime.now()
                        d_str = now_dt.strftime("%Y-%m-%d")
                        t_str = now_dt.strftime("%H:%M:%S")
                        is_w = info.get("is_win")
                        outcome = info.get("outcome", "OFFEN")
                        reason = "Normal" if not info.get("early_exit") else "Unklar / Quit"
                        mid = f"rep_{fn}_{time.time_ns()}"

                        if is_w is not None:
                            dkey = mode_to_daily_key(mode)
                            dmap = pdata.setdefault(dkey, {}).setdefault(d_str, {"wins": 0, "losses": 0})
                            if is_w:
                                dmap["wins"] += 1
                            else:
                                dmap["losses"] += 1
                        else:
                            self.pending_checks.append({
                                "id": mid, "profile": prof, "mode": mode,
                                "date": d_str, "time": t_str, "reason": reason,
                                "opponent": info.get("opponent", "Gegner")
                            })

                        pdata.setdefault("matches", []).append({
                            "id": mid,
                            "date": d_str,
                            "time": t_str,
                            "mode": mode,
                            "outcome": outcome,
                            "is_win": is_w,
                            "reason": reason,
                            "opponent": info.get("opponent", "Gegner"),
                            "playlist": info.get("playlist", ""),
                            "replay": fn,
                            "map_name": info.get("map_name", ""),
                            "level_id": info.get("level_id"),
                            "my_meta": info.get("my_meta", {}),
                            "opp_meta": info.get("opp_meta", {}),
                            "stocks_me": info.get("stocks_me"),
                            "stocks_opp": info.get("stocks_opp"),
                            "duration_sec": info.get("duration_sec", 0),
                            "ko_events": info.get("ko_events", [])
                        })
                        self.save_state()

                    self.reload_from_disk()
                    self.push_state_to_ui()
                    if mode == "Ranked":
                        with self.state_lock:
                            p_snap = self.get_profile_data(prof)
                            prev_elo_snap = int(p_snap.get("current_elo") or 0)
                            prev_games_snap = int(p_snap.get("ranked_games") or 0)
                        self._schedule_post_match_elo_sync(prof, mid, prev_elo_snap, prev_games_snap)
                self._maybe_run_obs_elo_watchdog()
            except Exception:
                pass
            time.sleep(1.5)


def _resolve_app_icon_path():
    candidates = [
        os.path.join(APP_DIR, "icon.ico"),
        os.path.join(RESOURCE_DIR, "icon.ico"),
        os.path.join(RESOURCE_DIR, "app", "icon.ico"),
        os.path.join(ROOT_DIR, "icon.ico"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return os.path.abspath(path)
    return ""


def _apply_windows_app_id(app_id="BrawlhallaLiveTracker.Desktop.App"):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id))
    except Exception:
        pass


def _apply_windows_window_icon(ico_path, window_title=""):
    if sys.platform != "win32" or not ico_path or not os.path.isfile(ico_path):
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnds = []
        if window_title:
            h_direct = user32.FindWindowW(None, window_title)
            if h_direct:
                hwnds.append(h_direct)
        if not hwnds:
            cur_pid = os.getpid()
            WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def _enum_cb(hwnd, _lparam):
                if user32.IsWindowVisible(hwnd):
                    pid = wintypes.DWORD(0)
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value == cur_pid:
                        hwnds.append(hwnd)
                return True

            user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
        if not hwnds:
            return
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x00000010
        LR_DEFAULTSIZE = 0x00000040
        WM_SETICON = 0x0080
        h_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
        for hwnd in hwnds:
            if h_small:
                user32.SendMessageW(hwnd, WM_SETICON, 0, h_small)
            if h_big:
                user32.SendMessageW(hwnd, WM_SETICON, 1, h_big)
    except Exception:
        pass


def _ensure_windows_explorer_shortcuts_async():
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return
    ico_path = _resolve_app_icon_path()
    if not ico_path:
        return
    start_bat = os.path.join(ROOT_DIR, "start_tracker.bat")
    build_bat = os.path.join(ROOT_DIR, "build_exe.bat")
    if not os.path.isfile(start_bat) and not os.path.isfile(build_bat):
        return
    lnk_start = os.path.join(ROOT_DIR, "Brawlhalla Live-Tracker.lnk")
    lnk_build = os.path.join(ROOT_DIR, "Build EXE.lnk")
    marker = os.path.join(CACHE_DIR, ".shortcuts_root_v1")
    norm_root = os.path.abspath(ROOT_DIR)
    try:
        if (
            os.path.isfile(marker)
            and os.path.isfile(lnk_start)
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


def _get_webview_storage_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "BrawlhallaLiveTracker", "WebView2")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except Exception:
        return None


def run_app():
    if not HAS_WEBVIEW:
        msg = (
            "Das Add-on 'pywebview' ist noch nicht installiert.\n"
            "Bitte starte den Tracker über 'start_tracker.bat' (installiert pywebview automatisch) "
            "oder führe in der Konsole aus:\n\n    python -m pip install pywebview pillow"
        )
        print(msg)
        return

    _apply_windows_app_id("BrawlhallaLiveTracker.Desktop.App")
    app_icon_ico = _resolve_app_icon_path()
    _ensure_windows_explorer_shortcuts_async()

    def _thread_excepthook(args):
        _log_error(f"Thread-Fehler ({getattr(args.thread, 'name', 'unknown')})", args.exc_value)
    if hasattr(threading, "excepthook"):
        threading.excepthook = _thread_excepthook

    app = BrawlhallaWebviewApp()
    api = TrackerBackendApi(app)
    win_title = f"Brawlhalla Live-Tracker {APP_VERSION} – Multi-Profil, Unranked 1v1, Ranked & OBS Overlay"
    win = webview.create_window(
        title=win_title,
        html=HTML_APP_TEMPLATE,
        js_api=api,
        width=1320,
        height=860,
        min_size=(1060, 720),
        background_color="#0f172a"
    )
    app.window = win
    try:
        win.events.loaded += app.on_window_loaded
        win.events.closing += app.on_window_closing
    except Exception:
        pass

    def _on_webview_started():
        if app_icon_ico:
            _apply_windows_window_icon(app_icon_ico, win_title)
            time.sleep(0.35)
            _apply_windows_window_icon(app_icon_ico, win_title)

    start_kwargs = {"debug": False}
    try:
        import inspect
        sig_params = inspect.signature(webview.start).parameters
        storage_dir = _get_webview_storage_dir()
        if storage_dir and "storage_path" in sig_params:
            start_kwargs["storage_path"] = storage_dir
        if "private_mode" in sig_params:
            start_kwargs["private_mode"] = False
        if app_icon_ico and "icon" in sig_params:
            start_kwargs["icon"] = app_icon_ico
    except Exception:
        pass

    try:
        webview.start(_on_webview_started, **start_kwargs)
    except Exception as ex:
        _log_error("webview.start primary", ex)
        start_kwargs.pop("icon", None)
        try:
            webview.start(_on_webview_started, **start_kwargs)
        except Exception:
            webview.start(_on_webview_started, debug=False)
    finally:
        app.on_window_closing()
        try:
            app.save_config()
            app.save_state()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        run_app()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            os.makedirs(os.path.dirname(CRASH_LOG_FILE), exist_ok=True)
            with open(CRASH_LOG_FILE, "w", encoding="utf-8") as cf:
                cf.write(tb)
        except Exception:
            pass
        if sys.platform.startswith("win"):
            try:
                import ctypes
                hint = ""
                tb_low = tb.lower()
                if "python.runtime" in tb_low or "failed to resolve" in tb_low:
                    hint = (
                        "Windows has blocked the files from the downloaded ZIP.\n"
                        "Fix: right-click the ZIP -> Properties -> tick 'Unblock' -> OK, then extract it again.\n"
                        "If that doesn't help, install the .NET Framework 4.8 from Microsoft.\n\n"
                        "Windows hat die Dateien aus der heruntergeladenen ZIP blockiert.\n"
                        "Loesung: Rechtsklick auf die ZIP -> Eigenschaften -> Haken bei 'Zulassen' -> OK, dann neu entpacken.\n\n"
                    )
                elif any(k in tb_low for k in ("webview", "edgechromium", "clr", "pythonnet", "winforms")):
                    hint = (
                        "Hinweis: Fuer die Windows-App wird die kostenlose 'Microsoft Edge WebView2 Runtime' benoetigt\n"
                        "(Download: https://developer.microsoft.com/microsoft-edge/webview2/).\n\n"
                    )
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"Der Tracker konnte nicht gestartet werden.\n\n{hint}{tb[-650:]}\n\nDetails in: {CRASH_LOG_FILE}",
                    "Brawlhalla Live-Tracker – Fehler",
                    0x10
                )
            except Exception:
                pass
        print(tb, file=sys.stderr)
