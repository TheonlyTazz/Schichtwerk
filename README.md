# Schichtwerk — Rollen- und Regelmatrix



Ein lokaler Dienstplaner mit frei definierbaren Mitarbeitenden, Rollen, Schichten und verbindlichen Tages-, Wochen- und Monatsregeln. Der Planer startet mit **0 Mitarbeitenden**, ohne Schichten, Dienstplan oder historische Daten.



## Lokal starten



Docker Desktop mit Linux-Containern starten, dann im Projektverzeichnis:



```powershell

./scripts/setup-local.ps1

docker compose up --build -d --remove-orphans

```



[Schichtwerk öffnen](http://localhost:8080). Der frühere Pfad /prototype/ leitet auf die neue Anwendung weiter. Nur der lokale Port 127.0.0.1:8080 wird veröffentlicht.



## Neues Modell



- **Rollen:** z. B. Betriebsleiter, stellvertretende Betriebsleiter, Koch-1, Koch-2 und Beikoch; mit eigenen Arbeitszeit- und Verfügbarkeitsgrenzen.

- **Mitarbeitende:** eine Person pro Datensatz, eine oder mehrere Rollen, zusätzliche individuelle Grenzen und gesperrte Daten.

- **Schichten:** Kürzel, Zeiten, Pause und Rollenfreigaben. Mehrere überschneidungsfreie Schichten pro Person und Tag sind möglich.

- **Regelmatrix:** Mindest-/Höchstzahlen oder exakte Mengen, täglich, je ISO-Woche oder je Monat. Regeln können Personen oder Schichteinsätze zählen und Rollen, Schichten, Wochentage oder einzelne Daten filtern.

- **Dienstplan:** manuell bearbeiten, Einsätze sperren und mit dem lokalen mathematischen Optimierer planen. Regelverstöße werden angezeigt; Sperren werden nicht automatisch aufgehoben.



Beispiele: täglich genau drei Mitarbeitende; täglich mindestens eine Person einer bestimmten Rolle; mindestens zwei Verwaltungsschichten einer ausgewählten Rolle pro Woche. Mehrere Regeln gelten gleichzeitig. Innerhalb eines Rollen- oder Schichtfilters gilt „eine der ausgewählten“.



Es gibt keine fest eingebaute Küchenbesetzung, keine Sonderbehandlung bestimmter Personen und keine alte Stammbelegschaft. Bestehende alte Browserdaten werden beim ersten Start des neuen Modells entfernt; es gibt keinen automatischen Altimport.



## Architektur und Grenzen



Laravel 13 / PHP 8.4 mit Vue 3, Inertia und strengem TypeScript; privater Python/SciPy-Dienst für Optimierung. Änderungen werden aktuell im Browser gespeichert. JSON-Export/-Import unterstützt ausschließlich das neue Schema. Kein Benutzerkonto, kein Mitarbeiterportal und keine geteilte Datenbank-Persistenz sind implementiert.



Wochenregeln beziehen sich am Monatsrand auf die sichtbaren Tage des Monats. Vollständige monatsübergreifende Arbeitszeit- oder Rechtsprüfung wird nicht zugesichert. Siehe [Regelhandbuch](docs/PLANNING_RULES.md), [Entwicklungsbetrieb](docs/LOCAL_DEVELOPMENT.md) und [Datenvertrag](docs/MATRIX_CONTRACT.md).



PostgreSQL ist als optionales Docker-Profil vorbereitet, wird aber nicht automatisch gestartet. **Keine Datenbankzugriffe, Datenbanktests, Migrationen oder Seeder ohne die dafür geltende ausdrückliche Freigabe. php artisan test ist verboten.** Es laufen keine Migrationen in Startskripten.



## Entwicklungsprüfungen



Frontend: `npm run typecheck` und `npm run build` in application/. Die Prüfungen unter checks/ verwenden ausschließlich synthetische Daten im Speicher. Keine Produktionsdaten und keine Datenbankverbindung verwenden. Änderungen werden lokal in abgeschlossenen Schritten committed; keine Veröffentlichung oder automatische Übertragung an externe KI-Dienste.



Globale Mitarbeiterregeln: maximal 11 Arbeitstage in Folge als editierbare gemeinsame Grenze. Rollen und persönliche Grenzen dürfen diese nur verschärfen. Schema 3 ergänzt diese Einstellung; bestehende Matrix-Daten aus Schema 2 werden validiert und ohne Verlust übernommen. Der Browser-Schlüssel bleibt unverändert. Prüfung am Monatsrand weiterhin auf sichtbare Tage beschränkt.



## Planzeilen und Schichtkombinationen (Schema 4)

Jede Schicht hat einen frei benennbaren Bereich (`planRow`). Pro Person entstehen beliebig viele Planzeilen aus ihren rollenberechtigten Schichten, z. B. Verwaltung und Operativ. Die Person bleibt ein Datensatz: Kopfzahlen, Tages-/Wochenstunden, Folgetage, Ruhezeiten und Vertragsziel werden ueber alle Zeilen gemeinsam geprueft. Bestehende Einsaetze bleiben sichtbar, auch wenn ihre Rollenfreigabe spaeter entfaellt.

`companionShiftIds` verknuepft Schichten gegenseitig: beide muessen fuer dieselbe Person am selben Startdatum geplant werden. Verkettete Gruppen mit mehr als zwei Schichten sind moeglich. Der Editor pflegt die Gegenrichtung automatisch. Die manuelle Planung fuegt die gesamte Gruppe hinzu bzw. entfernt sie; jede betroffene Sperre verhindert das Entfernen. Der Optimierer erzwingt die Verknuepfung und alle Rollen-/Zeitregeln gleichzeitig. Unmoegliche Kombinationen werden nicht still aufgeloest. Ein Bereich ist eine Darstellung, keine zusaetzliche Person oder Qualifikation.

Vorhandene Matrix-Daten der Versionen 2 und 3 werden ausdruecklich nach Schema 4 uebernommen: bestehende Schichten erhalten den Bereich Allgemein und keine Verknuepfung. Es werden keine fachlichen Kombinationen aus Kuerzeln geraten. Der Browser-Speicherschluessel bleibt unveraendert. Neue Schichten und Links werden im aktuellen Browser gespeichert; keine Datenbankaenderung.

## Wochenstunden als Vertragsziel (Schema 5)

Die Eingabe erfolgt als Dezimalstunden pro Woche (`weeklyTargetMinutes` intern in ganzen Minuten). Bestehende Zahlen bleiben auf ausdruecklichen Nutzerwunsch unveraendert: aus 38,5 im bisherigen Monatsfeld werden 38,5 Wochenstunden. Die validierte Uebernahme aus Schema 2/3/4 benennt `targetMinutes` um und behaelt alle anderen Daten bei.

Fuer den Monatsoptimierer wird das weiche Soll aus Wochenminuten mal Kalendertagen geteilt durch sieben abgeleitet und auf ganze Minuten gerundet. Beispiel: 38,5 Std./Woche ergeben im Dezember 2026 170,5 Std. und im Februar 2027 154 Std. Ein Monatswechsel berechnet das Soll neu; der Wochenvertrag bleibt gleich. Dies ist ein durchschnittliches Wochenziel, keine verbindliche gleiche Stundenzahl fuer jede ISO-Woche. Bestehende Wochenhoechstgrenzen bleiben eigenstaendige harte Regeln. Das Ziel wirkt im Modus Vertragsziele; der Modus Bedarf minimiert weiterhin Arbeitszeit ohne Auffuellen auf Vertragsstunden.

## PDF export

Dienstplan > PDF exportieren downloads the visible month as an A4 landscape PDF. All employee planning rows, monthly targets/totals, locks, unavailable dates, a shift legend and conflict notes are included. Date headers repeat on additional pages. Generation and bundled fonts run locally in the browser; no employee data is sent to an external PDF service. This exports the saved planner state, not unfinished editor fields.

Unter **Vor dem PDF-Export prüfen** stehen die Kurzstände zu Tagesbesetzung,
Regelverstößen und Urlaubsgutschriften mit Sprüngen zu den vorhandenen Prüfungen.
Die Stundenaufschlüsselung ist von dort ebenfalls erreichbar. Die Übersicht
ändert den Entwurf nicht und ist keine Freigabe. Der Export bleibt auch mit
offenen Punkten möglich.
Unter **Konflikte und Prüfhinweise** springt **Zum … im Plan** bei einem
personenbezogenen Konflikt direkt zur Person am betroffenen Tag. Eine
tagesbezogene Besetzungslücke springt zum Datum; Hinweise ohne eindeutiges
Datum bleiben als Text stehen. Der Sprung ändert keine Dienste.

## Soft weekly goals and visible hour totals (schema 6)

preferredDaysPerWeek is optional (null disables it), integer 1-7. Weekly worked days count a person once per date across all planning rows. Partial ISO weeks use the visible calendar-day fraction. Hard rules remain binding. The optimizer first solves the existing objective; a second optimization improves weekly workday deviations without degrading that objective. Demand mode never adds work solely to fill the preferred week. Existing data upgrades with the goal disabled. The schedule shows person-level monthly target, planned hours and difference once across all rows; planned hours are not recorded attendance.


## Berechnungsgrundlage für das Monatssoll (Schema 7)

Unter **Dienstplan → Monatssoll** ist die bisherige Rechnung mit Kalendertagen (Wochenstunden × Kalendertage ÷ 7) weiterhin Standard, auch bei der Übernahme alter Entwürfe. Alternativ rechnet **Montag bis Freitag** mit Wochenstunden × gezählten Wochentagen ÷ 5. Ausgeschlossene Daten gelten nur für das Monatssoll; sie schränken weder Besetzungsregeln noch Schichtzuweisungen ein. Feiertage werden nicht automatisch abgezogen. Die Ausnahmen bleiben beim Monatswechsel gespeichert; Übersichten, PDF und Optimierer verwenden dieselbe Grundlage. Das Ergebnis wird auf ganze Minuten gerundet.

## Bestehenden Plan neu optimieren

Gleich gute Lösungen werden nach möglichst wenigen hinzugefügten und entfernten Einsätzen sortiert. Besetzungsregeln, Sperren, Planungsziel und Wochenwünsche behalten Vorrang; unveränderte Einsätze behalten ihre ID. Läuft das Zeitlimit bei einem nachrangigen Ziel ab, bleibt der beste bereits gefundene zulässige Plan verfügbar.

## Fehler beim Optimieren

Bei nachweisbarer Unterbesetzung zeigt Schichtwerk Zeitraum, Regel, Mindestbesetzung, eine Obergrenze der verfügbaren Kandidaten und die minimale Fehlzahl. Gesperrte Einsätze werden benannt, wenn sie nicht zulässig sind oder bereits eine Obergrenze überschreiten. Bei Konflikten zwischen mehreren Regeln wird keine einzelne Ursache geraten. Der Entwurf und seine Sperren bleiben unverändert.

## Getrennte Mindestplätze (Schema 8)

Täglichen Mitarbeitenden-Regeln mit einem Rollen- und Schichtfilter kann unter
**Regelmatrix** dasselbe Besetzungsgruppen-Kürzel zugewiesen werden. Eine Person
kann pro Tag und Gruppe nur einen Mindestplatz füllen, etwa bei „2 + 1“.
Bestehende Regeln ohne Gruppe behalten ihr Verhalten. Details stehen in
[Planungsregeln](docs/PLANNING_RULES.md#getrennte-mindestplätze-schema-8).

**Optimierungsvorschau:** „Vorschau berechnen“ zeigt neue und entfernte Einsätze
je Datum sowie die Änderung der Netto-Planzeit. „Vorschlag übernehmen“ speichert
erst nach dieser Prüfung. Bei geändertem Entwurf oder Stichtag neu berechnen.
„Optimieren“ bleibt der direkte Weg ohne Vorschau.

**Schichtwünsche:** Im Dienstplan je Person und Datum Wunschfrei oder Wunschdienst
eintragen (wahlweise für eine konkrete Schicht). Wünsche sind keine Sperren.
Der Optimierer berücksichtigt sie bei gleichwertigen Plänen nach Besetzungsregeln,
Stunden- und Wochenzielen, vor dem Erhalt alter Einträge. Die Übersicht zeigt
den Stand des aktuellen Entwurfs; Wünsche erscheinen in keinem PDF.

**Dienstfrei und Urlaub:** Einzeltage und Zeiträume erfassen und bei Bedarf
Urlaubsgutschriften je Tag hinterlegen. Plan und PDF trennen Dienststunden,
Urlaubsgutschrift und offene Werte. In der **Monatsprüfung** können mehrere
offene Urlaubstage derselben Person ausgewählt und mit denselben Minuten je Tag
bestätigt werden. Für unterschiedliche Beträge bleiben die Einzelfelder verfügbar.
Es wird kein Betrag vorausgefüllt; auch 0 Minuten müssen bestätigt werden.
Details unter
[Planungsregeln](docs/PLANNING_RULES.md#dienstfrei-urlaub-und-stundenübersicht-schema-9).

Im Bereich **Ist-Arbeitszeit erfassen** lädt **Ist-Stundenzettel als PDF** eine
separate A4-Hochformat-Ansicht für die gewählte Person und den aktuellen Monat
herunter. Sie nutzt nur gespeicherte Netto-Ist-Zeiten. Offene Tage bleiben
als „Nicht erfasst“ sichtbar, auch wenn ein anderer Tag ausdrücklich 0:00 hat.
„Nettozeit berechnen“ hilft bei einem einzelnen tatsächlich gearbeiteten
Abschnitt: Beginn, Ende und Pausenminuten eingeben und das Ergebnis
ins Arbeitszeitfeld übernehmen. Erst „Ist-Zeit speichern“ schreibt den Eintrag.
Der Dienstplan-Export mit Soll, Plan und Dienstfrei bleibt unabhängig davon.

**Tagesbesetzung** zeigt Besetzungslücken im aktuellen Entwurf nach Datum.
Erfüllte tägliche Mindestregeln lassen sich einblenden. Bei zusammengefassten
Besetzungsgruppen zählt eine Person höchstens für einen Mindestplatz pro Tag.
Die Ansicht ergänzt die Konfliktprüfung; sie ändert weder Regeln noch Schichten.
