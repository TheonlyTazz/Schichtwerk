# Rollen, Schichten und Regelmatrix

## Frischer Start

Es gibt keine alte Belegschaft, keinen alten Dienstplan und keine historischen Referenzmonate mehr. Die fünf anfänglichen Rollen sind lediglich editierbare Bezeichnungen. Mitarbeitende, Schichten und Regeln werden selbst angelegt. Eine leere Planung ist ein gültiger Zustand; positive Anforderungen ohne Mitarbeitende ergeben einen erklärten Konflikt.

## Rollen und persönliche Regeln

Eine Person kann mehrere Rollen haben. Rollen besitzen Grenzen für Arbeitstage in Folge, Arbeitstage pro ISO-Woche, Arbeitsminuten pro sichtbarer ISO-Woche und erlaubte Wochentage. Persönliche Grenzen wirken zusätzlich. Bei mehreren Obergrenzen gilt die kleinste; Wochentage müssen in allen erlaubten Mengen liegen. Eine ausdrücklich leere Wochentagsmenge bedeutet keine Verfügbarkeit. Persönlich gesperrte Daten verhindern jeden Arbeitseinsatz an diesem Datum.

## Schichten

Schichten haben ein Kürzel, eine Bezeichnung, Beginn, Ende und Pausenminuten. Die Arbeitszeit wird daraus in ganzen Minuten berechnet. Ein Ende vor dem Beginn bedeutet Folgetag; identischer Beginn und Ende ist ungültig. Pausen müssen kürzer als die Schicht sein. Die Freigabe gilt entweder für alle Rollen oder für Mitarbeitende mit mindestens einer ausgewählten Rolle.

Mehrere unterschiedliche Schichten an einem Tag sind zulässig, sofern sie sich nicht überschneiden und die Tagesgrenze eingehalten wird. Aneinandergrenzende Intervalle sind überschneidungsfrei. Die globale Ruhezeit gilt zwischen verschiedenen Arbeitstagen, nicht zwischen zwei Teilschichten desselben Tages. Überschneidungen über Mitternacht bleiben verboten.

## Tages-, Wochen- und Monatsregeln

Eine Regel enthält einen Zeitraum, eine Zählweise, einen Mindest- und/oder Höchstwert und optionale Rollen- und Schichtfilter. Für exakte Besetzung werden Mindest- und Höchstwert gleich gesetzt.

- **Mitarbeitende zählen:** Jede passende Person wird innerhalb des Regelzeitraums höchstens einmal gezählt, auch bei mehreren Rollen oder Schichten.
- **Schichteinsätze zählen:** Jeder passende Einsatz zählt. Damit sind etwa zwei Verwaltungseinsätze pro Woche formulierbar.
- Rollenfilter: Personen mit mindestens einer ausgewählten Rolle. Schichtfilter: einer der ausgewählten Schichttypen. Leere Filter bedeuten alle. Zwischen Rollen- und Schichtfilter gilt UND.
- Mehrere Regeln gelten gleichzeitig. Ein Einsatz darf mehrere passende Regeln erfüllen; innerhalb einer Personenzählung wird er nie mehrfach gezählt.
- Wochentage und optionale konkrete Daten begrenzen die passenden Tage. Wochen sind ISO-Wochen von Montag bis Sonntag. Für Besetzungsregeln zählen am Monatsrand nur die sichtbaren Monatstage; solche Wochen werden entsprechend gekennzeichnet. Bei persönlichen Wochenlimits und Folgetagen zählen dagegen vorhandene Dienste aus anderen Monaten mit.

Beispiele: täglich genau 3 Personen; täglich mindestens 1 Person einer Betriebsleitungsrolle; wöchentlich mindestens 2 Einsätze der Schicht Verwaltung für eine ausgewählte Rolle; monatlich höchstens 10 bestimmte Schichteinsätze.

## Planen

Die Standardeinstellung minimiert Arbeitsminuten bei erfüllten harten Regeln. Ein optionales Sollziel nähert individuell eingetragenen Monatszielen an. Sollwerte werden nicht automatisch gesetzt oder verändert. Verbindlich sind die konfigurierten Mengen, Verfügbarkeiten, Rollenfreigaben, Arbeitszeitgrenzen und Sperren. Kein Mindestpersonal wird aus früheren Daten oder einer Küchenvorlage abgeleitet.

