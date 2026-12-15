# Lokaler Entwicklungsbetrieb

Der Dienstplaner besteht aus Laravel/Vue, nginx und einem privaten Python-Solver. PostgreSQL ist vorbereitet, bleibt aber hinter dem optionalen Profil database ausgeschaltet. Es werden keine SQL-Abfragen, Migrationen, Seeder oder Datenbanktests ausgeführt.

## Start und Stop

```powershell
./scripts/setup-local.ps1
docker compose up --build -d --remove-orphans
docker compose ps
```

Aufruf: http://localhost:8080. /prototype/ leitet dorthin um; die alte Anwendung und deren Daten wurden entfernt. setup-local.ps1 erzeugt eine private lokale .env mit Zufallswerten und überschreibt keine bestehende Datei. Keine Geheimnisse in Git oder Build-Kontexte aufnehmen.

```powershell
docker compose stop
docker compose up -d
```

Ein Rebuild ist nach Frontend- oder Solveränderungen erforderlich. Es gibt keine Quellcode-Mounts mit Personaldateien mehr. Der Solver ist schreibgeschützt, läuft ohne Root und hat keinen Datenbankzugang. Nur nginx veröffentlicht einen Loopback-Port. /up prüft Laravel; /health ist nur intern am Solver erreichbar.

`docker compose down` erhält benannte Volumes. Niemals routinemäßig `down -v` verwenden. Das app-storage-Volume enthält Laravel-Sitzungen/Cache, nicht die Planungsdaten. PostgreSQL nicht ohne ausdrückliche Freigabe starten: Schon der erste Start initialisiert seine Datenbankdateien.

## Daten

Der Browserzustand hat schemaVersion 12 und den Browser-Schlüssel schichtwerk.matrix.v2. Er enthält keinerlei alten Dienstplan oder Historie. Der obsolete Schlüssel schichtwerk.v1 wird nach erfolgreichem Speichern des neuen Zustands entfernt. Beschädigte neue Daten werden als Fehler gemeldet und nicht durch leere Standarddaten ersetzt.

Jeder Browser-Ursprung hat einen eigenen Speicher. localhost und 127.0.0.1 teilen ihn nicht. JSON-Export dient der lokalen Sicherung; Matrix-JSON der Versionen 2 bis 12 wird validiert und beim Import auf Schema 12 gebracht. Ist-Zeiten werden mitgesichert; ältere Pläne erhalten keine erfundenen Ist-Einträge. Der Optimierer erhält Schema 10 ohne Monatswünsche oder Schema 12 mit Wünschen des berechneten Monats; Ist-Zeiten werden nie übertragen. Für die Wunschplanung müssen Web-App und Solver gemeinsam aktualisiert werden. Bei versehentlicher Löschung des Browserprofils gibt es keine zentrale Wiederherstellung. Es werden keine alten Mitarbeiterdaten automatisch importiert.

## Prüfung und Auslieferung

`npm run typecheck`, `npm run build`, PHP-/Python-Syntaxprüfungen und `docker compose config --quiet` sind datenbankfrei. Niemals die aufgelöste Compose-Konfiguration mit Geheimnissen ausgeben. Die fokussierten Prüfungen unter checks/ verwenden synthetische Rollen, Personen und Schichten, ohne Datenbank, Browserprofile oder externe Dienste. Kein php artisan test und keine Datenbanktests.

Der Solver-Endpunkt POST /api/matrix/optimize validiert Eingaben und Ergebnisse. Ungültige Referenzen werden abgewiesen. Fehlende Lösung, Zeitlimit und technische Fehler dürfen den aktuellen Entwurf nicht überschreiben. Der Browser prüft den Kandidaten erneut vor der Übernahme.

### Neuplanung ab Stichtag

Im Dienstplan den „Planungszeitraum“ auf „Ab …“ setzen und auf „Optimieren“ klicken. Frühere Tage im Monat bleiben unverändert, auch wenn dort nichts eingetragen ist. Bereits gesperrte Einsätze bleiben unabhängig vom Zeitraum geschützt. Für Stunden, Besetzung und Ruhezeiten zählen frühere Einsätze weiterhin mit. Liegt ein ungelöster Konflikt vor dem Stichtag, zeigt Schichtwerk ihn an, statt den bisherigen Plan zu überschreiben. Dann kann Tina den früheren Zeitraum gezielt öffnen oder den Entwurf manuell korrigieren.

### Arbeitszeitgrenzen am Monatswechsel

Für Beginn und Ende des Monats werden vorhandene Dienste aus anderen Monaten derselben Person berücksichtigt, auch wenn sie nicht gesperrt sind. Sie können einen neuen Einsatz ausschließen, werden dabei aber nicht umgeplant oder auf die Monatsstunden angerechnet. Ist der Nachbarmonat noch leer, kann die Prüfung keine dortigen Einsätze voraussehen. Persönliche und rollenbezogene Wochenlimits zählen vorhandene Dienste derselben ISO-Woche mit. Zwei Dienste mit demselben Startdatum zählen als ein Arbeitstag, ihre Nettominuten werden addiert. Folgetage werden über beide Monatsränder geprüft; ein nicht belegter Tag unterbricht die Folge. Ein Konflikt ausschließlich außerhalb des geöffneten Monats blockiert ihn nicht. Dafür bleiben Besetzungsregeln, Monatsstunden und weiche Wochenziele auf den geöffneten Monat begrenzt. Das sind Prüfungen des erfassten Plans, kein Nachweis geleisteter Arbeit oder rechtlicher Konformität.

### Mehrere Ist-Zeiten nacheinander erfassen

Bei einem geplanten Tag ohne Ist-Eintrag führt „Speichern und weiter“ nach erfolgreichem Speichern zum nächsten späteren geplanten Tag ohne Eintrag derselben Person im selben Monat. Tage mit bestätigter Null werden übersprungen; das nächste Feld bleibt leer. Die normale Schaltfläche „Ist-Zeit speichern“ und Enter im Dauerfeld bleiben beim aktuellen Tag. Die Liste der offenen Tage zeigt weiterhin auch frühere offene Tage.

Die Ist-Prüfliste lässt sich mit „Offene Tage bis einschließlich“ auf einen
Abrechnungszeitraum begrenzen. „Speichern und weiter“ bleibt innerhalb dieser
Auswahl; direktes Erfassen und PDF-Export sind davon unabhängig.
Der Browser-Test `python checks/actual_review_cutoff_check.py` verwendet
fiktive Schichten und prüft Stichtag, Sequenz und Monatswechsel.
