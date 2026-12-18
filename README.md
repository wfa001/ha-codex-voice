# Codex Voice für Home Assistant

Codex Voice beantwortet Fragen auf Deutsch und kann dazu ausgewählte Messwerte aus Home Assistant heranziehen. Die Integration passt zwischen die Spracherkennung und die Sprachausgabe eines Assist-Profils. Beide Sprachdienste bleiben frei wählbar.

## Datenschutz und Grenzen

- Anfangs ist kein Sensor freigegeben. Unter **Geräte & Dienste → Codex Voice → Konfigurieren** kannst du bis zu zehn numerische Sensoren auswählen. Optional sind eigene Bezeichnungen mit Einheit möglich.
- Bei jeder Frage bekommt Codex den erkannten Text sowie alle freigegebenen Zahlen mit Bezeichnung und Zeitstempel. Ohne eigene Bezeichnung werden Anzeigename und Einheit verwendet. Unbekannte Werte werden ausgelassen. Die Verarbeitung über Codex kann Daten an OpenAI übertragen.
- Das Profil bietet keine Schaltaktionen an. Für einen reinen Gesprächsbetrieb die bevorzugte lokale Befehlsausführung in diesem Profil deaktivieren. Ein Aktivierungswort authentifiziert keine Person.
- Der Dienst belegt einen Gesprächskontext. Wechsel von Benutzer, Gespräch oder Gerät sowie mehr als zwei Minuten Pause setzen ihn zurück. Bereits übermittelte Inhalte werden durch das Abwählen eines Sensors nicht rückwirkend gelöscht.

## Einrichtung

1. Sichere deine Installation. Kopiere den Ordner `custom_components/codex_voice` in das gleichnamige Verzeichnis unter deiner HA-Konfiguration. Prüfe die Konfiguration, starte Core neu und füge **Codex Voice** als Integration hinzu.
2. Richte auf dem Rechner für den Sprachdienst ein eigenes Benutzerkonto mit Codex CLI und Python ein. Melde Codex an. Verwende ein isoliertes Codex-Profil ohne weitere Werkzeuge, Hooks oder Zugangsdaten. Die verwendete App-Server-Schnittstelle ist experimentell.
3. Installiere in einer Python-Umgebung die Pakete aus `requirements.txt`. Setze `HA_WS_URL` auf die WebSocket-Adresse deiner Instanz, beispielsweise `wss://ha.example.invalid/api/websocket`. Stelle `HA_TOKEN` ausschließlich zur Laufzeit über einen geschützten lokalen Dienst bereit. Die Integration verlangt derzeit ein HA-Administratorkonto. Wer den Token besitzt, erhält weitreichende Rechte. Nur über eine vertrauenswürdige Verbindung betreiben.
4. Starte `python bridge.py`. Der Dienst verbindet sich ausgehend mit Home Assistant. Unverschlüsseltes WebSocket ist standardmäßig gesperrt. Die Ausnahme `ALLOW_INSECURE_WS=1` überträgt den Token im Klartext und ist für ungeschützte Netze ungeeignet.
5. Lege ein separates deutsches Assist-Profil mit **Codex Voice** als Konversationsagent an. Prüfe die Antworten zunächst im Textdialog. Weise das Profil bei Bedarf einem Sprachgerät zu.

## Test und Rückweg

Die Tests verwenden eine temporäre HA-Instanz beziehungsweise simulierte Geräte und eine echte Codex-Anmeldung. Dabei können Kosten oder Kontingentverbrauch entstehen. Die Testdaten sind erfunden. Mit Python 3.14 die Abhängigkeiten aus `test-deps.txt` installieren und `python test_bridge.py` sowie `python test_core.py` ausführen. Für den Core-Test wird FFmpeg im Suchpfad benötigt.

Zum Entfernen zunächst am Sprachgerät das bisherige Profil wählen, den Dienst stoppen und das neue Profil sowie die Integration entfernen. Danach können die Integrationsdateien entfernt und nur für diesen Dienst angelegte Zugangsdaten widerrufen werden.