Manuelle Änderungen können einen konfliktbehafteten Entwurf erzeugen. Die Konfliktanzeige erklärt verletzte Regeln. Gesperrte Einsätze werden vom Optimierer erhalten; widersprüchliche Sperren führen zu einer Fehlermeldung. Bestehende neue Planungen anderer Monate bleiben bei einer Optimierung erhalten.

Globale Mitarbeiterregeln: maximal 11 Arbeitstage in Folge als editierbare gemeinsame Grenze. Rollen und persönliche Grenzen dürfen diese nur verschärfen. Schema 3 ergänzt diese Einstellung; bestehende Matrix-Daten aus Schema 2 werden validiert und ohne Verlust übernommen. Der Browser-Schlüssel bleibt unverändert. Prüfung am Monatsrand weiterhin auf sichtbare Tage beschränkt.


## Planzeilen und Schichtkombinationen (Schema 4)

Jede Schicht hat einen frei benennbaren Bereich (`planRow`). Pro Person entstehen beliebig viele Planzeilen aus ihren rollenberechtigten Schichten, z. B. Verwaltung und Operativ. Die Person bleibt ein Datensatz: Kopfzahlen, Tages-/Wochenstunden, Folgetage, Ruhezeiten und Vertragsziel werden ueber alle Zeilen gemeinsam geprueft. Bestehende Einsaetze bleiben sichtbar, auch wenn ihre Rollenfreigabe spaeter entfaellt.

`companionShiftIds` verknuepft Schichten gegenseitig: beide muessen fuer dieselbe Person am selben Startdatum geplant werden. Verkettete Gruppen mit mehr als zwei Schichten sind moeglich. Der Editor pflegt die Gegenrichtung automatisch. Die manuelle Planung fuegt die gesamte Gruppe hinzu bzw. entfernt sie; jede betroffene Sperre verhindert das Entfernen. Der Optimierer erzwingt die Verknuepfung und alle Rollen-/Zeitregeln gleichzeitig. Unmoegliche Kombinationen werden nicht still aufgeloest. Ein Bereich ist eine Darstellung, keine zusaetzliche Person oder Qualifikation.

Vorhandene Matrix-Daten der Versionen 2 und 3 werden ausdruecklich nach Schema 4 uebernommen: bestehende Schichten erhalten den Bereich Allgemein und keine Verknuepfung. Es werden keine fachlichen Kombinationen aus Kuerzeln geraten. Der Browser-Speicherschluessel bleibt unveraendert. Neue Schichten und Links werden im aktuellen Browser gespeichert; keine Datenbankaenderung.

## Wochenstunden als Vertragsziel (Schema 5)

Die Eingabe erfolgt als Dezimalstunden pro Woche (`weeklyTargetMinutes` intern in ganzen Minuten). Bestehende Zahlen bleiben auf ausdruecklichen Nutzerwunsch unveraendert: aus 38,5 im bisherigen Monatsfeld werden 38,5 Wochenstunden. Die validierte Uebernahme aus Schema 2/3/4 benennt `targetMinutes` um und behaelt alle anderen Daten bei.

Fuer den Monatsoptimierer wird das weiche Soll aus Wochenminuten mal Kalendertagen geteilt durch sieben abgeleitet und auf ganze Minuten gerundet. Beispiel: 38,5 Std./Woche ergeben im Dezember 2026 170,5 Std. und im Februar 2027 154 Std. Ein Monatswechsel berechnet das Soll neu; der Wochenvertrag bleibt gleich. Dies ist ein durchschnittliches Wochenziel, keine verbindliche gleiche Stundenzahl fuer jede ISO-Woche. Bestehende Wochenhoechstgrenzen bleiben eigenstaendige harte Regeln. Das Ziel wirkt im Modus Vertragsziele; der Modus Bedarf minimiert weiterhin Arbeitszeit ohne Auffuellen auf Vertragsstunden.


## Berechnungsgrundlage für das Monatssoll (Schema 7)

Unter **Dienstplan → Monatssoll** ist die bisherige Rechnung mit Kalendertagen (Wochenstunden × Kalendertage ÷ 7) weiterhin Standard, auch bei der Übernahme alter Entwürfe. Alternativ rechnet **Montag bis Freitag** mit Wochenstunden × gezählten Wochentagen ÷ 5. Ausgeschlossene Daten gelten nur für das Monatssoll; sie schränken weder Besetzungsregeln noch Schichtzuweisungen ein. Feiertage werden nicht automatisch abgezogen. Die Ausnahmen bleiben beim Monatswechsel gespeichert; Übersichten, PDF und Optimierer verwenden dieselbe Grundlage. Das Ergebnis wird auf ganze Minuten gerundet.


