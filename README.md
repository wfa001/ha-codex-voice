# Codex Voice für Home Assistant

Codex Voice beantwortet Fragen auf Deutsch und kann dazu ausgewählte Messwerte aus Home Assistant heranziehen. Die Integration passt zwischen die Spracherkennung und die Sprachausgabe eines Assist-Profils. Beide Sprachdienste bleiben frei wählbar.

## Zwei Betriebsarten

| Modus | Welche Fragen kann ich stellen? | Einrichtung |
| --- | --- | --- |
| Standard | „Wie warm ist der Speicher?“ Die Bridge verwendet die ausgewählten Messwerte. | Voreinstellung, siehe unten |
| Agent | „Wie viele Automationen sind eingeschaltet?“ oder „Analysiere im Hintergrund die letzten Läufe der Heizungsautomation.“ | [Lesenden MCP-Zugang auf dem CLI-Server einrichten](AGENT.md) |

Der Agent ist optional. Er kann Daten außerhalb der Sensorauswahl abrufen. Jeder in Hörweite kann Fragen stellen. Lies vor dem Aktivieren die [Datenschutzhinweise zum Agenten](AGENT.md). HACS installiert nur die Integration. Beide Modi verwenden dieselbe HA-Integration und dasselbe Assist-Profil. Der Wechsel erfolgt auf dem CLI-Server.

## Datenschutz und Grenzen im Standardmodus

- Anfangs ist kein Sensor freigegeben. Unter **Geräte & Dienste → Codex Voice → Konfigurieren** kannst du bis zu zehn numerische Sensoren auswählen. Optional sind eigene Bezeichnungen mit Einheit möglich.
- Bei jeder Frage bekommt Codex den erkannten Text sowie alle freigegebenen Zahlen mit Bezeichnung und Zeitstempel. Ohne eigene Bezeichnung werden Anzeigename und Einheit verwendet. Unbekannte Werte werden ausgelassen. Die Verarbeitung über Codex kann Daten an OpenAI übertragen.
- Das Profil bietet keine Schaltaktionen an. Für einen reinen Gesprächsbetrieb die bevorzugte lokale Befehlsausführung in diesem Profil deaktivieren. Ein Aktivierungswort authentifiziert keine Person.
- Der Dienst belegt einen Gesprächskontext. Wechsel von Benutzer, Gespräch oder Gerät sowie mehr als zwei Minuten Pause setzen ihn zurück. Bereits übermittelte Inhalte werden durch das Abwählen eines Sensors nicht rückwirkend gelöscht.

## Installation über HACS

HACS verwaltet die Integration in Home Assistant. Die Codex-Bridge läuft als separater Dienst und wird unabhängig aktualisiert.

1. Sichere Home Assistant und gegebenenfalls den bisherigen Ordner `custom_components/codex_voice`.
2. Öffne in HACS das Menü oben rechts und wähle **Benutzerdefinierte Repositories**. Füge `https://github.com/wfa001/ha-codex-voice` als **Integration** hinzu.
3. Suche in HACS nach **Codex Voice**, lade die Integration herunter und starte Home Assistant neu.
4. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **Codex Voice**. Unter **Konfigurieren** kannst du Messwerte freigeben.

### Wechsel von einer manuellen Installation

Behalte den vorhandenen Integrationseintrag. HACS ersetzt die Dateien im gleichen Ordner. Eigene Änderungen an diesen Dateien können dabei verloren gehen. Prüfe nach dem Neustart die Sensorfreigaben und das Assist-Profil. Eine bereits eingerichtete Bridge kannst du weiterverwenden.

### Aktualisierungen

Installiere Updates in HACS und starte Home Assistant neu. Prüfe anschließend mit einer Textfrage, ob die Bridge antwortet. Bei Problemen stelle den gesicherten Integrationsordner wieder her und starte Home Assistant erneut.

## Wie die Codex-Bridge funktioniert

Die Spracherkennung in Home Assistant macht aus deiner Frage Text. Die Integration ergänzt die freigegebenen Messwerte. Die Bridge holt diese Anfrage über eine dauerhafte WebSocket-Verbindung ab und startet bei der ersten Frage lokal `codex app-server --stdio`. Die Antwort geht als Text über dieselbe Verbindung an Assist zurück. Die Stimme bestimmt die Sprachausgabe deines Assist-Profils.

