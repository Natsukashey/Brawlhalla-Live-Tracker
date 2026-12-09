"""Statische Referenz-Tabellen & Patchnotes für den Brawlhalla Live-Tracker.
Ausgelagert aus app/brawlhalla_live_tracker.py für schnellere Wartung und kleinere Hauptdatei.
"""

BUILTIN_THEME_PRESETS = (
    {
        "id": "builtin_lanterns",
        "name": "Lanterns",
        "custom_bg": "#000000",
        "custom_fg": "#330a0a",
        "custom_accent": "#b87d00",
        "bg_image_path": "preset://lanterns.jpg",
        "bg_image_dim": 60,
        "chart_blur": 6,
        "chart_opacity": 47,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
    {
        "id": "builtin_darkheart_petra",
        "name": "Darkheart Petra",
        "custom_bg": "#000000",
        "custom_fg": "#330a0a",
        "custom_accent": "#731717",
        "bg_image_path": "preset://darkheart_petra.jpg",
        "bg_image_dim": 65,
        "chart_blur": 3,
        "chart_opacity": 47,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
    {
        "id": "builtin_blue_rem",
        "name": "Blue Rem",
        "custom_bg": "#000000",
        "custom_fg": "#164fac",
        "custom_accent": "#43c6fe",
        "bg_image_path": "preset://blue_rem.jpg",
        "bg_image_dim": 65,
        "chart_blur": 10,
        "chart_opacity": 12,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
    {
        "id": "builtin_green_nature",
        "name": "Green Nature",
        "custom_bg": "#000000",
        "custom_fg": "#0e3300",
        "custom_accent": "#02ca0f",
        "bg_image_path": "preset://green_nature.jpg",
        "bg_image_dim": 60,
        "chart_blur": 6,
        "chart_opacity": 47,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
    {
        "id": "builtin_purple_night",
        "name": "Purple Night",
        "custom_bg": "#000000",
        "custom_fg": "#21023b",
        "custom_accent": "#9614db",
        "bg_image_path": "preset://purple_night.jpg",
        "bg_image_dim": 60,
        "chart_blur": 6,
        "chart_opacity": 47,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
    {
        "id": "builtin_campfire_winter",
        "name": "Campfire Winter",
        "custom_bg": "#000000",
        "custom_fg": "#291500",
        "custom_accent": "#dd8508",
        "bg_image_path": "preset://campfire_winter.jpg",
        "bg_image_dim": 50,
        "chart_blur": 6,
        "chart_opacity": 47,
        "modal_opacity": 10,
        "modal_blur": 20,
    },
)

CHANGELOG_ENTRIES = [
    {
        "version": "v0.93",
        "tag": "Aktuell",
        "changes": [
            'Spielersuche deutlich zuverlässiger: Die Brawlhalla-API meldet Spieler oft nur kurzzeitig als „nicht gefunden“ (404) oder antwortet mit Serverfehlern (502). Der Tracker versucht es jetzt selbst mehrmals mit wachsender Pause, statt sofort aufzugeben.',
            'Automatischer Neuversuch mit Countdown: Klappt es trotzdem nicht, versucht die Suche es sichtbar noch bis zu 3-mal (nach 3, 6 und 12 Sekunden). Du musst nicht mehr zwischen den Seiten hin- und herwechseln. Eine neue Suche bricht die Wiederholung sofort ab.',
            'Kein „gemerkter“ Fehler mehr: Ein „nicht gefunden“ wurde bisher 3 Minuten lang gespeichert, sodass auch erneutes Anklicken scheiterte. Jetzt nur noch 20 Sekunden – und ein Neuversuch prüft immer live.',
            'Unvollständige Profile werden ergänzt: Fehlen die allgemeinen Stats (nur Ranked geladen), lädt der Tracker sie automatisch nach. Der Spielername wird notfalls aus deinen Matches übernommen statt „Player #…“ anzuzeigen.',
            'Mehr gespeicherte Profile: Bis zu 150 zuletzt angesehene Spieler bleiben gespeichert. Bei einer API-Störung wird so öfter der letzte bekannte Stand angezeigt.',
            'Übersetzung: Fehler- und Statusmeldungen der Spielersuche erscheinen jetzt auch auf Englisch.'
        ]
    },
    {
        "version": "v0.92",
        "tag": "",
        "changes": [
            'Startfehler behoben: Bei manchen Nutzern startete die heruntergeladene EXE nicht (Fehlermeldung mit „Python.Runtime.dll“). Ursache: Windows blockiert Programmdateien aus heruntergeladenen ZIPs. Der Tracker hebt diese Sperre für seine eigenen Dateien jetzt beim Start selbst auf.',
            'Hilfreichere Fehlermeldung: Falls der Start trotzdem scheitert, erklärt die Meldung jetzt genau, was zu tun ist: Rechtsklick auf die ZIP → Eigenschaften → „Zulassen“ → neu entpacken.'
        ]
    },
    {
        "version": "v0.91",
        "tag": "",
        "changes": [
            'Erkennung über die Brawlhalla-ID: Wenn im Profil deine Brawlhalla-ID eingetragen ist, erkennt dich der Tracker in den Replays jetzt auch dann, wenn der Profilname nicht genau deinem Ingame-Namen entspricht (z. B. ein Buchstabe zu wenig) oder du deinen Namen geändert hast. Das gilt für neue Matches und für den Import alter Matches.',
            'Alte Matches in den Einstellungen: Unter ⚙ Einstellungen gibt es jetzt die Kachel „📥 Alte Matches übernehmen“ – damit kannst du alte Replays jederzeit von Hand importieren.',
            'Sprachauswahl: Die Sprach-Knöpfe zeigen jetzt „DE“ und „ENG“ statt Flaggen (Windows zeigt Flaggen-Emojis nur als Buchstaben an).',
            'Klarerer Hinweis: Findet der Import dich nicht, erklärt der Hinweis jetzt, dass du den Namen prüfen oder die Brawlhalla-ID eintragen kannst.'
        ]
    },
    {
        "version": "v0.90",
        "tag": "",
        "changes": [
            'Update-Hinweis: Beim Start prüft der Tracker, ob es auf GitHub eine neuere Version gibt. Wenn ja, erscheint ein Fenster mit den Neuerungen und einem Button zur Download-Seite. Mit „Später“ fragt er beim nächsten Start wieder, mit „Diese Version überspringen“ erst bei der übernächsten Version.',
            'Abschaltbar: Unter ⚙ Einstellungen → „🔄 Updates“ kannst du die Prüfung beim Start ausschalten oder mit „Jetzt prüfen“ selbst nachsehen.',
            'Datenschutz: Dabei wird nur die neueste Versionsnummer bei GitHub abgefragt – es werden keine Spielerdaten verschickt. Ohne Internet startet der Tracker ganz normal.'
        ]
    },
    {
        "version": "v0.89",
        "tag": "",
        "changes": [
            'Startet auf Englisch: Der Tracker startet jetzt standardmäßig auf Englisch. Deutsch kannst du jederzeit unter ⚙ Einstellungen → „🌐 Sprache / Language“ einstellen – die Wahl bleibt gespeichert.',
            'Handy-App entfernt: Die Handy-App ist nicht mehr Teil des Trackers. Der Code liegt archiviert im Ordner `archive/mobile_companion`. Der Tracker öffnet dadurch einen Netzwerk-Port weniger.',
            'Englische README: Neue Datei `README.md` erklärt alle Funktionen auf Englisch (für GitHub).',
            'GitHub-Releases im eigenen Ordner: Beim Bauen eines GitHub-Releases landen ZIP, Prüfsumme und Release-Text jetzt gesammelt in `release\\Github`. Release-Text und Kurz-Anleitung im ZIP sind dabei auf Englisch.'
        ]
    },
    {
        "version": "v0.88",
        "tag": "",
        "changes": [
            'Tracker auf Englisch: Unter ⚙ Einstellungen → „🌐 Sprache / Language“ kannst du zwischen Deutsch und Englisch wechseln. Die Umstellung passiert sofort, ohne Neustart.',
            'Gilt überall: Die gewählte Sprache wird gespeichert und gilt auch für die Handy-App und das OBS-Overlay.',
            'Schon beim ersten Start wählbar: Im Willkommens-Fenster oben rechts kannst du direkt per 🇩🇪 / 🇬🇧 die Sprache wählen.',
            'Hinweis: Diese Anleitung und die Patchnotes bleiben auf Deutsch.'
        ]
    },
    {
        "version": "v0.87",
        "tag": "",
        "changes": [
            'Import-Angebot erscheint zuverlässig: Neue Nutzer werden jetzt gefragt, nachdem sie ihr Profil angelegt haben. Vorher konnte die Frage ausbleiben, weil der Tracker zu früh nachgesehen hat oder noch kein Profil existierte.',
            'Kein Durcheinander mit anderen Fenstern: Das Import-Fenster wartet, bis die Profil-Einrichtung oder andere Fenster geschlossen sind.',
            '„Später“ und „Nein, danke“: „Später“ fragt beim nächsten Start erneut, „Nein, danke“ nicht mehr. Über „📥 Alte Matches übernehmen“ im Replay-Fenster geht es immer.',
            'Sicherer Import: Ein doppelter Klick startet den Import nicht zweimal, und auch wenn der Tracker mitten im Import geschlossen wird, bleibt deine Match-Liste richtig sortiert.'
        ]
    },
    {
        "version": "v0.86",
        "tag": "",
        "changes": [
            'Alte Matches werden jetzt richtig erkannt: Der Import hat fälschlich gemeldet, dass du in deinen Replays nicht vorkommst, wenn deine neuesten Replays keine 1v1-Matches waren (z. B. 2v2). Jetzt prüft der Tracker jedes Replay einzeln.',
            'Ehrlichere Zahlen: Die Auswahl zählt nur noch echte 1v1-Matches, in denen du mitspielst. Was nicht übernommen wird, steht darunter, z. B. „312 Replays ohne 1v1 (2v2, Brawlball, Zuschauen)“.'
        ]
    },
    {
        "version": "v0.85",
        "tag": "",
        "changes": [
            'Alte Matches übernehmen: Beim ersten Start bietet der Tracker jetzt an, deine bisherigen Replays zu übernehmen – wahlweise die letzten 7 Tage, die letzten 30 Tage, nur den aktuellen Patch oder alle Replays der aktuellen Spielversion. Ein Fortschrittsbalken zeigt, wie weit der Import ist. Später geht das jederzeit über „📥 Alte Matches übernehmen“ im Replay-Fenster. Replays älterer Spielversionen und Replays ohne dich (z. B. von einem anderen Account) werden übersprungen, bereits gespeicherte Matches nicht doppelt übernommen.'
        ]
    },
    {
        "version": "v0.84",
        "tag": "",
        "changes": [
            "Clan-Rang und Clan-XP: Neben dem Clan-Namen siehst du jetzt auch den Rang des Spielers im Clan (👑 Anführer, ⭐ Offizier, Mitglied oder 🌱 Rekrut) und seine Clan-XP samt Zuwachs dieser Woche. Das Clan-Abzeichen leuchtet in der Farbe des Rangs. Fährst du mit der Maus darüber, öffnet sich wie beim Rang-Wappen ein Infofenster mit Rang-Leiste, Clan-XP, Wochen-Zuwachs und seit wann er im Clan ist. Das gilt für dein eigenes Profil, für gesuchte Spieler und in der Handy-App."
        ]
    },
    {
        "version": "v0.83",
        "tag": "",
        "changes": [
            "Clans aller Spieler sichtbar: Bei jedem gesuchten Spieler siehst du jetzt seinen Clan – im Suchen-Tab und in der Handy-App.",
            "Waffen-Statistik bei gesuchten Gegnern: Unter den Legenden eines gesuchten Spielers steht jetzt, welche Waffen er am meisten spielt, mit welcher er den meisten Schaden macht und mit welcher die meisten KOs. So weißt du vor dem Match, worauf du dich einstellen musst.",
            "Auch bei Corehalla-Profilen und in der Handy-App: Spieler, die nur über Corehalla gefunden werden, haben jetzt ebenfalls Waffen-Werte, und die Handy-App zeigt bei gesuchten Spielern Clan und Top-Waffen."
        ]
    },
    {
        "version": "v0.82",
        "tag": "",
        "changes": [
            "Overlay und Handy-App arbeiten sparsamer: Wenn gerade kein Match läuft, rechnen OBS-Overlay und Handy-App nicht mehr ständig alles neu. Das schont deinen PC, gerade beim Streamen.",
            "Handy bleibt gekoppelt: Wenn du in der Handy-App „Cache & Offline-Daten leeren“ drückst, bleibt die Kopplung erhalten – kein erneutes Scannen mehr nötig.",
            "Zuverlässigeres Account-Level: Ist Corehalla kurz nicht erreichbar, wartet der Tracker ein paar Minuten, statt es immer wieder zu versuchen.",
            "Schneller und kleiner: Legenden werden schneller erkannt, und das Download-Paket ist rund 30 % kleiner. Alle Rang-Banner sind weiterhin eingebaut.",
            "Update-Protokoll im Paket: Die Datei CHANGELOG.md enthält alle technischen Details zu jeder Version – für alle, die es genau wissen wollen."
        ]
    },
    {
        "version": "v0.81",
        "tag": "",
        "changes": [
            "Neue Waffen-Statistik: Im Reiter '⚔️ Waffen' der Account-Stats siehst du, mit welchen Waffen du am meisten spielst, wie oft du damit gewinnst, wie lange du sie in der Hand hattest und wie viel Schaden und KOs du damit machst – plus deine besten Waffen-Kombis und gegen welche Waffen du dich am schwersten tust",
            "Stances zeigen jetzt die echten Werte: statt 'Super Stance #3' z. B. 'Super-Verteidigung (+2 DEF) – STR 5 · DEX 7 · DEF 5 · SPD 5', für alle Legenden und alle Stances (normal, Super, Challenge)",
            "Account-Level korrigiert: Die Brawlhalla-API zeigt bei manchen Accounts ein veraltetes Level. Für dein eigenes Profil holt der Tracker das richtige Level jetzt über Corehalla; bei anderen Spielern markiert ein Sternchen Level, die nur aus der API stammen",
            "Waffen im OBS-Overlay: Die Stream-Karte wechselt weich zwischen Siege/Niederlagen mit Elo, deiner meistgespielten Waffe der Session und deinen Top 3 Waffen – nach jedem Match springt sie sofort zurück auf Siege/Niederlagen. In den OBS-Einstellungen wählbar: Rotation, feste Waffen-Zeile oder aus, dazu die Wechselzeit (4–30 Sekunden) und eine eigene Waffen-Karte als zweite Browserquelle",
            "Handy-App geschützt: Nur Handys, die den QR-Code am PC gescannt haben, sehen deine Daten. Bereits gekoppelte Handys müssen den QR-Code einmal neu scannen",
            "Richtige Legenden-Namen auch ohne Internet: Die eingebaute Legenden-Liste ist auf dem Stand der offiziellen Brawlhalla-Daten (inkl. Morgwyn, Qinghua & Baobao, Aurus, Rupture)"
        ]
    },
    {
        "version": "v0.80",
        "tag": "",
        "changes": [
            "Die Spieler-Suche findet mehr Spieler: Kennt die offizielle Brawlhalla-API einen Spieler nicht, holt der Tracker Profil und Ranked-Elo automatisch von Corehalla",
            "Schneller und weniger Fehlermeldungen: Bei nicht gefundenen Spielern wartet der Tracker nicht mehr mehrere Sekunden, andere Abfragen laufen parallel weiter, und bei zu vielen Anfragen macht er kurz Pause statt weiter zu fragen",
            "Regionaler Rang im Profil: Neben dem weltweiten Rang siehst du auch deinen Rang in deiner Region (z. B. EU)",
            "Spieler-Karte auch ohne Online-Daten: Liefert kein Dienst etwas, zeigt die Suche, was der Tracker aus deinen eigenen Matches weiß (Name, ID, Bilanz gegen dich, gespielte Legenden, letzte Matches) plus Link zum Corehalla-Profil",
            "Ruhigere Elo-Aktualisierung: Nach Ranked-Matches und im OBS-Overlay fragt der Tracker die Elo seltener und gezielter ab"
        ]
    },
    {
        "version": "v0.79",
        "tag": "",
        "changes": [
            "Elo- & Profil-Suche für Unranked-Gegner grundlegend repariert & beschleunigt: Match-Details zeigen jetzt auch bei Unranked-Gegnern immer den '🔍 Profil'-Button (lädt direkt Level, Gesamt-Spiele, K/D, Top-Legenden & Head-to-Head über die Replay-ID)",
            "Kein unnötiger Ranked-Leaderboard-Spam mehr bei Unranked-Gegnern: bestätigte Unranked-Antworten werden zwischengespeichert (0 ms beim erneuten Öffnen) und sauber von kurzzeitigen API-Fehlern (429/Timeout) getrennt",
            "Neuer lokaler Smart-Spieler-Index für die Profil-Suche: findet bekannte Unranked- & Ranked-Spieler sofort per (Teil-)Name über alle eigenen Profile, alle gespeicherten Matches, den Spieler-Cache sowie den BrawlhallaReplays-Ordner (inkl. 2v2/Custom-Replays)"
        ]
    },
    {
        "version": "v0.78",
        "tag": "",
        "changes": [
            "Neues Multi-Auflösungs-Icon (app/icon.ico, 16×16 bis 256×256) fest integriert für jede gebaute .exe, Fenster/Taskleiste, build_exe.bat und automatische Explorer-Verknüpfungen"
        ]
    },
    {
        "version": "v0.77",
        "tag": "",
        "changes": [
            "Public Release in build_exe.bat mit Ziel-Auswahl: [1] Genereller Download (ohne Plattform) und [2] GitHub Release (inkl. SHA256SUMS & Release-Text)"
        ]
    },
    {
        "version": "v0.76",
        "tag": "",
        "changes": [
            "Neuer EXE- & Public-Release-Builder mit Live-Fortschrittsbalken ('Progress 1/100' bis '100/100'), Privatdaten-Check, kurzer LIESMICH.txt und Weitergabe-Fixes für fremde PCs"
        ]
    },
    {
        "version": "v0.75",
        "tag": "",
        "changes": [
            "build_exe.bat komplett repariert: relative Pfade mit --specpath auf saubere absolute Pfade umgestellt (behebt 'Unable to find cache/app/ui'), unescapetes '&' im echo-Befehl entfernt und fehlende Windows-WebView-Hooks (--collect-all clr_loader, pythonnet & Edge/WinForms-Imports) ergänzt",
            "Schnelleres & robusteres Bauen: erkennt automatisch 'python' und den Windows-Launcher 'py -3' (ignoriert den leeren Microsoft-Store-Stub), installiert fehlende Pakete nur bei Bedarf statt jedes Mal neu upzugraden und prüft, ob BrawlhallaLiveTracker.exe noch geöffnet ist",
            "start_tracker.bat ebenfalls auf die verbesserte Python-/py-Launcher-Erkennung umgestellt"
        ]
    },
    {
        "version": "v0.74",
        "tag": "",
        "changes": [
            "Neues Erststart-Pop-up zur Account-Erstellung mit klarem Hinweis auf den echten Brawlhalla Ingame-Namen und optionalem Feld für Brawlhalla ID oder Corehalla-Link (inkl. sofortigem Hintergrund-Elo-Sync)"
        ]
    },
    {
        "version": "v0.73",
        "tag": "",
        "changes": [
            "Start-Ladefix für Campfire Winter & alle Hintergrundbilder: aktives Bild wird direkt im ersten Start-Status mitgeliefert inkl. Selbstheilung veralteter Desktop-Pfade und schnellem Baseline-JPEG-Laden"
        ]
    },
    {
        "version": "v0.72",
        "tag": "",
        "changes": [
            "3 neue vorinstallierte Designs ergänzt: Green Nature, Purple Night und Campfire Winter (insgesamt 6 Designs) mit Campfire Winter als Erststart-Standard",
            "Automatisches Merken geöffneter/geschlossener Bereiche in den Hintergrund-Optionen (bg_acc_open) ohne Chart-Neuzeichnen"
        ]
    },
    {
        "version": "v0.71",
        "tag": "",
        "changes": [
            "Vorinstallierte Designs Lanterns, Darkheart Petra & Blue Rem mit abgestimmter Fenster-Optik (10 % Deckkraft, 20 px Blur) aktualisiert",
            "'⭐ Gespeicherte Designs' und '✨ Animierte Konturen' standardmäßig aufgeklappt"
        ]
    },
    {
        "version": "v0.70",
        "tag": "",
        "changes": [
            "Hintergrund-Einstellungen als platzsparende einklappbare Bereiche mit Live-Status-Badges umgebaut",
            "Neuer zentraler Bereich '🪟 Fenster-Optik (Einstellungen, OBS, Handy)' für Deckkraft & Hintergrund-Blur aller Pop-up-Fenster inkl. 1-Klick-Sync und entferntem doppeltem Backdrop-Blur"
        ]
    },
    {
        "version": "v0.69",
        "tag": "",
        "changes": [
            "Unschärfe- (Blur) und Deckkraft-Regler steuern einheitlich Graphen, Verlauf/Log, die 4 oberen KPI-Kästchen sowie Such-Karten über eine zentrale CSS-Variable (--panel-blur)"
        ]
    },
    {
        "version": "v0.68",
        "tag": "",
        "changes": [
            "Grafischen Bug bei der Hintergrund-Abdunklung behoben (100 % gleichmäßige Abdunklung über das gesamte Fenster inkl. linker unterer Ecke & rechter Seite)",
            "Sortierte Ordnerstruktur (app/, data/, cache/, exports/) mit automatischer Migration beim Start"
        ]
    },
    {
        "version": "v0.67",
        "tag": "",
        "changes": [
            "Eigene gespeicherte Designs unter '🎨 Hintergrund, Theme & Konturen' als visuelle Vorschau-Kästchen im 2-Spalten-Raster überarbeitet: jedes Kästchen zeigt jetzt das echte Vorschau-Bild des gespeicherten Hintergrunds (oder den passenden 3-Farben-Verlauf), den Namen und das vollständige Farb-Schema (BG, Vordergrund, Akzent)",
            "On-Demand-Thumbnail-Pipeline mit doppeltem RAM-LRU-Cache (Backend + Frontend): Miniatur-Vorschaubilder (~3 KB) werden erst beim Öffnen des Hintergrund-Fensters geladen und gecacht – 0 Byte Zusatzlast im normalen Tracker-Betrieb"
        ]
    },
    {
        "version": "v0.66",
        "tag": "",
        "changes": [
            "Eigene Design-Presets unter '🎨 Hintergrund, Theme & Konturen': benutzerdefinierte Farben (BG, Vordergrund, Akzent) und das gewählte Hintergrundbild (inkl. Abdunklung, Blur & Deckkraft) lassen sich jetzt unter einem eigenen Namen speichern",
            "RAM-LRU-Cache (bis 6 Bilder) für Hintergrundbilder eingebaut – schnelles Hin- und Herschalten zwischen gespeicherten Designs mit verschiedenen Bildern läuft sofort ohne erneutes Laden von der Festplatte"
        ]
    },
    {
        "version": "v0.65",
        "tag": "",
        "changes": [
            "Startet ab sofort immer direkt in der neuen Optik ohne Start-Auswahlfenster und ohne anfänglichen Layout-Sprung (FOUC-frei)",
            "Wechsel zum alten (klassischen) Layout nur noch gezielt über '⚙ Einstellungen & Werkzeuge' für die laufende Sitzung möglich – der nächste Start öffnet automatisch wieder im neuen Design",
            "Unnötigen Code entfernt (Start-Auswahlfenster, Start-Abfrage-Logik, verwaiste Hilfsfunktionen & ungenutztes CSS/JS) und Layout-Wechsel im Render-Pfad optimiert"
        ]
    },
    {
        "version": "v0.64",
        "tag": "",
        "changes": [
            "Spieler-Suche um Corehalla-URL-Import erweitert: eingefügte Corehalla- & Stats-Links werden automatisch in die Brawlhalla-ID umgewandelt und direkt geladen",
            "Neuer 1-Klick-Button '🌐 Corehalla' direkt neben der Suche (kopiert eingegebenen Namen automatisch in die Zwischenablage und öffnet Corehalla im Standardbrowser)",
            "Leaderboard-API-Diagnose & Fehler-Transparenz: testet automatisch alternative API-v1-Parameter mit 5-Minuten-Fehltreffer-Cooldown (kein unnötiger Request-Spam) und zeigt bei Fehlschlag den echten HTTP-Statuscode an"
        ]
    },
    {
        "version": "v0.63",
        "tag": "",
        "changes": [
            "Aktivitätsleiste oben rechts erweitert: Statusmeldungen (z. B. beim Elo-Sync) werden vollständig angezeigt statt abgeschnitten",
            "Einstellungen-Fenster weiter aufgeräumt & neues Ranked-Einrichtungs-Pop-up bei neu angelegten Accounts mit empfohlener Brawlhalla-ID-Eingabe oder direktem Verweis auf den ✏-Stift",
            "Alle Unterfenster aus den Einstellungen (Hintergrund & Konturen, Import/Export, Patchnotes, Elo-Stift) im neuen, breiten 2-Spalten-Kachel-Design mit größerer Schrift vereinheitlicht",
            "Animierte Konturen jetzt automatisch auch auf allen geöffneten Fenstern & Dialogen (Stats, Match-Details, Einstellungen, OBS, Handy usw.)",
            "Kachel-Raster im Hintergrund bei eigenem Hintergrundbild deaktiviert & Match-Details zeigen bei nicht abrufbarem Gegner-Rang sauber 'Unranked' statt Fehlercodes",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.62",
        "tag": "",
        "changes": [
            "Quellenangabe aus dem Rang-Hover-Tooltip entfernt",
            "Einstellungen-Fenster ('⚙ Einstellungen & Werkzeuge') optisch neu gestaltet: breiteres 2-Spalten-Kachel-Layout, größere Schrift & moderner Toggle-Switch"
        ]
    },
    {
        "version": "v0.61",
        "tag": "",
        "changes": [
            "Originales rotierendes Konturen-Design als 100 % GPU-beschleunigte Animation neu umgesetzt – gleichmäßiger & drastisch sparsamer",
            "Neue Live-Regler unter 'Hintergrund, Theme & Konturen': Geschwindigkeit, Weichzeichner (Glow-Blur) & Rahmendicke inkl. kurzem Verbrauchshinweis unter jedem Regler"
        ]
    },
    {
        "version": "v0.58",
        "tag": "",
        "changes": [
            "Automatische Energiespar-Pause der Animationen bei minimiertem oder verdecktem Fenster",
            "Unnötige technische Hinweise aus Oberfläche & Fenstertiteln entfernt"
        ]
    },
    {
        "version": "v0.57",
        "tag": "",
        "changes": [
            "Spieler-Suche KPI-Karten zentriert & vergrößert sowie einheitliche Ausrichtung aller Dashboard-KPI-Karten"
        ]
    },
    {
        "version": "v0.56",
        "tag": "",
        "changes": [
            "Spieler-Suche ('🔍 Suchen') mit originalen Ranked-Bannern (inkl. Mini-Bannern in den Such-Kandidaten)",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.55",
        "tag": "",
        "changes": [
            "Alle 32 originalen Brawlhalla-Ranked-Banner (Tin 0–5 bis Valhallan) direkt offline im Tracker eingebettet – automatischer Sub-Tier-Wechsel bei jedem Elo-Sync oder Match"
        ]
    },
    {
        "version": "v0.53",
        "tag": "",
        "changes": [
            "Neuer Glassmorphism-Hover-Tooltip am Rang-Symbol mit Rang, exakter Elo, goldenen Balken (0–5) und Rest-Elo bis zum nächsten Sub-Tier & Haupt-Rang",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.51",
        "tag": "",
        "changes": [
            "Ranked-Elo-Graph über die volle Breite mit farbigen Rang-Schwellenwerten links und Rangnamen auf den Linien",
            "Dynamische Rang-Farbe und großes Rang-Emblem im Elo-Kasten oben rechts"
        ]
    },
    {
        "version": "v0.50",
        "tag": "",
        "changes": [
            "Neues Account-Fenster unter ⋯ (Account anlegen, wechseln, löschen & Auto-Accountwechsel) und eigenes Einstellungen-Fenster unter ⚙",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.49",
        "tag": "",
        "changes": [
            "Neues Layout (Variante 1): linke Seitenleiste mit Klappfunktion, schlanke Topbar, gerahmte Hauptfläche, 4 veredelte KPI-Karten & vereintes 'Verlauf | Log'-Panel rechts"
        ]
    },
    {
        "version": "v0.47",
        "tag": "",
        "changes": [
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.46",
        "tag": "",
        "changes": [
            "Balken-Graph (Wins vs. Losses) mit ganzzahliger Y-Achse & interaktivem Maus-Hover-Tooltip überarbeitet",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.45",
        "tag": "",
        "changes": [
            "Ranked-Elo-Graph mit einheitlicher 50er-/100er-Elo-Staffelung, interaktivem Punkt-Hover-Tooltip & Peak-Markierung"
        ]
    },
    {
        "version": "v0.44",
        "tag": "",
        "changes": [
            "Aktiver OBS-Elo-Watchdog für automatischen Live-Abgleich während des Streams",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.43",
        "tag": "",
        "changes": [
            "Brawlhalla API v1 Transport mit HTTP/2, Keep-Alive, zentraler Anfrage-Warteschlange & 10-Minuten-Spieler-Cache beschleunigt",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.42",
        "tag": "",
        "changes": [
            "OBS Overlay kompakter gestaltet (340 × 180 px, feste 2:1-Form) mit einheitlicher W/L-Schriftgröße"
        ]
    },
    {
        "version": "v0.41",
        "tag": "",
        "changes": [
            "Neues OBS Stream-Overlay (lokale Browserquelle unter http://127.0.0.1:5055/obs) mit Transparenz, Session-Tracking, 5 Esports-Presets & eigenem '🎥 OBS'-Steuerungsfenster"
        ]
    },
    {
        "version": "v0.40",
        "tag": "",
        "changes": [
            "Neuer Reiter '⚔️ Custom 1v1' mit sauberer Trennung von Unranked 1v1 & eigenem Account-Stats-Filter",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.39",
        "tag": "",
        "changes": [
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.38",
        "tag": "",
        "changes": [
            "Hybrid Handy-App (PWA + PC-Companion) über den 📱 Handy-Button mit scannbarem QR-Code, Live-Session, Spielersuche & Offline-Cache"
        ]
    },
    {
        "version": "v0.36",
        "tag": "",
        "changes": [
            "Offizielle Legenden-IDs direkt von Brawlhalla API v1 mit lokalem Cache",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.34",
        "tag": "",
        "changes": [
            "Neuer Reiter '🔍 Spieler suchen': Gegner per Name oder Brawlhalla-ID suchen inkl. Ranked-Stats, Top-Legenden & Head-to-Head-Bilanz"
        ]
    },
    {
        "version": "v0.32",
        "tag": "",
        "changes": [
            "Gegner-Elo & Rang in der Match-Detail-Übersicht ergänzt",
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.31",
        "tag": "",
        "changes": [
            "Keyloser Brawlhalla v1 API-Sync (nur Brawlhalla ID nötig, kein API-Key mehr) & automatischer Elo-Sync nach jedem Ranked-Match"
        ]
    },
    {
        "version": "v0.30",
        "tag": "",
        "changes": [
            "Zeitraum-Tabelle zeigt den neuesten Tag/Woche/Monat immer ganz oben"
        ]
    },
    {
        "version": "v0.29",
        "tag": "",
        "changes": [
            "Generelle Bugfixes"
        ]
    },
    {
        "version": "v0.27",
        "tag": "",
        "changes": [
            "Update-Log (Patchnotes) über den 📖-Button eingebaut"
        ]
    },
    {
        "version": "v0.26",
        "tag": "",
        "changes": [
            "Animierte Konturen per Stufen-Regler (0–4) & Deckkraft (10–100 %) passend zum aktiven Theme"
        ]
    },
    {
        "version": "v0.25",
        "tag": "",
        "changes": [
            "Neues Account-Stats-Fenster (3:0/2:0/1:0, Main-Helden, Win-Streak, Ø Dauer, Beste Maps)"
        ]
    },
    {
        "version": "v0.24",
        "tag": "",
        "changes": [
            "Hybrid-Farbdatenbank (40+ Farben), ✏ Farbe-Button im Detailfenster & Import/Export für Mappings"
        ]
    },
    {
        "version": "v0.23",
        "tag": "",
        "changes": [
            "Schnellstart-Launcher, 68× schnelleres Replay-Decoding & schlankere UI-Updates"
        ]
    },
    {
        "version": "v0.22",
        "tag": "",
        "changes": [
            "Unschärfe-Regler (Blur) & Deckkraft-Regler für die Graphen-Boxen"
        ]
    },
    {
        "version": "v0.21",
        "tag": "",
        "changes": [
            "Korrektur jederzeit nutzbar, kopierbares Match-Log & eigenes Hintergrundbild (PNG/JPG) mit Abdunklung"
        ]
    },
    {
        "version": "v0.20",
        "tag": "",
        "changes": [
            "Umstellung auf moderne Desktop-Oberfläche mit Custom-Farben"
        ]
    }
]

BRAWLHALLA_LEGENDS = {
    3: "Bödvar", 4: "Cassidy", 5: "Orion", 6: "Lord Vraxx", 7: "Gnash",
    8: "Queen Nai", 9: "Lucien", 10: "Hattori", 11: "Sir Roland", 12: "Scarlet",
    13: "Thatch", 14: "Ada", 15: "Sentinel", 16: "Teros", 17: "Red Raptor",
    18: "Ember", 19: "Brynn", 20: "Asuri", 21: "Barraza", 22: "Ulgrim",
    23: "Azoth", 24: "Koji", 25: "Diana", 26: "Jhala", 27: "Loki",
    28: "Kor", 29: "Wu Shang", 30: "Val", 31: "Ragnir", 32: "Cross",
    33: "Mirage", 34: "Nix", 35: "Mordex", 36: "Yumiko", 37: "Artemis",
    38: "Caspian", 39: "Sidra", 40: "Xull", 41: "Isaiah", 42: "Kaya",
    43: "Jiro", 44: "Lin Fei", 45: "Zariel", 46: "Rayman", 47: "Dusk",
    48: "Fait", 49: "Thor", 50: "Petra", 51: "Vector", 52: "Volkov",
    53: "Onyx", 54: "Jaeyun", 55: "Mako", 56: "Magyar", 57: "Reno",
    58: "Munin", 59: "Arcadia", 60: "Ezio", 61: "Seven", 62: "Thea",
    63: "Tezca", 64: "Vivi", 65: "Imugi", 66: "King Zuva", 67: "Priya",
    68: "Ransom", 69: "Lady Vera", 70: "Rupture", 71: "Aurus", 72: "Qinghua & Baobao",
    73: "Morgwyn"
}

BRAWLHALLA_MAPS = {
    1: "Twilight Grove", 2: "Shipwreck Falls", 3: "Thundergard Stadium",
    4: "Blackguard Keep", 5: "Mammoth Fortress", 6: "The Great Hall",
    7: "The Enigma", 8: "King's Pass", 9: "Titan's End", 10: "Small Brawlhaven",
    11: "Small Grumpy Temple", 12: "Small Twilight Grove", 13: "Small King's Pass",
    14: "Small Thundergard Stadium", 15: "Small Blackguard Keep",
    16: "Small Fangwild", 17: "Small Enigma", 18: "Miami Dome",
    20: "Apocalypse", 21: "Demonisle", 22: "Crystal Temple",
    23: "Small Galvan Prime", 24: "Spirit Realm", 25: "Plains of Passage",
    42: "Small Fortress of Lions", 95: "Small Enigma",
    135: "Demon Island", 229: "Small Terminus"
}

BRAWLHALLA_COLORS = {
    0: ("Standard", "#94a3b8"),
    1: ("Blau", "#3b82f6"),
    2: ("Gelb", "#eab308"),
    3: ("Grün", "#22c55e"),
    4: ("Braun", "#a16207"),
    5: ("Lila", "#a855f7"),
    6: ("Orange", "#f97316"),
    7: ("Cyan", "#06b6d4"),
    8: ("Sunset", "#fb7185"),
    9: ("Grau", "#9ca3af"),
    10: ("Pink", "#ec4899"),
    11: ("Rot", "#ef4444"),
    12: ("Weiß", "#f8fafc"),
    13: ("Schwarz", "#18181b"),
    14: ("Winter Holiday", "#bae6fd"),
    15: ("Lovestruck", "#f43f5e"),
    16: ("Community Colors", "#38bdf8"),
    17: ("Skyforged", "#60a5fa"),
    18: ("Goldforged", "#facc15"),
    19: ("Lucky Clover", "#16a34a"),
    20: ("Heatwave", "#fb923c"),
    21: ("Haunting", "#c084fc"),
    22: ("Home Team", "#e11d48"),
    23: ("Charged OG", "#84cc16"),
    24: ("Soul Fire", "#2dd4bf"),
    25: ("Synthwave", "#e879f9"),
    26: ("Gala", "#f1f5f9"),
    27: ("Esports v1", "#38bdf8"),
    28: ("Frozen Forest", "#67e8f9"),
    29: ("Verdant Bloom", "#4ade80"),
    30: ("Coat of Lions", "#fbbf24"),
    31: ("Exalted Lion", "#f59e0b"),
    32: ("Esports v2", "#fb923c"),
    33: ("Community Colors v2", "#22d3ee"),
    34: ("Starlight", "#818cf8"),
    35: ("Willow Leaves", "#34d399"),
    36: ("Esports v3", "#a855f7"),
    37: ("Bifrost", "#c084fc"),
    38: ("Esports v4", "#f59e0b"),
    39: ("Raven's Honor", "#a78bfa"),
    40: ("Armada", "#64748b"),
    41: ("Pact of Poison", "#84cc16"),
    42: ("Esports v5", "#ef4444"),
    43: ("Art Deco", "#fcd34d"),
    63: ("Battle Pass / Event", "#c084fc")
}

# In Brawlhalla hängt die Reihenfolge der Stance-Slots (1..4 = Normal, 5..8 = Super Stances) von der jeweiligen Legende ab.
# Slot 0 ist immer Standard (Base), Slot 9 ist Challenge Stance (-2 auf alle Stats).
STANCE_CHOICES = [
    "Angriff (+STR)",
    "Geschick (+DEX)",
    "Verteidigung (+DEF)",
    "Tempo (+SPD)",
    "Super Angriff (+2 STR)",
    "Super Geschick (+2 DEX)",
    "Super Verteidigung (+2 DEF)",
    "Super Tempo (+2 SPD)",
    "Challenge Stance (-2 Alle)"
]

# Exakte Stance-Daten aller Legenden aus dem offiziellen Brawlhalla-Wiki (Template:LegendStancesRowByName), Stand 03.12.2026.
# Format: Name | Basis STR,DEX,DEF,SPD | normale Stance nimmt von (für STR,DEX,DEF,SPD) | Super-Stance nimmt von | Freischalt-Level normal | Freischalt-Level super
# Kürzel: s=STR, d=DEX, f=DEF, p=SPD.
# Im Replay ist der Stance-Slot nach Freischalt-Reihenfolge sortiert: 1-4 = normale Stances (Level 3/4/6/8),
# 5-8 = Super-Stances (Level 11/13/15/17), 9 = Challenge-Stance (Level 40), 0 = Basis.
# (Geprüft mit echten Replays: Morgwyn Slot 5 = Super-DEF, Val Slot 1 = STR, Jaeyun Slot 2 = DEX.)
_LEGEND_STANCE_RAW = """
Bödvar|6,6,5,5|dfps|df,fp,sp,sd|8,6,4,3|17,15,13,11
Cassidy|6,8,4,4|psdf|dd,sp,sd,df|6,8,3,4|15,17,11,13
Orion|4,6,6,6|fpds|df,sp,dp,sf|3,6,8,4|11,15,17,13
Lord Vraxx|4,8,4,6|dpsf|dp,fp,sd,dd|3,8,4,6|11,17,13,15
Gnash|7,3,5,7|psdf|fp,sp,pp,df|8,3,4,6|17,11,13,15
Queen Nai|7,4,8,3|dpsf|df,ss,sp,sf|6,4,8,3|15,13,17,11
Hattori|4,6,4,8|fspd|fp,pp,dp,sd|4,6,3,8|13,15,11,17
Sir Roland|5,5,8,4|psdf|ff,sp,sd,df|4,6,8,3|13,15,17,11
Scarlet|8,5,5,4|fpds|df,ss,dp,sf|8,4,6,3|17,13,15,11
Thatch|7,5,3,7|dfps|dp,fp,sp,ss|6,4,3,8|15,13,11,17
Ada|6,7,3,6|fpds|df,sp,dp,sd|4,8,3,6|13,17,11,15
Sentinel|5,4,7,6|dfps|ff,fp,sp,sd|4,3,8,6|13,11,17,15
Lucien|3,5,6,8|psdf|fp,pp,sd,df|3,4,6,8|11,13,15,17
Teros|8,3,6,5|fspd|fp,sf,dp,sd|8,3,6,4|17,11,15,13
Brynn|5,5,5,7|dpsf|dp,fp,sd,sf|4,3,6,8|13,11,15,17
Asuri|4,7,5,6|dpsf|dp,fp,sd,sf|3,8,4,6|11,17,13,15
Barraza|6,4,8,4|dpsf|df,fp,ss,sf|6,4,8,3|15,13,17,11
Ember|6,6,3,7|fspd|fp,sp,dp,sd|4,6,3,8|13,15,11,17
Azoth|7,5,6,4|fpds|df,sp,sd,sf|8,4,6,3|17,13,15,11
Koji|5,8,4,5|fpds|dp,sf,dd,sd|4,8,3,6|13,17,11,15
Ulgrim|6,3,7,6|pfsd|dp,ff,sp,sf|6,3,8,4|15,11,17,13
Diana|5,6,5,6|pfsd|dp,sf,sp,df|3,6,4,8|11,15,13,17
Jhala|7,7,3,5|psdf|dd,sp,sd,df|6,8,3,4|15,17,11,13
Kor|6,5,7,4|dpsf|dp,sf,sd,ff|6,4,8,3|15,13,17,11
Wu Shang|5,7,5,5|dfps|df,fp,sp,sd|3,8,6,4|11,17,15,13
Val|4,5,6,7|psdf|fp,sp,sd,df|3,4,6,8|11,13,15,17
Ragnir|5,6,6,5|fpds|df,sp,dp,sf|3,6,8,4|11,15,17,13
Cross|7,4,6,5|fspd|fp,sf,dp,sd|8,3,6,4|17,11,15,13
Mirage|7,6,4,5|dpsf|fp,sp,sd,sf|8,6,3,4|17,15,11,13
Nix|4,5,7,6|fspd|fp,sf,dp,sd|3,4,8,6|11,13,17,15
Mordex|6,4,5,7|dpsf|dp,fp,sd,sf|4,3,6,8|13,11,15,17
Yumiko|4,7,4,7|dpsf|dp,fp,sd,sf|3,8,4,6|11,17,13,15
Artemis|5,5,4,8|fspd|fp,pp,dp,sd|4,6,3,8|13,15,11,17
Caspian|7,5,4,6|pfsd|dp,sf,sp,df|8,4,3,6|17,13,11,15
Sidra|6,4,6,6|psdf|df,fp,sp,sf|8,3,4,6|13,11,17,15
Xull|9,4,5,4|fpds|fp,ss,sd,df|8,4,6,3|17,11,13,15
Kaya|4,4,7,7|dfps|df,sp,dp,sf|4,3,8,6|17,13,15,11
Isaiah|5,6,7,4|dfps|df,sf,sp,sd|4,3,8,6|13,11,17,15
Jiro|5,7,3,7|dpsf|dp,ss,sd,sf|3,8,4,6|11,17,13,15
Lin Fei|3,8,4,7|dpsf|dp,pp,dd,sf|6,8,4,3|11,17,13,15
Zariel|7,4,7,4|fpds|df,sp,sd,sf|8,4,6,3|11,15,17,13
Rayman|5,5,6,6|fspd|fp,sf,dp,sd|3,4,8,6|11,13,17,15
Dusk|6,7,4,5|dpsf|dp,fp,sd,sf|8,6,3,4|17,15,11,13
Fait|7,4,4,7|pfsd|dp,ss,sp,df|8,4,3,6|17,13,11,15
Thor|6,4,7,5|pfsd|dp,sf,sp,ss|6,3,8,4|15,11,17,13
Petra|8,4,4,6|fspd|fp,ss,dp,sd|8,3,6,4|17,11,15,13
Vector|5,4,6,7|dpsf|dp,fp,pp,sf|4,3,6,8|13,11,15,17
Volkov|4,8,6,4|dfps|df,sf,sp,dd|3,8,6,4|11,17,15,13
Onyx|5,4,8,5|pfsd|df,fp,dp,sf|3,8,4,6|15,11,17,13
Jaeyun|6,5,5,6|dfps|df,fp,sp,sd|6,4,3,8|15,13,11,17
Mako|6,4,4,8|fspd|df,sp,pp,ss|4,6,3,8|13,15,11,17
Magyar|5,4,9,4|dfps|ff,sf,sp,sd|3,8,6,4|13,11,17,15
Reno|4,7,6,5|dfps|df,sp,dd,ff|3,8,6,4|11,17,15,13
Munin|5,6,4,7|fspd|fp,sf,dp,sd|4,6,3,8|13,15,11,17
Arcadia|7,7,4,4|fpds|fp,ss,dd,sd|6,3,4,8|15,17,13,11
Ezio|5,7,4,6|fpds|df,sp,dp,dd|4,8,3,6|13,17,11,15
Tezca|7,5,5,5|dfps|df,sp,dp,sf|8,6,4,3|17,15,13,11
Thea|4,6,3,9|dpsf|dp,sp,pp,sf|3,8,4,6|13,11,15,17
Red Raptor|6,6,4,6|dfps|df,sp,dp,sd|6,4,3,8|15,13,11,17
Loki|4,8,5,5|dfps|dd,fp,sp,sd|3,8,6,4|11,17,15,13
Seven|7,3,8,4|pfsd|ff,sf,sp,df|6,3,8,4|15,11,17,13
Vivi|6,5,4,7|dfps|df,fp,sp,sd|6,4,3,8|15,13,11,17
Imugi|8,3,8,3|dspf|df,ff,sp,ss|4,3,8,6|13,11,17,15
King Zuva|8,4,6,4|fspd|fp,sf,ss,sd|8,3,6,4|17,11,15,13
Priya|4,6,5,7|pfsd|dp,sf,pp,df|3,6,4,8|11,15,13,17
Ransom|7,4,3,8|dfps|df,sp,pp,ss|6,4,3,8|15,13,11,17
Lady Vera|3,7,8,4|fpds|df,sp,dp,ff|3,6,8,4|11,15,17,13
Rupture|9,3,5,5|fspd|fp,sf,ss,sd|8,3,6,4|17,11,15,13
Aurus|6,6,6,4|dfps|df,sf,sp,sd|6,4,3,8|15,13,17,11
Qinghua & Baobao|5,4,5,8|dpsf|dp,sp,pp,sf|4,3,6,8|13,11,15,17
Morgwyn|5,8,3,6|fpds|dd,sp,dp,sf|4,8,3,6|13,17,11,15
"""

DEFAULT_LEGEND_STANCES = {
    "73": {  # Morgwyn
        "1": "Verteidigung (+DEF)"
    }
}

DEFAULT_SKIN_MAPPINGS = {
    "0": "Base Skin"
}

# Einheitliche Waffennamen (API-Schreibweisen wie "Katar", "Fists", "RocketLance", "Boots" -> Anzeigename)
_WEAPON_ALIASES = {
    "hammer": "Hammer", "sword": "Sword", "blasters": "Blasters", "pistol": "Blasters", "pistols": "Blasters",
    "rocketlance": "Rocket Lance", "lance": "Rocket Lance", "spear": "Spear",
    "katar": "Katars", "katars": "Katars", "axe": "Axe", "bow": "Bow",
    "fists": "Gauntlets", "gauntlets": "Gauntlets", "gauntlet": "Gauntlets",
    "scythe": "Scythe", "cannon": "Cannon", "orb": "Orb", "greatsword": "Greatsword",
    "boots": "Battle Boots", "battleboots": "Battle Boots", "chakram": "Chakram",
}

# Reserve-Tabelle (Legenden-ID -> Waffe 1, Waffe 2) aus api.brawlhalla.com/v1/static/legends, Stand 03.12.2026.
# Wird nur genutzt, wenn der Legenden-Abgleich mit der API noch nicht gelaufen ist. Neue Legenden kommen automatisch über die API.
LEGEND_WEAPONS_FALLBACK_RAW = {
    3: ("Hammer", "Sword"), 4: ("Pistol", "Hammer"), 5: ("RocketLance", "Spear"), 6: ("RocketLance", "Pistol"),
    7: ("Hammer", "Spear"), 8: ("Spear", "Katar"), 9: ("Katar", "Pistol"), 10: ("Sword", "Spear"),
    11: ("RocketLance", "Sword"), 12: ("Hammer", "RocketLance"), 13: ("Sword", "Pistol"), 14: ("Pistol", "Spear"),
    15: ("Hammer", "Katar"), 16: ("Axe", "Hammer"), 17: ("Boots", "Orb"), 18: ("Bow", "Katar"),
    19: ("Axe", "Spear"), 20: ("Katar", "Sword"), 21: ("Axe", "Pistol"), 22: ("Axe", "RocketLance"),
    23: ("Bow", "Axe"), 24: ("Bow", "Sword"), 25: ("Bow", "Pistol"), 26: ("Axe", "Sword"),
    27: ("Katar", "Scythe"), 28: ("Fists", "Hammer"), 29: ("Fists", "Spear"), 30: ("Fists", "Sword"),
    31: ("Katar", "Axe"), 32: ("Pistol", "Fists"), 33: ("Scythe", "Spear"), 34: ("Scythe", "Pistol"),
    35: ("Scythe", "Fists"), 36: ("Bow", "Hammer"), 37: ("RocketLance", "Scythe"), 38: ("Fists", "Katar"),
    39: ("Cannon", "Sword"), 40: ("Cannon", "Axe"), 41: ("Cannon", "Pistol"), 42: ("Spear", "Bow"),
    43: ("Sword", "Scythe"), 44: ("Katar", "Cannon"), 45: ("Fists", "Bow"), 46: ("Fists", "Axe"),
    47: ("Spear", "Orb"), 48: ("Scythe", "Orb"), 49: ("Hammer", "Orb"), 50: ("Fists", "Orb"),
    51: ("RocketLance", "Bow"), 52: ("Axe", "Scythe"), 53: ("Fists", "Cannon"), 54: ("Sword", "Greatsword"),
    55: ("Katar", "Greatsword"), 56: ("Hammer", "Greatsword"), 57: ("Pistol", "Orb"), 58: ("Bow", "Scythe"),
    59: ("Spear", "Greatsword"), 60: ("Sword", "Orb"), 61: ("Spear", "Cannon"), 62: ("Boots", "RocketLance"),
    63: ("Boots", "Fists"), 64: ("Boots", "Pistol"), 65: ("Axe", "Greatsword"), 66: ("Hammer", "Boots"),
    67: ("Chakram", "Sword"), 68: ("Chakram", "Bow"), 69: ("Chakram", "Scythe"), 70: ("Katar", "RocketLance"),
    71: ("Chakram", "Spear"), 72: ("Orb", "Cannon"), 73: ("Greatsword", "Fists")
}

BACKGROUND_THEMES = {
    "default": {
        "name": "Default (Original)",
        "bg_main": "#0f172a",
        "bg_mode": "#162032",
        "bg_panel": "#1e293b",
        "bg_card": "#1e293b",
        "bg_sub": "#0f172a",
        "bg_btn": "#334155",
        "border": "#334155",
        "accent": "#38bdf8",
        "active_btn": "#3b82f6",
        "active_btn_end": "#1d4ed8",
        "active_btn_text": "#ffffff",
        "text_main": "#f8fafc",
        "text_muted": "#94a3b8",
        "motif": "none"
    },
    "deep_blue_arena": {
        "name": "Deep Blue Arena (Blau)",
        "bg_main": "#071124",
        "bg_mode": "#0a1730",
        "bg_panel": "#0d1b36",
        "bg_card": "#102242",
        "bg_sub": "#08142b",
        "bg_btn": "#172d54",
        "border": "#1d4ed8",
        "accent": "#38bdf8",
        "active_btn": "#2563eb",
        "active_btn_end": "#1e40af",
        "active_btn_text": "#ffffff",
        "text_main": "#f8fafc",
        "text_muted": "#93c5fd",
        "motif": "arena"
    },
    "small_big_world": {
        "name": "Small Big World (Map-Farben)",
        "bg_main": "#061923",
        "bg_mode": "#092330",
        "bg_panel": "#0c2d3e",
        "bg_card": "#10384d",
        "bg_sub": "#071e2a",
        "bg_btn": "#15465e",
        "border": "#0284c7",
        "accent": "#2dd4bf",
        "active_btn": "#0ea5e9",
        "active_btn_end": "#0369a1",
        "active_btn_text": "#ffffff",
        "text_main": "#f0f9ff",
        "text_muted": "#7dd3fc",
        "motif": "sky"
    },
    "demonisle": {
        "name": "Demonisle (Map-Farben)",
        "bg_main": "#140609",
        "bg_mode": "#1f090e",
        "bg_panel": "#260c12",
        "bg_card": "#2e1017",
        "bg_sub": "#19080c",
        "bg_btn": "#451621",
        "border": "#b91c1c",
        "accent": "#f87171",
        "active_btn": "#dc2626",
        "active_btn_end": "#991b1b",
        "active_btn_text": "#ffffff",
        "text_main": "#fff1f2",
        "text_muted": "#fda4af",
        "motif": "demon"
    },
    "custom": {
        "name": "Custom (Eigene Farben)",
        "bg_main": "#0b132b",
        "bg_mode": "#111d3d",
        "bg_panel": "#1c2541",
        "bg_card": "#1c2541",
        "bg_sub": "#0b132b",
        "bg_btn": "#2b3759",
        "border": "#3a506b",
        "accent": "#5bc0be",
        "active_btn": "#3a86ff",
        "active_btn_end": "#2563eb",
        "active_btn_text": "#ffffff",
        "text_main": "#f8fafc",
        "text_muted": "#a8b2d1",
        "motif": "arena"
    }
}