## Getrennte Mindestplätze (Schema 8)

Unter **Regelmatrix → Regel** kann eine tägliche Mitarbeitenden-Regel einem optionalen
**Besetzungsgruppen**-Kürzel zugeordnet werden. Gleiche Kürzel verbinden die Mindestzahlen
aktiver Regeln am selben Datum. Jede Person kann pro Gruppe und Datum höchstens einen
Mindestplatz füllen, auch wenn sie mehrere passende Rollen besitzt oder mehrere passende
Schichten arbeitet. Schichten außerhalb dieser Gruppe können weiterhin mit derselben
Person besetzt werden, sofern Freigaben, Arbeitszeit und Überschneidungsregeln es erlauben.

Die aufklappbare Anleitung **Beispiel: 2+1 Küchenplätze einrichten** in der Regelmatrix
zeigt den Ablauf, ohne Daten oder Regeln anzulegen.

Beispiel: Zwei Regeln mit Kürzel `kueche`, Minimum 2 für den ersten Einsatztyp und Minimum 1
für den zweiten. Rolle und Schichten je Regel ausdrücklich wählen; reservierte Mindestplätze
brauchen drei verschiedene geeignete Personen. Zusätzliche Kräfte nicht in den Filtern
zulassen. Alle sieben Wochentage gewählt und keine Datumsfilter bedeutet täglich, auch am
Wochenende und an Feiertagen. Ausnahmen beim Monatssoll ändern die Besetzung nicht.

Ein Maximum begrenzt weiterhin **alle** tatsächlich passenden Personen einer Regel,
nicht nur die zugeteilten Mindestplätze. Eine ungruppierte Regel bleibt unabhängig
und kann Personen mitzählen, die bereits in einer Gruppe zählen. Die Gruppen ändern
keine Schichten, Qualifikationen, Zeiten oder Wochenendrotationen. Bestehende Regeln
bleiben beim Laden ungruppiert; Küche und Einsatztypen sind keine Programmvorgabe.

Der Optimierer prüft zunächst, wie viele Plätze mit den grundsätzlich berechtigten
Personen besetzbar sind. Bei einem nachgewiesenen Engpass zeigt er Datum, Gruppe und
Mindestfehlzahl. Die Planprüfung prüft die tatsächlichen Einsätze separat. Beide können
passende Personen umverteilen, statt nach Reihenfolge der Regeln zu entscheiden.

## Dienstfrei, Urlaub und Stundenübersicht (Schema 9)

Im Mitarbeitenden-Editor ein Datum oder einen zusammenhängenden Zeitraum eintragen
und **Dienstfrei** oder **Urlaub** wählen. Zeiträume umfassen alle gewählten Kalendertage;
ein einzelner Eintrag kann später geändert oder entfernt werden. Bei Urlaub ist die
Stundengutschrift optional und wird in ganzen Minuten **je Tag** erfasst. Leere Eingabe
bedeutet „offen“, die Zahl 0 bestätigt ausdrücklich „keine Gutschrift“. Das Programm
leitet keine Stunden aus Wochenende, Vertrag oder früheren Plänen ab.

Beide Arten sperren eine Zuweisung, auch bei einer Nachtschicht, die nach Mitternacht
in den gesperrten Tag hineinreicht. Ein Ende genau um Mitternacht ist kein Konflikt.
Bestehende Entwürfe werden nicht heimlich gelöscht. Kollidierende Sperren werden
gemeldet und müssen vor erfolgreicher Neuplanung geklärt werden. Alte Abwesenheitstage
bleiben neutrale Sperren, bis die planende Person sie klassifiziert.

Im Dienstplan und PDF bleiben Arbeitsstunden und bestätigte Urlaubsgutschrift
getrennt. Die Differenz lautet **Plan + bestätigte Urlaubsgutschrift − Soll** und ist
bei offenen Gutschriften vorläufig. Nur Gutschriften des angezeigten Monats fließen
ein. Die Optimierung für Vertragsziele verwendet dieselbe Differenz; Urlaub erfüllt
keinen Mindestplatz und zählt nicht als tatsächlich geleistete Arbeit. Der Export
ist ein Planungsentwurf, kein Nachweis geleisteter Stunden oder Urlaubskonto.

## Jedes zweite Wochenende frei (Schema 10)

