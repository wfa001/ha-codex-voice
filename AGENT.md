# Codex Voice als lesender Agent

Richte zuerst den [Standardbetrieb](README.md) ein. Sobald der Textdialog funktioniert, kannst du den Agenten auf dem Linux-Rechner der Bridge einschalten. Das bisherige Assist-Profil bleibt erhalten. Du brauchst kein zweites Aktivierungswort und keinen besonderen Satzanfang.

## Vor dem Aktivieren

Die Sensorauswahl der HA-Integration begrenzt nur den Standardbetrieb. Im Agentenmodus fragt Codex nach Bedarf weitere Daten über MCP ab. Die Bridge ignoriert dabei den mitgelieferten Sensorblock. Fragen und ausgewählte Werkzeugergebnisse können an OpenAI gehen. Dazu gehören beispielsweise Gerätenamen, Messwerte, Zeitstempel und Ausschnitte aus Automationen.

Ein Sprachgerät erkennt nicht zuverlässig, wer spricht. Wer in Hörweite ist, kann Informationen abfragen. Die Filter schließen mehrere sensible Entitätsarten und Felder aus, können aber vertrauliche Inhalte in frei gewählten Namen oder Zuständen übersehen. Aktiviere den Modus nur, wenn diese Sichtbarkeit für dich passt. Nutze ein eigenes Dienstkonto, ein isoliertes Codex-Profil ohne Hooks und möglichst eng begrenzte Zugriffsrechte auf den Quellsystemen. Deaktiviere die bevorzugte lokale Befehlsausführung im Assist-Profil, wenn ausschließlich der Agent antworten soll.

Der Agent aktiviert den mitgelieferten MCP-Server `voice_read` über Standardein- und -ausgabe. Der Name ist reserviert. Definiere ihn nicht zusätzlich in der Codex-Konfiguration. Der Server stellt neun Leseoperationen bereit. Er veröffentlicht weder allgemeine Dienstaufrufe und freie Templates noch Datei- oder Shellwerkzeuge. Die Rechte der hinterlegten Zugangsdaten können weiter reichen. Schütze den Rechner und die Konfigurationsdateien entsprechend.

## 1. Voraussetzungen prüfen

Du brauchst einen erreichbaren HA-MCP-Server mit zustandslosen HTTP-Anfragen über HTTPS. Er muss direkte MCP-Aufrufe über `tools/call` mit JSON- oder SSE-Antworten unterstützen. Eine normale HA-WebSocket-Adresse reicht dafür nicht. Die Bridge nutzt für den Sprachdialog weiterhin die Verbindung aus der Standardinstallation.

| Aufgabe | Benötigte Werkzeuge auf dem HA-MCP-Server |
| --- | --- |
| Anzahlen nach Zustand | `ha_eval_template` mit einem vom Adapter fest vorgegebenen Zählausdruck |
| Suche und Messwerte | `ha_search`, `ha_get_state` |
| Verlauf | `ha_get_history` |
| Automationen | `ha_config_get_automation`, `ha_get_automation_traces`, `ha_get_state` |
| Fehlerzeitpunkte und Komponenten | `ha_get_logs` |

Fehlende Werkzeuge können einzelne Fragen verhindern. Proxmox und eigene kurze Notizen sind optional.

## 2. Lokale Einstellungen anlegen

Lege die Datei unter dem Linux-Konto des Dienstes außerhalb des Git-Verzeichnisses an. Bearbeite sie mit einem lokalen Editor. Trage Zugangsdaten weder in Git noch in öffentliche Fehlerberichte oder Befehlszeilen ein.

```bash
umask 077
mkdir -p "$HOME/.config/codex-voice"
touch "$HOME/.config/codex-voice/agent.toml"
chmod 600 "$HOME/.config/codex-voice/agent.toml"
```

Beispiel für `agent.toml` mit erfundenen Adressen. Ersetze den HTTPS-Endpunkt durch die vollständige Adresse deines HA-MCP-Servers. Auch ein geheimer URL-Pfad ist ein Zugangsschlüssel. URLs mit Zugangsdaten im Benutzernamen oder mit Abfrageparametern werden abgewiesen.

```toml
timezone = "UTC"
notes = ["Messwerte des Testbeckens werden in Grad Celsius angegeben."]

[ha_mcp]
url = "https://mcp.example.invalid/mcp"
# bearer = "HIER_LOKAL_EINTRAGEN"
# ca_file = "/etc/ssl/my-ca.pem"
```

Die Zeitzone ist ein IANA-Name. Für lokale Fachnotizen sind bis zu zehn kurze Texte von jeweils höchstens 60 Zeichen vorgesehen. Die Notizen werden nur auf Anfrage abgerufen. Verwende keine persönlichen Daten. Für einen privaten Zertifikatsaussteller kannst du über `ca_file` dessen vertrauenswürdiges CA-Zertifikat angeben. Die Zertifikatsprüfung bleibt aktiv.

Für Proxmox kannst du am Ende derselben Datei je Knoten einen Block ergänzen. Verwende ein eigenes API-Token mit ausschließlich lesenden Rechten. Gib die Basisadresse ohne API-Pfad an. Der Adapter liest über HTTPS direkt die Proxmox-API.

```toml
[[proxmox]]
url = "https://virtualization.example.invalid:8006"
node = "example-node"
# api_token = "BENUTZER@REALM!TOKENNAME=TOKENWERT"
# ca_file = "/etc/ssl/my-ca.pem"
```

Aktiviere die Zeile `api_token` nur mit deinen lokalen Daten. Ohne Proxmox lässt du den ganzen Block weg.

## 3. Modus wechseln und testen

Ergänze die bestehende geschützte Datei `~/.config/codex-voice/bridge.env` aus der Standardinstallation um diese Zeile und starte die Bridge neu.

```text
CODEX_VOICE_MODE=agent
```

```bash
systemctl --user restart codex-voice.service
journalctl --user -u codex-voice.service -n 15 --no-pager
```

„Codex Voice bereit“ bestätigt nur die Verbindung mit Home Assistant. Teste danach im Assist-Textdialog „Wie viele Automationen sind definiert?“ und „Wie viele davon sind ausgeschaltet?“. Vergleiche die Werte mit den aktuell geladenen HA-Entitäten. Die Anzahl kann von der Zahl der gespeicherten Regeln abweichen.

Für längere Aufgaben sage beispielsweise „Untersuche im Hintergrund die letzten Läufe der Heizungsautomation“. Frage später „Ergebnis“ gefolgt von den vier angesagten Ziffern. Die Nummer ist kein Identitätsnachweis. Ein Auftrag läuft zurzeit, zwei weitere können warten. Ergebnisse sind bis zu 30 Minuten ab Annahme abrufbar und gehen bei einem Neustart verloren. Es gibt keinen automatischen Versand.

Verläufe sind auf sieben Tage und 1000 Einträge je Abfrage begrenzt. Die Automationsanalyse liefert gefilterte Strukturdaten und bis zu fünf Ablaufprotokolle. Ein abgeschlossener Ablauf bestätigt keine physische Gerätewirkung. Bei Proxmox unterscheidet sich die angezeigte VM-Belegung vom freien Speicher im Gast.

## Zurück zum Standardbetrieb

Entferne die Zeile `CODEX_VOICE_MODE=agent` aus der Dienstumgebung oder setze den Wert auf `standard`. Starte den Dienst erneut. Die lokale Sensorauswahl gilt wieder. Widerrufe nicht mehr benötigte Zugangsdaten.
