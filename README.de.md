# MicroGlow Relay

**Drittanbieter-Modelle in Codex und Claude Code nutzen.**

Ein lokales KI-Modell-Gateway für Windows. Relay lauscht auf `127.0.0.1:4141` und lässt
Codex (OpenAI Responses) und Claude Code (Anthropic Messages) über einen lokalen
Endpunkt auf Modelle von Drittanbietern zugreifen – protokolltreu, mit Wiederholungen
und Kanal-Failover im Hintergrund.

[![Plattform](https://img.shields.io/badge/platform-Windows%20x64-4a5a68?style=flat-square)](#plattform-und-voraussetzungen)
[![Lizenz](https://img.shields.io/badge/license-Apache--2.0-4a5a68?style=flat-square)](LICENSE)
[![Sprachen](https://img.shields.io/badge/interface-8%20languages-4a5a68?style=flat-square)](#oberflache)
[![Version](https://img.shields.io/badge/version-1.5-4a5a68?style=flat-square)](CHANGELOG.md)

[![Stars](https://img.shields.io/github/stars/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/stargazers)
[![Downloads](https://img.shields.io/github/downloads/mazda6hk-coder/MicroGlow-Relay/total?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases)
[![Neueste Version](https://img.shields.io/github/v/release/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **Deutsch** · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)

<img src="docs/images/social-preview-1280x640.png" alt="MicroGlow Relay — Drittanbieter-Modelle in Codex und Claude Code" width="100%">

## Warum Relay

**Integration, die nicht im Weg steht.** Ein Schalter schreibt die Konfiguration für
Codex und Claude Code, legt vorher eine Sicherung an, erkennt Änderungen von außen und
stellt beim Beenden den Client wieder her. `~/.codex/config.toml` und
`~/.claude/settings.json` müssen Sie nicht von Hand bearbeiten.

**Störungen werden abgefangen.** Vor Beginn der Antwort wird jeder Kanal wiederholt
(bis zu zwei Versuche; bei HTTP 500 bis zu drei). Scheitert ein Kanal, wird er 60
Sekunden abgekühlt, und Relay kann – solange noch nichts an den Client gesendet wurde –
gewichtet auf einen anderen Kanal wechseln. Ein bereits gestarteter Stream wird nie
erneut abgespielt.

**Trip Token.** Zwei unabhängige Zwischensummen, wie die Fahrtmesser im Auto. Jede hat
einen Bereich (Alle / Codex / Claude), lässt sich benennen, kann mit 10 Sekunden
Rückgängig zurückgesetzt werden und wird beim Zurücksetzen ins Fahrtenbuch geschrieben.
Der Gesamtkilometerstand wird nie zurückgesetzt.

## Schnellstart

1. **Relay installieren und starten.** Das Windows-Setup installiert nach
   `C:\Program Files\MicroGlow Relay` und benötigt Administratorrechte. Die portable
   Version läuft aus jedem Ordner.
2. **Anbieter und Modelle hinzufügen.** Auf der Seite **Modelle** Basis-URL und API-Key
   eintragen, dann einen oder mehrere Modellnamen hinzufügen. Es gibt keine voreingestellten
   Modelle.
3. **Client-Integration aktivieren.** Unter **Clients / Einrichtung** Codex und/oder
   Claude Code einschalten und den Client neu starten. Relay schreibt die Konfiguration,
   der Client nutzt danach `http://127.0.0.1:4141`.

Beenden Sie Relay über das Tray-Menü (nicht durch Schließen des Fensters), damit die
Client-Konfiguration beim Beenden wiederhergestellt wird.

## So funktioniert es

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img alt="Codex und Claude Code verbinden sich mit dem lokalen Relay-Gateway, das Protokolle übersetzt und an Cloud-Anbieter, offizielle APIs oder lokale Modelle weiterleitet" src="docs/images/how-it-works-light.png">
</picture>

**Eingehende Protokolle**

| Endpunkt | Zweck |
|---|---|
| `POST /v1/responses` | OpenAI Responses (von Codex genutzt) |
| `POST /v1/messages` | Anthropic Messages (von Claude Code genutzt) |
| `POST /v1/messages/count_tokens` | Lokale Schätzung, kein Upstream-Aufruf |
| `GET /v1/models` | Konfigurierte Modelle |
| `GET /health` | Liveness und Version, ohne Token |

**Upstream-Protokolle:** OpenAI Chat Completions, OpenAI Responses und Anthropic
Messages. Unterstützt werden unter anderem DeepSeek, Zhipu, Moonshot, SiliconFlow,
Ollama, OpenAI, Anthropic und eigene Relays.

**Treu, wo es zählt:** Streaming, Tool-Aufrufe (auch parallel), Reasoning-/Thinking-
Blöcke, Bildeingaben und Prompt-Caching-Felder werden je nach Upstream durchgereicht
oder übersetzt. `count_tokens` ist eine lokale Schätzung (JSON-Zeichen / 4), keine
Zählung des Anbieters.

## Trip Token

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/trip-token-dark.png">
  <img alt="Trip Token A und B mit den Bereichen Alle, Codex und Claude sowie einem Gesamtkilometerstand" src="docs/images/trip-token-light.png">
</picture>

- **A und B** sind zwei unabhängige Zwischensummen. Jede behält ihren eigenen Bereich
  (Alle / Codex / Claude); ein Wechsel des Bereichs ändert die Ansicht, nicht die Daten.
- Die Zeitmessung beginnt mit der ersten Anfrage nach einem Reset, nicht im Moment des
  Zurücksetzens. Ohne Anfragen steht dort „noch nicht gestartet".
- **Zurücksetzen** löscht nur diese Zwischensumme und kann 10 Sekunden lang rückgängig
  gemacht werden. War sie nicht null, wird der Reset mit Name, Bereich, Start-/Endzeit,
  Tokens, Anfragezahl und Aufteilung pro Modell ins Fahrtenbuch geschrieben.
- **Der Gesamtkilometerstand wird nie zurückgesetzt.** Er ist die Summe seit Installation
  und von Resets auf A oder B unberührt.

Alle Zahlen in den Screenshots sind Demodaten.

## Datenschutz und Sicherheit

- **Kein Konto.** Relay läuft lokal; Einstellungen und Nutzungsdaten bleiben auf diesem
  Rechner.
- **Zugangsdaten.** API-Keys und das lokale Zugriffstoken sind in Relays eigenen
  Einstellungen mit Windows DPAPI verschlüsselt. Damit Codex und Claude Code sich
  verbinden können, wird das lokale Token im Klartext in deren eigene Konfigurationsdateien
  geschrieben – deren Format verlangt ein wörtliches Token.
- **Anfrage- und Antwortinhalte werden nicht gespeichert.** Das lokale Nutzungsprotokoll
  enthält Metadaten: Zeitpunkt, Anbieter, Modell, Status, Dauer, Input-/Output- und
  Cache-Token, Kanalindex und einen redigierten Upstream-Fehlerauszug (auf 800 Zeichen
  gekürzt).
- **Reasoning-Text wird lokal zwischengespeichert**, bis zu 7 Tage (maximal 2000 Einträge),
  damit mehrstufige Tool-Aufrufe weiterlaufen. Der Cache enthält Reasoning-Text, nicht den
  Rest der Unterhaltung.
- **Lokaler Zugriff.** Das Gateway bindet nur an `127.0.0.1`, verlangt
  `Authorization: Bearer <token>` auf allen Endpunkten außer `/health` und lehnt Anfragen
  mit `Origin`-Header ab.
- **Anonyme Statistik ist opt-in und standardmäßig aus.** Nach Zustimmung lädt Relay beim
  normalen Beenden einmal täglich einen aggregierten Batch hoch. Er enthält Zählungen und
  Token-Summen pro Anbieter/Modell – keine Prompts, Antworten, Endpunkt-URLs, Dateien oder
  Keys. Der Client sendet kein IP-Feld und keinen Ländercode. Eine Netzwerkverbindung
  offenbart dem Empfänger zwangsläufig die Quelladresse; der Telemetrie-Server nutzt sie
  kurzzeitig zur Länderbestimmung und speichert die Roh-IP nicht als Statistikfeld.
- **Update-Prüfungen sind standardmäßig an.** Kurz nach dem Start und danach höchstens
  einmal pro Kalendertag, gegen die GitHub-Release-API mit Rückfall auf die Projektwebsite.
  Update-Anfragen enthalten keine Installations-ID, Modellkonfiguration, Zugangsdaten,
  Gesprächsinhalte oder Nutzungsstatistik. Eine neue Version wird automatisch geladen und
  per Prüfsumme verifiziert; die Installation erfordert immer Ihre Aktion. Update-Prüfungen
  sind von der Statistik-Einwilligung unabhängig.
- **Das Setup ist nicht codesigniert.** Windows zeigt möglicherweise einen
  SmartScreen-Hinweis. Vergleichen Sie die veröffentlichte SHA-256.

Volltexte: [Datenschutzerklärung](docs/PRIVACY-POLICY.md),
[Nutzungsvereinbarung](docs/USER-AGREEMENT.md).

## Plattform und Voraussetzungen

- **Windows x64.** Das Setup ist 64-Bit und benötigt Administratorrechte; es installiert
  nach `C:\Program Files\MicroGlow Relay`. Die Anwendung nutzt Qt 6.11 und setzt Windows 10
  oder neuer voraus.
- **8 Oberflächensprachen:** 简体中文, 繁體中文, English, Deutsch, 日本語, ไทย, Español,
  한국어. Das Setup selbst ist nur Englisch/Vereinfachtes Chinesisch.
- **8 Skins:** Frühling, Sommer, Herbst, Winter, jeweils mit Tag- und Nachtpalette.
  Standard ist Frühling, Tag.
- **Linux (Vorschau).** Jede Version bringt ein `.deb` und einen eigenständigen ELF-Build.
  Es sind Vorschau-Builds: noch nicht mit dem gleichen Regressionstest wie Windows
  abgedeckt, und sie benötigen einen entsperrten Systemschlüsselbund (Secret Service) für
  API-Keys. Der hier veröffentlichte Quellcode ist die Windows-Anwendung; der Linux-Build
  stammt aus einem separaten, noch nicht veröffentlichten Baum.

## Aus dem Quellcode bauen

Voraussetzungen: Windows, Python 3.11 oder neuer.

```powershell
python -m venv work\venv
work\venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt
work\venv\Scripts\python.exe runapp.py
```

Smoke-Test, Unit-Tests und Paketierung:

```powershell
work\venv\Scripts\python.exe runapp.py --smoke-test --data-dir work\smoke-data
work\venv\Scripts\python.exe -m unittest discover -s tests -v
.\build-app.ps1
```

`build-app.ps1` baut mit PyInstaller onefile; der Dateiname stammt aus `VERSION` in
`src/storage.py` (einzige Versionsquelle). `build-installer.ps1` benötigt Inno Setup 6.

Hinweis: Einige UI-Tests in `tests/test_ui3.py` enthalten veraltete Assertions und können
die vollständige Build-Pipeline stoppen; das ist ein bekanntes Problem, kein Hinweis auf
Ihre Änderung.

## FAQ

**Stellt Relay Modelle oder API-Keys bereit?**
Nein. Sie nutzen Ihren eigenen Anbieter-Account oder ein lokales Modell.

**Brauche ich ein Konto oder Abo?**
Relay hat kein eigenes Konto. Es verbindet die von Ihnen konfigurierten Endpunkte; die
Nutzung dieser Dienste unterliegt deren Bedingungen.

**Warum gibt es beim ersten Start kein Modell?**
Es gibt keine Voreinstellungen. Fügen Sie auf der Seite Modelle mindestens einen Anbieter
und ein Modell hinzu.

**Anfragen schlagen fehl – was prüfen?**
Basis-URL, API-Key, Guthaben und den exakten Modellnamen. Für Claude Code muss die Base URL
die Host-Wurzel ohne `/v1` sein.

**Wo liegen meine Daten?**
Die installierte Version nutzt `%LOCALAPPDATA%\MicroGlow Relay\data`. Aus dem Quellcode
ist es `data` im Projektordner; `--data-dir` überschreibt das.

**Warum warnt Windows vor dem Installer?**
Er ist noch nicht codesigniert. Prüfen Sie die veröffentlichte Prüfsumme.

**Wird Linux unterstützt?**
Ein Vorschau-`.deb` und ein ELF-Build erscheinen mit jeder Version, sind aber noch nicht
auf dem Regressionsniveau von Windows und benötigen einen entsperrten Secret-Service-
Schlüsselbund. Hier wird der Windows-Quellcode veröffentlicht; der Linux-Baum ist noch
nicht in diesem Repository.

## Roadmap

Geplant, nicht veröffentlicht. Hier aufgeführt, damit niemand einen Plan für ein Feature
hält:

- Modellübergreifende Fortsetzung von Sitzungen.
- Linux-Regressionstests und Veröffentlichung des Linux-Quellbaums in diesem Repository.
- Codesignatur für das Setup.
- Überprüfung der LGPL-Paketierung (siehe `THIRD_PARTY_NOTICES.md`).

## Lizenz, Marken und Artwork

- Quellcode: **Apache License 2.0** — [LICENSE](LICENSE), [NOTICE](NOTICE).
- Saisonale Illustrationen, Skin-Artwork, Icons und Marketingbilder: **CC BY-NC-ND 4.0**,
  getrennt vom Code — [ARTWORK-LICENSE.md](ARTWORK-LICENSE.md).
- Namen und Logo sind nicht lizenziert — [TRADEMARKS.md](TRADEMARKS.md).
- Drittanbieter-Komponenten: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

MicroGlow Relay ist ein unabhängiges Projekt und steht in keiner Verbindung zu OpenAI oder
Anthropic. „Codex" und „Claude Code" beschreiben ausschließlich die Client-Kompatibilität;
offizielle Logos werden nicht verwendet.

## Kontakt

- Support: <support@microglow.com.cn>
- Datenschutz: <privacy@microglow.com.cn>
- Sicherheit: <security@microglow.com.cn> (siehe [SECURITY.md](SECURITY.md))
- Website: <https://www.microglow.com.cn/relay>

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **Deutsch** · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)