Für jede Person kann optional ein tatsächlich freier **Samstag** gewählt werden.
Dieser Samstag, der folgende Sonntag und jeweils beide Tage im Abstand von 14
Kalendertagen sind gesperrt. Der Rhythmus bleibt bei Monats-, Jahres- und
Zeitumstellungen erhalten, auch für angezeigte Monate vor dem Referenzdatum.
Nachtschichten, die in ein freies Wochenende hineinreichen, sind nicht zulässig;
ein Schichtende genau um Mitternacht ist erlaubt. Die jeweils anderen Wochenenden
sind verfügbar, aber nicht automatisch zugeteilt. Beim Übernehmen eines alten
Entwurfs ohne Referenzsamstag bleibt der Rhythmus aus, bis er ausdrücklich gewählt wird.

**Soll, Plan und Dienstfrei** stehen direkt hinter dem Namen, vor dem Kalender.
Dienstfrei zählt ausdrücklich als dienstfrei erfasste Tage und freie Tage aus
dem Zweiwochenrhythmus, höchstens einmal pro Datum. Urlaub wird separat ausgewiesen
und geht bei einem überlappenden freien Wochenende vor. Ein leerer Planplatz oder
eine alte Abwesenheit ohne Art ist nicht automatisch ein dienstfreier Tag.

## Monatsprüfung

Die Monatsprüfung im Dienstplan zeigt alle Urlaubstage im ausgewählten Monat,
deren Gutschrift noch offen ist. Minuten direkt beim jeweiligen Datum bestätigen
(0 ist ausdrücklich möglich). Dabei bleiben Einsätze unverändert; eine neue
Optimierung erfolgt nur auf Wunsch. Das PDF führt offene Daten zur Kontrolle auf.
„Plan“ sind geplante Schichtstunden, keine erfassten Ist-Stunden. Die allgemeine
Einschränkung der Prüfung am Monatsrand steht einmal im PDF, statt für jede Person
eine zusätzliche Warnung zu drucken.

## Ist-Arbeitszeit (Schema 11)

Im Dienstplan **Ist-Arbeitszeit erfassen** öffnen, Person und Datum wählen
und die tatsächlich gearbeitete Nettozeit als Dauer eingeben, z. B. 7:30.
0:00 ist ein ausdrücklicher Eintrag; ohne Eintrag fehlt noch eine Erfassung.
Pro Person und Tag gibt es einen Tageswert, auch wenn sie in mehreren
Bereichen gearbeitet hat. Die Ist-Summe enthält nur erfasste Tage des
angezeigten Monats, keine Urlaubsgutschrift und keine Soll- oder Planstunden.
Vorhandene Zeiten lassen sich in der Tagesliste auswählen, korrigieren oder
entfernen. Inaktive Mitarbeitende bleiben für ihre Historie auswählbar.

Die Optimierung erhält keine Ist-Zeiten, ändert sie nicht und betrachtet
sie nicht als neue Schichtvorgaben. Der Dienstplan und sein PDF bleiben
Planübersichten, keine Ist-Stundenzettel. Der JSON-Export sichert sowohl
den Plan als auch die Ist-Einträge aller Monate lokal. Beim Import wird
gewarnt, wenn vorhandene Ist-Werte ersetzt oder entfernt würden. Die
Eingabe leitet keine Pausen-, Zuschlags- oder Abrechnungsregeln ab.

## Schichtwünsche (Schema 12)

Pro Person und Kalendertag ist ein Wunsch möglich: Wunschfrei ohne
Schichtauswahl oder Wunschdienst mit beliebiger beziehungsweise konkreter
Schicht. Das sind keine Abwesenheiten, Sperren, Urlaubstage oder Ist-Zeiten.

Ein Wunschdienst ist erfüllt, wenn ein passender Dienst am Datum beginnt.
Für Wunschfrei zählt auch ein Dienst, der am Vorabend beginnt und nach
Mitternacht endet; ein um 00:00 endender Dienst zählt nicht zum Folgetag.

Der Optimierer wählt unter gleichwertigen Plänen nach den bisherigen
Stunden- und Wochenzielen den Plan mit möglichst vielen erfüllten Wünschen,
vor der Bevorzugung bisheriger Einsätze. Wünsche ändern keine harten Regeln
oder geschützten Tage. Bei Zeitlimit ist eine zulässige Lösung keine Garantie
für optimal erfüllte Wünsche. Die Übersicht prüft den aktuellen Entwurf,
nicht die Ist-Zeiten; weder Plan- noch Ist-PDF geben Wünsche wieder.
