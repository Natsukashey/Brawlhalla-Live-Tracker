# Brawlhalla Live-Tracker – Update-Protokoll (`CHANGELOG.md`)

- **Aktuelle Version:** `v0.93`
- **Stand:** 03.12.2026
- **Paket:** `Brawlhalla_LiveTracker_v0.93.zip`

> Dieses Protokoll wird bei jedem neuen Update automatisch mit der ZIP-Datei aktualisiert und enthält sowohl die technischen Details der aktuellen Optimierungen als auch die vollständige Versionshistorie.

---

## Detailliertes Update-Protokoll (ab v0.81)

### v0.93 – Zuverlässigere Spielersuche *(Aktuell)*

**Gemeldetes Problem:** Spieler werden regelmäßig nicht gefunden (`v1 mode=all: HTTP 404 (Player not found)`, Corehalla-Fallback 403) oder nur teilweise geladen (allgemeine Stats `HTTP 502` von Cloudflare → „Player #ID“ ohne Name). Nach Seitenwechsel und erneutem Anklicken klappte es oft – der 404 ist also meist vorübergehend.

**Ursachen im Code:**
1. `mode=all` wurde bei 404 **nie** wiederholt (`retry_on_404=False`), der erste 404 führte direkt zum Fehler.
2. Dieser Fehler wurde 180 s im `_PLAYER_NOT_FOUND_CACHE` gehalten → erneutes Anklicken (ohne `force_refresh`) scheiterte sofort wieder.
3. Teilantworten (nur Ranked) wurden als frischer 10-Minuten-Cache gespeichert → unvollständiges Profil blieb hängen.

**Technik:**
1. `mode=all`: `retries=3`, `retry_on_404=True`; Client-Wartezeit bei 404 jetzt 1,1 s / 2,2 s (max. 3 s) statt 0,4 s / 0,8 s.
2. `_PLAYER_NOT_FOUND_TTL` 180 s → 20 s.
3. Teilantwort (Ranked ok, `mode=all` gestört, kein 429): nach 1,5 s ein weiterer `mode=all`-Versuch. Bleibt es unvollständig → `partial: True`, Cache-Eintrag mit `fresh=False` (`_save_cached_player(..., fresh=False)`) – nur Notfall-Stand.
4. `load_player_profile_by_id()`: Name aus lokalen Matches, falls die API nur „Spieler #ID“ liefert.
5. `_PLAYER_CACHE_MAX_ITEMS` 40 → 150 (mehr „letzter Stand“-Fallbacks).
6. **Oberfläche:** `_psIsRetryable()` (404/408/429/5xx/Verbindung) + `_psScheduleAutoRetry()`: bis zu 3 automatische Live-Neuversuche nach 3/6/12 s mit Countdown; Abbruch über `PS_REQ_SEQ` bei neuer Suche. `_psMaybeCompletePartial()` lädt Teilprofile nach 5 s still nach.
7. **Übersetzung:** 20 neue Einträge (Such-Status, API-Fehler, Hinweise); `i18n.js` trennt Emoji-Präfixe jetzt auch ohne das Satzzeichen am Ende ab (z. B. „🟡 Hinweis: … .“).

**Prüfergebnisse (v0.93):** Simulation: 404→ok und 404,404→ok werden geladen (vorher Fehler + 3 min gesperrt); 502 dauerhaft → Teilprofil, nicht als frisch gespeichert; 502 einmal → per Nachladen vollständig; 404 dauerhaft → Fehler nach 3 Versuchen. Oberfläche: Countdown sichtbar, Profil nach 2 Fehlversuchen automatisch geladen, Abbruch bei neuer Suche. Englisch ohne deutsche Reste, DE↔EN-Umschaltung: **Bestanden**. Der echte API-Abruf ließ sich aus der Testumgebung nicht prüfen.

### v0.92 – Startfehler „Python.Runtime.dll“ behoben

**Gemeldeter Fehler:** EXE startet nicht – `RuntimeError: Failed to resolve Python.Runtime.Loader.Initialize from …\_internal\pythonnet\runtime\Python.Runtime.dll` (pythonnet/clr_loader netfx). Ursache: Beim Entpacken einer heruntergeladenen ZIP überträgt Windows die „Mark of the Web“ (`Zone.Identifier`-Datenstrom) auf alle Dateien; .NET Framework lädt so markierte Assemblies nicht. Die bisherige Meldung verwies fälschlich auf WebView2.

**Technik:**
1. **`_unblock_bundled_files()`** läuft vor `import webview`, nur unter Windows und nur in der gebauten EXE (`sys.frozen`): entfernt den Datenstrom `:Zone.Identifier` bei allen `.dll/.exe/.pyd` in `sys._MEIPASS` bzw. dem EXE-Ordner (entspricht `Unblock-File`). Fehler werden ignoriert.
2. **Fehlerdialog:** Erkennt `Python.Runtime`/`failed to resolve` und zeigt eine zweisprachige Anleitung (ZIP → Eigenschaften → Zulassen; Hinweis auf .NET Framework 4.8) statt des WebView2-Hinweises.
3. **Build-Texte & README:** Fehlerbehebung im GitHub-Release-Text, in `README.txt`/`LIESMICH.txt` des Release-ZIPs und in der README.

**Prüfergebnisse (v0.92):** Simulation mit markierten Dateien: Markierung bei DLL/PYD entfernt, andere Dateien unberührt; Syntax-Prüfung: **Bestanden**. Der echte Windows-Fall muss mit einer frisch heruntergeladenen EXE bestätigt werden.

### v0.91 – Erkennung über die Brawlhalla-ID

**Ursache des gemeldeten Fehlers:** Das Profil in der EXE hieß „Natsukashey“, der Ingame-Name in den Replays ist „Natsukasheyy“. Der Parser verglich nur Namen (exakt, ohne Groß-/Kleinschreibung) → alle 1v1-Replays galten als „ohne dich“, obwohl die Brawlhalla-ID im Profil stand.

**Technik:**
1. **`PROFILE_ID_MAP` + `set_profile_id_map()`:** Brawlhalla-ID → Profilname, aktualisiert beim Start und bei jedem `save_state()`. `parse_brawlhalla_replay_pure_python()` sucht zuerst über die Account-ID im Replay-Header (`acc_id`, identisch mit der Brawlhalla-ID – geprüft an 20 echten Replays) und erst danach über den Namen (jetzt zusätzlich mit `strip()`). Gilt für Live-Erkennung, Neu-Einlesen und Import.
2. **Import-Cache:** Schlüssel enthält jetzt auch die ID-Zuordnung.
3. **Einstellungen:** Kachel „📥 Alte Matches übernehmen“ (`openHistoryImport(true)`).
4. **Sprachknöpfe:** Text-Kürzel `DE` / `ENG` (`.lang-code`) statt Flaggen-Emojis.
5. **Hinweistext** im Import-Fenster als durchgehender Satz (sauber übersetzbar), README angepasst.

**Prüfergebnisse (v0.91):** Profil „Natsukashey“ ohne ID: 0 erkannt; mit ID: 17 erkannt, Import 17/17; Name in Kleinschreibung: 17 erkannt; Englisch ohne deutsche Reste: **Bestanden**

### v0.90 – Update-Prüfung über GitHub

**Technik:**
1. **Backend:** Konstanten `GITHUB_REPO`, `GITHUB_RELEASES_URL`, `GITHUB_LATEST_API`. `check_for_update(force)` fragt `GET /repos/{repo}/releases/latest` (Timeout 6 s, eigener User-Agent) ab, vergleicht `tag_name` numerisch mit `APP_VERSION` (`_version_tuple`) und liefert `ok/newer/skipped/latest/url/notes`. Ergebnis wird pro Sitzung gecacht; 404 (kein Release / privates Repo) → `no_release`, Netzfehler → `offline` – nie blockierend. `open_update_page()` öffnet nur Links unter `https://github.com/{GITHUB_REPO}/`. Config: `update_check_enabled` (Standard an), `update_skip_version`. Feld `update_check_enabled` im UI-State.
2. **Oberfläche:** `maybeCheckForUpdate()` läuft einmal 3 s nach dem ersten `renderState()` und wartet, solange Einrichtung, Import oder andere Fenster offen sind. Neues `updateModal` mit Versionsvergleich, Release-Notes (unübersetzt, HTML-escaped) und den Buttons „Diese Version überspringen“, „Später“, „Zur Download-Seite“. Einstellungen: Abschnitt „🔄 Updates“ mit Schalter und „Jetzt prüfen“ (Toast-Rückmeldung).
3. **Übersetzung:** 14 neue Einträge im Wörterbuch.
4. **README:** Update-Prüfung unter Features, Updating und Privacy ergänzt.

**Prüfergebnisse (v0.90):** Neuere Version, gleiche, ältere, v1.0, offline, 404/privat, übersprungen, deaktiviert; Fenster öffnet automatisch nur bei aktivierter Prüfung; Englisch ohne deutsche Reste, keine JS-Fehler: **Bestanden**

### v0.89 – Englisch als Standard, Handy-App archiviert

**Technik:**
1. **Standardsprache Englisch:** `ui_language` gilt als `en`, solange nicht ausdrücklich `de` gespeichert ist (Backend-Payloads, `set_ui_language()`, `applyUiLanguage()`); `i18n.js` startet mit `LANG = "en"`, damit beim Laden kein deutscher Zwischenstand aufblitzt.
2. **Handy-App entfernt und archiviert** (`archive/mobile_companion/`): `MobileCompanionServer`, QR-Generator (`generate_qr_matrix/svg`), `detect_lan_ips()`, `MOBILE_*`-Assets, Token-/Server-Methoden, `build_mobile_dashboard_payload()`, Bridge-Methoden, Config-Defaults `mobile_*`, Feld `mobile_running`, Desktop-Buttons, `mobileModal` und JS-Funktionen. `mobile_pwa.html` und `mobile_sw.js` wurden aus `app/ui` ins Archiv verschoben. `I18N_JS` bleibt für das OBS-Overlay erhalten. Port 8765 wird nicht mehr geöffnet.
3. **Build:** GitHub-Releases (`build_helper.resolve_release_plan`, Ziel „GitHub“) schreiben ZIP, `SHA256SUMS` und Release-Text nach `release/Github/`. Firewall-Hinweise ohne Handy-App.
4. **README.md** (Englisch) mit Funktionsübersicht, Installation, OBS-Einrichtung, Update und Datenschutz.
5. **GitHub-Release auf Englisch:** `write_github_release_assets()` erzeugt den Release-Text (`GITHUB_RELEASE_TEXT_*.md`) auf Englisch inkl. Hinweis zur Sprache; GitHub-Builds legen statt `LIESMICH.txt` eine englische `README.txt` (`write_readme_en()`) ins ZIP. Allgemeine Releases behalten die deutsche `LIESMICH.txt`.

### v0.88 – Sprachumschaltung Deutsch / Englisch

**Technik:**
1. **Neue Datei `app/ui/i18n.js`:** Übersetzungs-Schicht mit Wörterbuch (871 Einträge, deutsche Quelltexte → Englisch). Der deutsche Quelltext bleibt unverändert; übersetzt wird zur Laufzeit im DOM (Textknoten + `title`/`placeholder`/`aria-label`), per `MutationObserver` auch für nachträglich gerenderte Inhalte. Platzhalter-Muster (`{0}`) werden zu Regex mit rekursiver Übersetzung der Gruppen; Präfix-/Suffix-Symbole und Trenner (` · `, ` | `, Zeilenumbruch) werden berücksichtigt. Canvas-Diagramme (`fillText`/`strokeText`/`measureText`) sowie `alert`/`confirm`/`prompt` werden ebenfalls übersetzt. Originaltexte liegen in `WeakMap`s → Zurückschalten auf Deutsch stellt exakt den Ursprungstext her. Elemente mit `data-no-i18n` werden ausgelassen.
2. **Desktop:** `i18n.js` wird in `_load_main_html_template()` vor `app.js` eingebettet. Neue Funktionen `applyUiLanguage()` / `setUiLanguage()`; `renderState()` übernimmt `ui_language` aus dem Status. Umschalter in den Einstellungen und kompakt im Willkommens-Fenster.
3. **Backend:** Config-Schlüssel `ui_language` (`de` Standard / `en`), neue Methode `set_ui_language()` (App + JS-Bridge), Feld `ui_language` in `build_ui_state_payload()`, `build_mobile_dashboard_payload()` und `build_obs_overlay_payload()`.
4. **Handy-App & OBS:** Neue Route `/i18n.js` auf beiden lokalen Servern (ohne Token, enthält keine Daten). Sprache wird aus dem Payload übernommen; die Handy-App merkt sie sich zusätzlich lokal (`bh_m_lang`) für den Offline-Start. Service-Worker cacht `/i18n.js`.

**Prüfergebnisse (v0.88):** Desktop mit echten Daten inkl. Einstellungen, Account-Stats, Waffen-Ansicht, Profil- und Willkommens-Fenster auf Englisch: 0 deutsche Reste. Handy-App und OBS-Overlay auf Englisch: 0 deutsche Reste, keine JS-Fehler. Umschalten DE → EN → DE stellt den Text identisch wieder her: **Bestanden**

### v0.87 – Import-Ablauf abgesichert

**Gefundene Probleme & Lösungen:**
1. **Wettlauf beim Erststart:** Das Flag `history_import_pending` wurde erst im Watcher-Thread (nach 0,6 s + Ordner-Scan) gesetzt, die Oberfläche fragte einmalig 1,2 s nach dem Start – je nach PC zu früh. → Neue Erkennung `_detect_first_run_history()` direkt in `__init__` (leere `processed`-Liste, keine Matches, Replays vorhanden). Der Watcher setzt das Flag nur noch, wenn es nie entschieden wurde (`None`).
2. **Kein Profil beim Erststart:** Ohne Profil liefert der Parser „Kein Profil angelegt“ → alle Replays galten als ignoriert → `pending` wurde falsch. → `_scan_replay_history()` gibt ohne Profil `needs_profile` zurück, `pending` bleibt bestehen.
3. **Einmalige Prüfung ohne Wiederholung:** `HIST_CHECKED` verhinderte jede spätere Prüfung (z. B. nach dem Anlegen des Profils). → `maybeOfferHistoryImport()` läuft nach jedem `renderState()`, sobald ein Profil existiert; gemerkt wird pro Profil-Liste (`HIST_OFFER_KEY`), bei fehlender Backend-Antwort wird erneut versucht.
4. **Überlagernde Fenster:** Der Dialog wartet, solange Profil-Einrichtung, Profil-, Ranked-Setup- oder Update-Fenster offen sind (`_otherModalOpen()`, Wiederholung alle 1,5 s).
5. **Doppelter Start:** `start_history_import()` ist per Lock abgesichert.
6. **Abbruch mitten im Import:** Matches werden jetzt auch bei den Zwischenspeicherungen (alle 40 Dateien) chronologisch sortiert (`_sort_profile_matches()`).
7. **Zwischenspeicher pro Ordner:** Der Klassifizierungs-Cache hängt jetzt an Profilliste **und** Replay-Ordner.
8. **Klare Buttons:** Automatischer Dialog mit „Nein, danke“ (nicht mehr fragen) und „Später“ (beim nächsten Start erneut); manueller Aufruf mit „Abbrechen“.

**Prüfergebnisse (v0.87):** Neuer Nutzer ohne Profil (kein Dialog, Flag bleibt), Profil angelegt (Dialog erscheint nach Schließen der Einrichtung, 17 Matches angeboten), Doppelstart abgewiesen, Import sortiert, Bestandsnutzer nach Update (kein ungewolltes Angebot), „Nein, danke“ bleibt bestehen: **Bestanden**

### v0.86 – Import-Erkennung korrigiert

**Ursache des Fehlers:** `_history_profile_ready()` prüfte nur die 6 neuesten noch nicht gespeicherten Replays. Bei aktiven Nutzern sind das fast immer Nicht-1v1-Replays (2v2, Brawlball …), weil die neuesten 1v1-Matches ja schon im Tracker liegen – alle 6 wurden ignoriert, der Import blieb fälschlich gesperrt.

**Behoben:**
1. `_scan_replay_history()` klassifiziert jetzt jedes Kandidaten-Replay einmal (`ok` / `ignored` / `unidentified` / `error`, ca. 1 ms pro Datei) und speichert das Ergebnis pro Dateiname + Änderungszeit in `_hist_cls_cache` (wird bei geänderter Profilliste verworfen).
2. Angeboten und gezählt werden nur noch `ok`-Replays (1v1 mit erkanntem eigenem Spieler). `ignored_count` und `unidentified_count` werden im Dialog als Hinweis angezeigt.
3. „Importieren“ ist nur noch gesperrt, wenn es 1v1-Replays gibt, in denen aber kein Profil erkannt wird (`total == 0` und `unidentified > 0`). `_history_profile_ready()` entfällt.

**Prüfergebnisse (v0.86):** 23 echte Replays des Nutzers (inkl. 3× 2v2, 1× ohne eigenen Spieler, 2× ältere Version): 15 korrekt angeboten und übernommen, Rest richtig ausgewiesen; falscher Profilname sperrt weiterhin. Vorab-Prüfung ~16 ms, danach aus dem Zwischenspeicher. **Bestanden**

### v0.85 – Alte Matches übernehmen

**Umgesetzte Neuerungen:**
1. **Erststart-Import statt stillem Überspringen:** Beim ersten Start (leere `processed`-Liste) werden vorhandene Replays weiterhin als verarbeitet markiert, damit der Live-Watcher sie nicht als neue Matches meldet – zusätzlich wird `history_import_pending` gesetzt und der Import angeboten.
2. **Sammel-Import:** `import_single_replay()` nutzt jetzt den gemeinsamen Kern `_import_replay_file(fp, save, skip_unidentified)`. `start_history_import(key)` läuft in einem Hintergrund-Thread, speichert gebündelt alle 40 Dateien und am Ende, sortiert die Matches der betroffenen Profile chronologisch (`date`, `time`) und setzt `history_import_pending` zurück. Fortschritt über `get_history_import_progress()`.
3. **Auswahl & Filter:** `_scan_replay_history()` nimmt nur Replays derselben Haupt-Spielversion wie das neueste Replay (Dateipräfix `[11.xx]`) und lässt bereits gespeicherte Replays weg. Optionen: 7 Tage, 30 Tage, aktueller Patch, alle der Haupt-Version (`_history_options()`).
4. **Profil-Prüfung:** `_history_profile_ready()` testet bis zu 6 der neuesten Replays, ob ein Profilname als Spieler erkannt wird; sonst bleibt „Importieren“ gesperrt mit Hinweis. Replays ohne erkannten Spieler (`OFFEN` + Gegner „Gegner“) werden als „ohne dich“ übersprungen statt falsch zugeordnet.
5. **Oberfläche:** Neues Fenster `#historyImportModal` (Auswahl-Kacheln mit Anzahl, Fortschrittsbalken, Ergebnis) – automatisch nach dem App-Start, wenn ein Import aussteht, sowie über den neuen Knopf „📥 Alte Matches übernehmen“ im Replay-Fenster.

**Prüfergebnisse (v0.85):**
- Import von 11 echten Replays (Patch 10.10–11.01): 9 übernommen, 2 der älteren Spielversion korrekt ausgelassen, chronologisch sortiert, zweiter Durchlauf ohne Doppelte: **Bestanden**
- Profil-Prüfung mit falschem/richtigem Spielernamen (gesperrt/freigegeben): **Bestanden**
- Dialog-Ablauf im Browser (Auswahl, Fortschritt, Abschluss) ohne Fehler: **Bestanden**

### v0.84 – Clan-Rang & Clan-XP

**Umgesetzte Neuerungen:**
1. **Gilden-Details aus `/v1/player/guild`:** Neuer Helfer `_extract_guild_details()` liest `rank`, `personal_xp`, `personal_xp_this_week`, `join_date` und `guild_id`. `fetch_brawlhalla_v1_player_guild()` legt sie in `_PLAYER_GUILD_DETAILS` ab (gleicher 30-Minuten-Cache, bei HTTP 404 wird der Eintrag entfernt); Abruf über `get_cached_guild_details()`. Rückgabewert `(clan_name, checked)` bleibt unverändert.
2. **Profil-Feld `clan_details`:** Wird beim API-v1-Profil gesetzt; bereits gecachte Profile mit Clan, aber ohne `clan_details`, werden beim nächsten Öffnen einmalig ergänzt (Corehalla-Profile ausgenommen).
3. **Anzeige:** Desktop (`renderClanBadges()` in `app.js`): neue `.clan-chip`-Abzeichen mit Verlauf, Leuchtrand in Rangfarbe (Anführer gold, Offizier blau, Mitglied lila, Rekrut grün) und Hover-Animation wie beim Rang-Wappen; zweites Abzeichen „Clan-XP“ mit Wochen-Zuwachs. Statt des einfachen Browser-Tooltips nutzt `_showClanTooltip()` das Rang-Infofenster (`#rankBadgeTooltip`) mit 4-stufiger Rang-Leiste (Rekrut → Anführer), Clan-XP, Wochen-XP und Beitrittsdatum inkl. Dauer. Handy-PWA: Rang neben dem Clan, Clan-XP-Zeile bei gesuchten Spielern, Rang auch im eigenen Profil-Kopf.
4. **Patchnotes:** `ANLEITUNG.txt` und das In-App-Update-Log (v0.82–v0.84) wieder in einfacher, nutzerorientierter Sprache; technische Details nur noch in dieser Datei. Update-Schritte aktualisiert (QR-Neukopplung nur noch beim Sprung von v0.80).

**Prüfergebnisse (v0.84):**
- Syntax Python/JS (Desktop, Handy-PWA, OBS-Overlay): **Bestanden**
- Gilden-Abruf mit echter API-Antwort (Rang, XP, Wochen-XP, Beitritt) und 404 ohne Clan: **Bestanden**
- Darstellung der Clan-Badges im Browser ohne Fehler: **Bestanden**

### v0.83 – Clans für alle Spieler & Waffen-Statistiken im Suchen-Tab

**Umgesetzte Neuerungen & Optimierungen:**
1. **Clans / Gilden für alle Spieler (`fetch_brawlhalla_v1_player_guild`):** Neuer Abruf über `GET /v1/player/guild?brawlhalla_id=<id>` mit 30-Minuten-Cache (inkl. 404-Negativ-Cache für Spieler ohne Clan) und automatischem Überspringen bei aktivem `429`-Rate-Limit. Bereits im Cache gespeicherte Profile ohne `guild_checked`-Flag werden beim nächsten Öffnen automatisch um den Clan ergänzt.
2. **Waffen-Statistiken für Gegner im „Suchen“-Tab (alles auf einen Blick):** Direkt unter den Legenden & Kampf-Statistiken erscheint die neue Karte `⚔️ Waffen-Statistiken (Account)` mit 3 Highlight-Karten (Lieblingswaffe, Höchster Schaden/Min, Meiste KOs), sortierbarer Tabelle (`sortPsWeapons` ohne Reload) und Extra-Leiste (Unbewaffnet, Wurf-Waffen, Gadgets).
3. **Corehalla-Fallback & camelCase-Support:** `_WEAPON_SLOT_FIELDS`, `_EXTRA_DAMAGE_FIELDS` und `aggregate_api_weapon_stats()` unterstützen jetzt zusätzlich camelCase-Feldnamen (`damageWeaponOne`, `timeHeldWeaponOne` usw.), und `_normalize_corehalla_player_payload()` liefert ebenfalls `weapons` & `weapons_meta`.
4. **Handy-PWA (`mobile_pwa.html`):** Gesuchte Spieler zeigen das hervorgehobene `🛡 Clan`-Badge sowie eine kompakte `⚔️ Top-Waffen (Account)`-Karte (Service-Worker auf `bh-mobile-shell-v0.83`).

### v0.82 – Performance-Feinschliff, stabilere Handy-App & schlankeres Paket

**Umgesetzte Optimierungen:**
1. **OBS-Overlay-Cache (`_state_rev` + vorserialisierte JSON-Bytes):** `/api/obs/state` antwortet im Leerlauf in O(1) ohne `state_lock`-Blockade und ohne erneutes Durchlaufen aller Matches im 900-ms-Takt. Änderungen (neues Match, Profilwechsel, `obs_adjust_manual`, `obs_update_setting`, `obs_reset_session`) invalidieren den Cache sofort.
2. **Handy-PWA & Mobile-Dashboard:** `clearAllCaches()` und `updateStorageInfo()` in `app/ui/mobile_pwa.html` sparen `LS_KEY` aus, sodass die QR-Kopplung beim Leeren des Offline-Caches erhalten bleibt (Service-Worker auf `bh-mobile-shell-v0.82` aktualisiert). `/api/mobile/dashboard` nutzt ebenfalls den revisionsbasierten Cache (inkl. Player-Cache- und Legenden-Revision).
3. **Corehalla-Level-Abruf abgesichert:** `fetch_corehalla_account_level()` teilt jetzt den 5-Minuten-Cooldown bei Cloudflare-Challenge oder HTTP 403/429/503, speichert Fehlschläge 15 Minuten im Negativ-Cache und nutzt bei fehlendem `__NEXT_DATA__` den HTML-Fallback-Parser. `load_player_profile_by_id()` überspringt den zweiten Corehalla-Abruf, wenn das Profil bereits über den Corehalla-Fallback geladen wurde.
4. **O(1)-Legenden-Lookup:** `_legend_id_by_name()` schlägt über vorberechnete Reverse-Dicts (`_LEGENDS_NAME_TO_ID_DYNAMIC` + `_LEGEND_NAME_TO_ID_STATIC`) statt linearer Suche nach und baut den dynamischen Index bei jedem Cache-Load/API-Sync automatisch neu auf.
5. **Auslagerung & schlankeres Paket:** Statische Tabellen (`CHANGELOG_ENTRIES`, `BUILTIN_THEME_PRESETS`, `BRAWLHALLA_LEGENDS`, `BRAWLHALLA_MAPS`, `BRAWLHALLA_COLORS`, Stance-/Skin-/Waffen-Tabellen, `BACKGROUND_THEMES`) nach `app/static_data.py` ausgelagert (`app/brawlhalla_live_tracker.py`: 9.258 → 8.600 Zeilen; `app/build_helper.py` ergänzt um `--hidden-import=static_data`). Die 32 doppelten PNGs in `app/rank_banners/` wurden entfernt, während alle 32 Original-Banner offline in `app/rank_banners_data.py` eingebettet bleiben (~30 % kleinere ZIP).
6. **Integrierte `CHANGELOG.md`:** Automatisch gepflegtes Update-Protokoll direkt im Hauptverzeichnis der ZIP-Datei.

**Automatisierte Prüfergebnisse (v0.82):**
- Module, Version, `build_helper.py` (`--hidden-import=static_data`) & alle 32 eingebetteten Rang-Banner: **Bestanden**
- O(1)-Legenden-Lookup (71 Legenden + dynamischer Index, 10.000 Aufrufe < 45 ms): **Bestanden**
- Corehalla-Cooldown (Cloudflare/429), 15-Min-Negativ-Cache & Doppelabruf-Schutz: **Bestanden**
- OBS-Overlay Live-HTTP-Test (10 Polls über 200 Matches = 1 Berechnung, Live-Invalidierung): **Bestanden**
- Mobile-Companion Live-HTTP-Test (401 ohne Token, 10 Polls = 1 Build, `LS_KEY`-Erhalt in PWA): **Bestanden**
- ZIP-Integrität (`testzip() == None`) & Größenreduktion (2,73 MB → ~1,91 MB, −30 %): **Bestanden**

### v0.81 – Waffen-Statistik, Waffen im OBS-Overlay, exakte Stances & geschützte Handy-App

- Neue Waffen-Statistik (`⚔️ Waffen` in den Account-Stats) inkl. Haltezeit, Schaden, KOs, besten Waffen-Kombis und schwächsten Matchups.
- Exakte Stance-Werte (`STR · DEX · DEF · SPD`) für alle Legenden und alle Stances (normal, Super, Challenge).
- Corehalla-Account-Level-Korrektur für eigene Profile (Sternchen bei reinem API-Level für fremde Profile).
- Rotierende Waffen-Ansichten (W/L + Elo → Session-Main → Top 3) sowie feste Waffen-Zeile und zweite Browserquelle (`?view=weapons`) im OBS-Overlay.
- QR-Token-Kopplungsschutz (`X-Tracker-Key`) für die Handy-App inkl. „Neuen Code erzeugen“.
- Aktualisierte Offline-Legendenliste auf offiziellen Brawlhalla-Stand (inkl. Morgwyn, Qinghua & Baobao, Aurus, Rupture).

---

## Vollständige Versionshistorie (`v0.20` – `v0.83`)

### v0.83 *(Aktuell)*
- Clans / Gilden für alle Spieler im Suchen-Tab & in der Handy-App: Fragt jetzt gezielt den offiziellen Endpunkt /v1/player/guild ab (inkl. 30-Minuten-Cache, 404-Negativ-Cache, Rate-Limit-Schutz und automatischer Nachladung für bereits gecachte Profile)
- Waffen-Statistiken für gesuchte Gegner direkt auf einen Blick: Zeigt im Suchen-Tab unterhalb der Legenden und Kampf-Stats eine vollständige Waffen-Karte mit 3 Highlights (Lieblingswaffe, Höchster Schaden/Min, Meiste KOs), sortierbarer Tabelle (Haltezeit, Anteil, Schaden, Schaden/Min, KOs, KOs/h, Top-Legenden) sowie Extra-Werten (Unbewaffnet, Wurf-Waffen, Gadgets)
- Corehalla-Fallback & Handy-App erweitert: Corehalla-Gegnerprofile berechnen jetzt ebenfalls Waffen-Statistiken (inkl. camelCase-Feldnamen) und die Handy-App zeigt bei gesuchten Spielern Clan-Badge sowie Top-Waffen an

### v0.82
- OBS-Overlay & Handy-Dashboard deutlich sparsamer: Antworten für /api/obs/state und /api/mobile/dashboard werden jetzt revisionsbasiert zwischengespeichert, sodass laufendes Polling im Leerlauf ohne ständiges Match-Durchlaufen und ohne Lock-Blockade arbeitet
- Handy-App Kopplung bleibt beim Cache-Leeren erhalten: 'Cache & Offline-Daten leeren' schont ab sofort den QR-Kopplungs-Schlüssel – kein erneutes Scannen mehr nötig
- Corehalla-Level-Abruf abgesichert: teilt jetzt den 5-Minuten-Schutz-Cooldown bei Cloudflare/HTTP 403/429, nutzt einen 15-Minuten-Fehler-Cache und überspringt doppelte Abrufe bei bereits über Corehalla geladenen Profilen
- Schnellere Legenden-Erkennung per O(1)-Index statt linearer Suche über alle Legenden
- Saubere Auslagerung statischer Tabellen in app/static_data.py, Entfernung der doppelten PNG-Banner in app/rank_banners/ (~30 % kleinere ZIP, alle 32 Original-Banner bleiben vollständig offline eingebettet) und integrierte CHANGELOG.md im Paket

### v0.81
- Neue Waffen-Statistik: Im Reiter '⚔️ Waffen' der Account-Stats siehst du, mit welchen Waffen du am meisten spielst, wie oft du damit gewinnst, wie lange du sie in der Hand hattest und wie viel Schaden und KOs du damit machst – plus deine besten Waffen-Kombis und gegen welche Waffen du dich am schwersten tust
- Stances zeigen jetzt die echten Werte: statt 'Super Stance #3' z. B. 'Super-Verteidigung (+2 DEF) – STR 5 · DEX 7 · DEF 5 · SPD 5', für alle Legenden und alle Stances (normal, Super, Challenge)
- Account-Level korrigiert: Die Brawlhalla-API zeigt bei manchen Accounts ein veraltetes Level. Für dein eigenes Profil holt der Tracker das richtige Level jetzt über Corehalla; bei anderen Spielern markiert ein Sternchen Level, die nur aus der API stammen
- Waffen im OBS-Overlay: Die Stream-Karte wechselt weich zwischen Siege/Niederlagen mit Elo, deiner meistgespielten Waffe der Session und deinen Top 3 Waffen – nach jedem Match springt sie sofort zurück auf Siege/Niederlagen. In den OBS-Einstellungen wählbar: Rotation, feste Waffen-Zeile oder aus, dazu die Wechselzeit (4–30 Sekunden) und eine eigene Waffen-Karte als zweite Browserquelle
- Handy-App geschützt: Nur Handys, die den QR-Code am PC gescannt haben, sehen deine Daten. Bereits gekoppelte Handys müssen den QR-Code einmal neu scannen
- Richtige Legenden-Namen auch ohne Internet: Die eingebaute Legenden-Liste ist auf dem Stand der offiziellen Brawlhalla-Daten (inkl. Morgwyn, Qinghua & Baobao, Aurus, Rupture)

### v0.80
- Die Spieler-Suche findet mehr Spieler: Kennt die offizielle Brawlhalla-API einen Spieler nicht, holt der Tracker Profil und Ranked-Elo automatisch von Corehalla
- Schneller und weniger Fehlermeldungen: Bei nicht gefundenen Spielern wartet der Tracker nicht mehr mehrere Sekunden, andere Abfragen laufen parallel weiter, und bei zu vielen Anfragen macht er kurz Pause statt weiter zu fragen
- Regionaler Rang im Profil: Neben dem weltweiten Rang siehst du auch deinen Rang in deiner Region (z. B. EU)
- Spieler-Karte auch ohne Online-Daten: Liefert kein Dienst etwas, zeigt die Suche, was der Tracker aus deinen eigenen Matches weiß (Name, ID, Bilanz gegen dich, gespielte Legenden, letzte Matches) plus Link zum Corehalla-Profil
- Ruhigere Elo-Aktualisierung: Nach Ranked-Matches und im OBS-Overlay fragt der Tracker die Elo seltener und gezielter ab

### v0.79
- Elo- & Profil-Suche für Unranked-Gegner grundlegend repariert & beschleunigt: Match-Details zeigen jetzt auch bei Unranked-Gegnern immer den '🔍 Profil'-Button (lädt direkt Level, Gesamt-Spiele, K/D, Top-Legenden & Head-to-Head über die Replay-ID)
- Kein unnötiger Ranked-Leaderboard-Spam mehr bei Unranked-Gegnern: bestätigte Unranked-Antworten werden zwischengespeichert (0 ms beim erneuten Öffnen) und sauber von kurzzeitigen API-Fehlern (429/Timeout) getrennt
- Neuer lokaler Smart-Spieler-Index für die Profil-Suche: findet bekannte Unranked- & Ranked-Spieler sofort per (Teil-)Name über alle eigenen Profile, alle gespeicherten Matches, den Spieler-Cache sowie den BrawlhallaReplays-Ordner (inkl. 2v2/Custom-Replays)

### v0.78
- Neues Multi-Auflösungs-Icon (app/icon.ico, 16×16 bis 256×256) fest integriert für jede gebaute .exe, Fenster/Taskleiste, build_exe.bat und automatische Explorer-Verknüpfungen

### v0.77
- Public Release in build_exe.bat mit Ziel-Auswahl: [1] Genereller Download (ohne Plattform) und [2] GitHub Release (inkl. SHA256SUMS & Release-Text)

### v0.76
- Neuer EXE- & Public-Release-Builder mit Live-Fortschrittsbalken ('Progress 1/100' bis '100/100'), Privatdaten-Check, kurzer LIESMICH.txt und Weitergabe-Fixes für fremde PCs

### v0.75
- build_exe.bat komplett repariert: relative Pfade mit --specpath auf saubere absolute Pfade umgestellt (behebt 'Unable to find cache/app/ui'), unescapetes '&' im echo-Befehl entfernt und fehlende Windows-WebView-Hooks (--collect-all clr_loader, pythonnet & Edge/WinForms-Imports) ergänzt
- Schnelleres & robusteres Bauen: erkennt automatisch 'python' und den Windows-Launcher 'py -3' (ignoriert den leeren Microsoft-Store-Stub), installiert fehlende Pakete nur bei Bedarf statt jedes Mal neu upzugraden und prüft, ob BrawlhallaLiveTracker.exe noch geöffnet ist
- start_tracker.bat ebenfalls auf die verbesserte Python-/py-Launcher-Erkennung umgestellt

### v0.74
- Neues Erststart-Pop-up zur Account-Erstellung mit klarem Hinweis auf den echten Brawlhalla Ingame-Namen und optionalem Feld für Brawlhalla ID oder Corehalla-Link (inkl. sofortigem Hintergrund-Elo-Sync)

### v0.73
- Start-Ladefix für Campfire Winter & alle Hintergrundbilder: aktives Bild wird direkt im ersten Start-Status mitgeliefert inkl. Selbstheilung veralteter Desktop-Pfade und schnellem Baseline-JPEG-Laden

### v0.72
- 3 neue vorinstallierte Designs ergänzt: Green Nature, Purple Night und Campfire Winter (insgesamt 6 Designs) mit Campfire Winter als Erststart-Standard
- Automatisches Merken geöffneter/geschlossener Bereiche in den Hintergrund-Optionen (bg_acc_open) ohne Chart-Neuzeichnen

### v0.71
- Vorinstallierte Designs Lanterns, Darkheart Petra & Blue Rem mit abgestimmter Fenster-Optik (10 % Deckkraft, 20 px Blur) aktualisiert
- '⭐ Gespeicherte Designs' und '✨ Animierte Konturen' standardmäßig aufgeklappt

### v0.70
- Hintergrund-Einstellungen als platzsparende einklappbare Bereiche mit Live-Status-Badges umgebaut
- Neuer zentraler Bereich '🪟 Fenster-Optik (Einstellungen, OBS, Handy)' für Deckkraft & Hintergrund-Blur aller Pop-up-Fenster inkl. 1-Klick-Sync und entferntem doppeltem Backdrop-Blur

### v0.69
- Unschärfe- (Blur) und Deckkraft-Regler steuern einheitlich Graphen, Verlauf/Log, die 4 oberen KPI-Kästchen sowie Such-Karten über eine zentrale CSS-Variable (--panel-blur)

### v0.68
- Grafischen Bug bei der Hintergrund-Abdunklung behoben (100 % gleichmäßige Abdunklung über das gesamte Fenster inkl. linker unterer Ecke & rechter Seite)
- Sortierte Ordnerstruktur (app/, data/, cache/, exports/) mit automatischer Migration beim Start

### v0.67
- Eigene gespeicherte Designs unter '🎨 Hintergrund, Theme & Konturen' als visuelle Vorschau-Kästchen im 2-Spalten-Raster überarbeitet: jedes Kästchen zeigt jetzt das echte Vorschau-Bild des gespeicherten Hintergrunds (oder den passenden 3-Farben-Verlauf), den Namen und das vollständige Farb-Schema (BG, Vordergrund, Akzent)
- On-Demand-Thumbnail-Pipeline mit doppeltem RAM-LRU-Cache (Backend + Frontend): Miniatur-Vorschaubilder (~3 KB) werden erst beim Öffnen des Hintergrund-Fensters geladen und gecacht – 0 Byte Zusatzlast im normalen Tracker-Betrieb

### v0.66
- Eigene Design-Presets unter '🎨 Hintergrund, Theme & Konturen': benutzerdefinierte Farben (BG, Vordergrund, Akzent) und das gewählte Hintergrundbild (inkl. Abdunklung, Blur & Deckkraft) lassen sich jetzt unter einem eigenen Namen speichern
- RAM-LRU-Cache (bis 6 Bilder) für Hintergrundbilder eingebaut – schnelles Hin- und Herschalten zwischen gespeicherten Designs mit verschiedenen Bildern läuft sofort ohne erneutes Laden von der Festplatte

### v0.65
- Startet ab sofort immer direkt in der neuen Optik ohne Start-Auswahlfenster und ohne anfänglichen Layout-Sprung (FOUC-frei)
- Wechsel zum alten (klassischen) Layout nur noch gezielt über '⚙ Einstellungen & Werkzeuge' für die laufende Sitzung möglich – der nächste Start öffnet automatisch wieder im neuen Design
- Unnötigen Code entfernt (Start-Auswahlfenster, Start-Abfrage-Logik, verwaiste Hilfsfunktionen & ungenutztes CSS/JS) und Layout-Wechsel im Render-Pfad optimiert

### v0.64
- Spieler-Suche um Corehalla-URL-Import erweitert: eingefügte Corehalla- & Stats-Links werden automatisch in die Brawlhalla-ID umgewandelt und direkt geladen
- Neuer 1-Klick-Button '🌐 Corehalla' direkt neben der Suche (kopiert eingegebenen Namen automatisch in die Zwischenablage und öffnet Corehalla im Standardbrowser)
- Leaderboard-API-Diagnose & Fehler-Transparenz: testet automatisch alternative API-v1-Parameter mit 5-Minuten-Fehltreffer-Cooldown (kein unnötiger Request-Spam) und zeigt bei Fehlschlag den echten HTTP-Statuscode an

### v0.63
- Aktivitätsleiste oben rechts erweitert: Statusmeldungen (z. B. beim Elo-Sync) werden vollständig angezeigt statt abgeschnitten
- Einstellungen-Fenster weiter aufgeräumt & neues Ranked-Einrichtungs-Pop-up bei neu angelegten Accounts mit empfohlener Brawlhalla-ID-Eingabe oder direktem Verweis auf den ✏-Stift
- Alle Unterfenster aus den Einstellungen (Hintergrund & Konturen, Import/Export, Patchnotes, Elo-Stift) im neuen, breiten 2-Spalten-Kachel-Design mit größerer Schrift vereinheitlicht
- Animierte Konturen jetzt automatisch auch auf allen geöffneten Fenstern & Dialogen (Stats, Match-Details, Einstellungen, OBS, Handy usw.)
- Kachel-Raster im Hintergrund bei eigenem Hintergrundbild deaktiviert & Match-Details zeigen bei nicht abrufbarem Gegner-Rang sauber 'Unranked' statt Fehlercodes
- Generelle Bugfixes

### v0.62
- Quellenangabe aus dem Rang-Hover-Tooltip entfernt
- Einstellungen-Fenster ('⚙ Einstellungen & Werkzeuge') optisch neu gestaltet: breiteres 2-Spalten-Kachel-Layout, größere Schrift & moderner Toggle-Switch

### v0.61
- Originales rotierendes Konturen-Design als 100 % GPU-beschleunigte Animation neu umgesetzt – gleichmäßiger & drastisch sparsamer
- Neue Live-Regler unter 'Hintergrund, Theme & Konturen': Geschwindigkeit, Weichzeichner (Glow-Blur) & Rahmendicke inkl. kurzem Verbrauchshinweis unter jedem Regler

### v0.58
- Automatische Energiespar-Pause der Animationen bei minimiertem oder verdecktem Fenster
- Unnötige technische Hinweise aus Oberfläche & Fenstertiteln entfernt

### v0.57
- Spieler-Suche KPI-Karten zentriert & vergrößert sowie einheitliche Ausrichtung aller Dashboard-KPI-Karten

### v0.56
- Spieler-Suche ('🔍 Suchen') mit originalen Ranked-Bannern (inkl. Mini-Bannern in den Such-Kandidaten)
- Generelle Bugfixes

### v0.55
- Alle 32 originalen Brawlhalla-Ranked-Banner (Tin 0–5 bis Valhallan) direkt offline im Tracker eingebettet – automatischer Sub-Tier-Wechsel bei jedem Elo-Sync oder Match

### v0.53
- Neuer Glassmorphism-Hover-Tooltip am Rang-Symbol mit Rang, exakter Elo, goldenen Balken (0–5) und Rest-Elo bis zum nächsten Sub-Tier & Haupt-Rang
- Generelle Bugfixes

### v0.51
- Ranked-Elo-Graph über die volle Breite mit farbigen Rang-Schwellenwerten links und Rangnamen auf den Linien
- Dynamische Rang-Farbe und großes Rang-Emblem im Elo-Kasten oben rechts

### v0.50
- Neues Account-Fenster unter ⋯ (Account anlegen, wechseln, löschen & Auto-Accountwechsel) und eigenes Einstellungen-Fenster unter ⚙
- Generelle Bugfixes

### v0.49
- Neues Layout (Variante 1): linke Seitenleiste mit Klappfunktion, schlanke Topbar, gerahmte Hauptfläche, 4 veredelte KPI-Karten & vereintes 'Verlauf | Log'-Panel rechts

### v0.47
- Generelle Bugfixes

### v0.46
- Balken-Graph (Wins vs. Losses) mit ganzzahliger Y-Achse & interaktivem Maus-Hover-Tooltip überarbeitet
- Generelle Bugfixes

### v0.45
- Ranked-Elo-Graph mit einheitlicher 50er-/100er-Elo-Staffelung, interaktivem Punkt-Hover-Tooltip & Peak-Markierung

### v0.44
- Aktiver OBS-Elo-Watchdog für automatischen Live-Abgleich während des Streams
- Generelle Bugfixes

### v0.43
- Brawlhalla API v1 Transport mit HTTP/2, Keep-Alive, zentraler Anfrage-Warteschlange & 10-Minuten-Spieler-Cache beschleunigt
- Generelle Bugfixes

### v0.42
- OBS Overlay kompakter gestaltet (340 × 180 px, feste 2:1-Form) mit einheitlicher W/L-Schriftgröße

### v0.41
- Neues OBS Stream-Overlay (lokale Browserquelle unter http://127.0.0.1:5055/obs) mit Transparenz, Session-Tracking, 5 Esports-Presets & eigenem '🎥 OBS'-Steuerungsfenster

### v0.40
- Neuer Reiter '⚔️ Custom 1v1' mit sauberer Trennung von Unranked 1v1 & eigenem Account-Stats-Filter
- Generelle Bugfixes

### v0.39
- Generelle Bugfixes

### v0.38
- Hybrid Handy-App (PWA + PC-Companion) über den 📱 Handy-Button mit scannbarem QR-Code, Live-Session, Spielersuche & Offline-Cache

### v0.36
- Offizielle Legenden-IDs direkt von Brawlhalla API v1 mit lokalem Cache
- Generelle Bugfixes

### v0.34
- Neuer Reiter '🔍 Spieler suchen': Gegner per Name oder Brawlhalla-ID suchen inkl. Ranked-Stats, Top-Legenden & Head-to-Head-Bilanz

### v0.32
- Gegner-Elo & Rang in der Match-Detail-Übersicht ergänzt
- Generelle Bugfixes

### v0.31
- Keyloser Brawlhalla v1 API-Sync (nur Brawlhalla ID nötig, kein API-Key mehr) & automatischer Elo-Sync nach jedem Ranked-Match

### v0.30
- Zeitraum-Tabelle zeigt den neuesten Tag/Woche/Monat immer ganz oben

### v0.29
- Generelle Bugfixes

### v0.27
- Update-Log (Patchnotes) über den 📖-Button eingebaut

### v0.26
- Animierte Konturen per Stufen-Regler (0–4) & Deckkraft (10–100 %) passend zum aktiven Theme

### v0.25
- Neues Account-Stats-Fenster (3:0/2:0/1:0, Main-Helden, Win-Streak, Ø Dauer, Beste Maps)

### v0.24
- Hybrid-Farbdatenbank (40+ Farben), ✏ Farbe-Button im Detailfenster & Import/Export für Mappings

### v0.23
- Schnellstart-Launcher, 68× schnelleres Replay-Decoding & schlankere UI-Updates

### v0.22
- Unschärfe-Regler (Blur) & Deckkraft-Regler für die Graphen-Boxen

### v0.21
- Korrektur jederzeit nutzbar, kopierbares Match-Log & eigenes Hintergrundbild (PNG/JPG) mit Abdunklung

### v0.20
- Umstellung auf moderne Desktop-Oberfläche mit Custom-Farben