Die Bridge empfängt kein Mikrofon-Audio. Die Verbindung geht vom CLI-Server zu Home Assistant aus. Auf dem CLI-Server musst du keinen eingehenden Port öffnen. Für die Verarbeitung durch Codex benötigt der Server Zugang zum verwendeten Onlinedienst. Pro Home-Assistant-Instanz kann sich nur eine Bridge anmelden.

## Bridge auf einem eigenen Linux-Server einrichten

Die Beispiele verwenden Bash und für den Dauerbetrieb systemd. Installiere zuerst die HA-Integration und füge sie unter **Geräte & Dienste** hinzu. Die folgenden Befehle laufen auf dem CLI-Server unter einem eigenen Benutzerkonto.

### 1. Codex und Python vorbereiten

Du brauchst Git, Python ab 3.11 mit `venv` und die [Codex CLI](https://developers.openai.com/codex/cli/). Nutze ein separates Benutzerkonto ohne weitere Werkzeuge, Hooks oder private Projekte. Melde Codex unter genau diesem Konto an. Die Bridge verwendet dessen Home-Verzeichnis und startet für Gespräche einen temporären Arbeitsordner. Sie übernimmt keine offene Terminalsitzung.

```bash
python3 --version
command -v codex
codex login
codex login status
codex app-server --help
```

Prüfe, dass die installierte CLI den von `voice.py` verwendeten Aufruf mit `--stdio` unterstützt. Die [App-Server-Schnittstelle](https://developers.openai.com/codex/app-server/) kann sich ändern.

```bash
git clone https://github.com/wfa001/ha-codex-voice.git "$HOME/ha-codex-voice"
cd "$HOME/ha-codex-voice"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Der Klon verwendet zunächst den Standardbranch. Wenn du eine bestimmte Veröffentlichung in HACS gewählt hast, wechsle vor der Paketinstallation auf den zugehörigen Git-Tag.

### 2. Verbindung zu Home Assistant testen

Erstelle im Home-Assistant-Benutzerprofil unter **Sicherheit** ein eigenes langlebiges Zugriffstoken für die Bridge. Der WebSocket-Dienst verlangt derzeit Administratorrechte. Das Token gewährt weitreichenden Zugriff, auch wenn du keine Sensoren freigibst. Speichere es weder im Repository noch in der Shell-Historie. Widerrufe es, wenn du die Bridge außer Betrieb nimmst.

Ersetze die Beispieladresse durch den HTTPS-Host deiner Instanz inklusive eines eventuell benötigten Ports. Der Pfad muss genau `/api/websocket` lauten. Das TLS-Zertifikat muss auf dem Server vertrauenswürdig sein. Bei `ws://` würde das Token im Klartext übertragen. Die Bridge blockiert diese Verbindung, solange du sie nicht ausdrücklich mit `ALLOW_INSECURE_WS=1` erlaubst.

```bash
cd "$HOME/ha-codex-voice"
export HA_WS_URL='wss://ha.example.invalid/api/websocket'
read -rsp 'Home-Assistant-Token: ' HA_TOKEN
echo
HA_TOKEN="$HA_TOKEN" .venv/bin/python bridge.py
unset HA_TOKEN
```

**Codex Voice bereit** bestätigt die Anmeldung an Home Assistant. Erst eine Frage prüft auch die Codex-Anmeldung. Lass den Prozess während des Tests laufen.

### 3. Assist testen

Lege in Home Assistant ein deutsches Assist-Profil mit **Codex Voice** als Konversationsagent an. Wähle deine Spracherkennung und Sprachausgabe. Deaktiviere für diesen Test die bevorzugte lokale Befehlsausführung.

Gib unter **Codex Voice → Konfigurieren** einen Temperatursensor mit der Bezeichnung „Wohnzimmer in Grad Celsius“ frei. Frage im Textdialog dieses Profils „Wie warm ist es im Wohnzimmer?“ und vergleiche die Antwort mit dem Sensorwert. Frage im selben Gespräch innerhalb von zwei Minuten „Und drei Grad mehr?“. Weise das Profil anschließend bei Bedarf deinem Sprachgerät zu.

### 4. Bridge automatisch starten

Beende den Test mit **Strg+C**. Die folgenden Befehle legen eine private Datei außerhalb des Git-Verzeichnisses an. Verwende wieder dasselbe Linux-Konto. Die Datei enthält das Token im Klartext und gehört in keine öffentliche Sicherung.

```bash
umask 077
mkdir -p "$HOME/.config/codex-voice" "$HOME/.config/systemd/user"
read -rsp 'Home-Assistant-Token: ' HA_TOKEN
echo
printf 'HA_WS_URL=%s\nHA_TOKEN=%s\n' 'wss://ha.example.invalid/api/websocket' "$HA_TOKEN" > "$HOME/.config/codex-voice/bridge.env"
unset HA_TOKEN
chmod 600 "$HOME/.config/codex-voice/bridge.env"
```

Ersetze auch hier die Beispieladresse. Speichere den folgenden Inhalt als `~/.config/systemd/user/codex-voice.service`. Ergänze bei Bedarf den Ordner aus `command -v codex` im Suchpfad.

```ini
[Unit]
Description=Codex Voice Bridge

[Service]
WorkingDirectory=%h/ha-codex-voice
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
EnvironmentFile=%h/.config/codex-voice/bridge.env
ExecStart=%h/ha-codex-voice/.venv/bin/python bridge.py
Restart=on-failure
RestartSec=20

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now codex-voice.service
journalctl --user -u codex-voice.service -n 20 --no-pager
```

Für den Start nach einem Neustart ohne interaktive Anmeldung kann ein Administrator mit `loginctl enable-linger BENUTZERNAME` den Benutzerdienst dauerhaft aktivieren. Ersetze den Platzhalter durch das Dienstkonto.

### Wenn die Bridge nicht antwortet

| Beobachtung | Prüfen |
| --- | --- |
| Verbindung fehlgeschlagen | Adresse, Port, Zertifikat, Token und Administratorrechte prüfen. Läuft bereits eine andere Bridge? |
| Bridge bereit, aber die erste Frage scheitert | Codex-Anmeldung, Suchpfad des Dienstes und Internetzugang prüfen. Die Bridge wartet höchstens 28 Sekunden auf eine Antwort. |
| Messwert fehlt | Sensorfreigabe, Bezeichnung und aktuellen numerischen Zustand in Home Assistant prüfen. |
| Ausfall nach einem HA-Neustart | Bei manuellem Betrieb die Bridge neu starten. Der Beispieldienst versucht es nach einem Fehler nach 20 Sekunden erneut. |

### Bridge aktualisieren

HACS aktualisiert nur den HA-Teil. Prüfe vor einem Wechsel die Versionshinweise. Aktualisiere den separaten Klon auf die passende Version, installiere erneut die Pakete aus `requirements.txt` in der virtuellen Umgebung und führe `systemctl --user restart codex-voice.service` aus. Wiederhole anschließend den Texttest.

## Test und Rückweg

Mit `python test_agent.py` kannst du die Moduswahl, Sperren, Datenfilter und Hintergrundaufträge offline prüfen. Dafür genügen die Pakete aus `requirements.txt`.

Die folgenden beiden Tests verwenden eine temporäre HA-Instanz beziehungsweise simulierte Geräte und eine echte Codex-Anmeldung. Dabei können Kosten oder Kontingentverbrauch entstehen. Die Testdaten sind erfunden. Mit Python 3.14 die Abhängigkeiten aus `test-deps.txt` installieren und `python test_bridge.py` sowie `python test_core.py` ausführen. Für den Core-Test wird FFmpeg im Suchpfad benötigt.

Zum Entfernen zunächst am Sprachgerät das bisherige Profil wählen, den Dienst stoppen und das neue Profil sowie die Integration entfernen. Danach können die Integrationsdateien entfernt und nur für diesen Dienst angelegte Zugangsdaten widerrufen werden.
