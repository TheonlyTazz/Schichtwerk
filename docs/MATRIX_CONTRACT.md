# Role and rule matrix contract — 2026-12-14

The latest user decision replaces the previous kitchen-specific prototype. Start fresh with zero employees, shifts, assignments and coverage rules. Roles may be initially named Betriebsleiter, stellvertretende Betriebsleiter, Koch-1, Koch-2 and Beikoch; they contain no staffing assumptions. Remove the former roster and historical data; no legacy migration or import. The only browser storage key is schichtwerk.matrix.v2; remove the obsolete schichtwerk.v1 key on initialization after the new state has been saved successfully.

The canonical TypeScript interfaces are application/resources/js/domain/types.ts. The Python service accepts the same JSON structure. Use integer minutes and stable IDs. ISO weekdays are Monday=1 through Sunday=7. Null constraint limits mean no additional limit; arrays and booleans are explicit. No hardcoded 2+1 baseline, productive/admin/trainee classes, administration pairs or automatic weekend rotation.

## Semantics

- An employee can hold multiple roles. Their role constraints and personal constraints all apply: take the smallest non-null maximum and intersect available weekdays. Personal rules add restrictions; they cannot silently relax a role rule. unavailableDates block work for the entire person.
- Shift allRoles=true allows all employees with roles. Otherwise at least one employee role must be in shift.roleIds; that list must be nonempty. Multiple different shifts may be assigned to one person/day if intervals do not overlap, rest and working-time constraints hold. Same employee/shift/date cannot be assigned twice. A shift ending before its start crosses midnight; equal start/end is invalid. Net duration is elapsed clock minutes minus breakMinutes, strictly positive.
- A coverage rule filters assignments by any selected employee role and any selected shift (OR within each filter, AND between filters). Empty role/shift filters mean all. Several rules apply together (AND). metric=employees counts distinct employee IDs per matching period, never one per role or shift. metric=assignments counts matching shifts. Exact bounds use min=max; either bound may be null but not both. Bound values are nonnegative integers. Zero is meaningful.
- Select matching days of the visible month by rule.weekdays (nonempty) and optional rule.dates (empty means any date). Scope day creates one bound per selected date; week groups selected dates by ISO week; month groups all selected dates. Weekly rules at a month boundary apply only to the days in the visible month, explicitly warn in the UI. No claim of full cross-month labor accounting. Employee weekly caps use the visible ISO-week days as well. Month changes must preserve other months' newly created assignments, not discard them.
- Assignments may contain dates from multiple newly planned months. The grid and optimizer operate on state.month. Returned optimized assignments contain ONLY that month; frontend merges them with unaffected other-month assignments. Locked current-month assignments are immutable; incompatible locks produce errors, never unlocked automatically. No legacy historical archives.
- minRestMinutes and maxMinutesPerDay remain explicit global settings (initially 660 and 600), editable. Always enforce nonoverlap and eligibility. Global objective demand minimizes actual work minutes (no implicit targets); targets minimizes total absolute monthly deviations for employees with explicit non-null targetMinutes, then keeps work small. Targets are soft, never rewritten.
- Positive staffing requirements with zero employees are infeasible with a readable explanation. An empty setup with no unmet requirements is a valid empty result. Invalid references and malformed values fail early; no guessing or fallback data.

## Frontend domain exports

- state.ts: createEmptyPlanner():PlannerState, loadPlanner():PlannerState, savePlanner(state):void.
- validation.ts: validatePlanner(input:unknown):PlannerState; validates schema, finite integers, dates, unique IDs, all references, no malformed field defaults.
- constraints.ts: checkAssignments(state, assignments=state.assignments):Issue[], shiftMinutes(shift):number, effectiveConstraints(employee,roles):EmployeeConstraints, daysInMonth(month):string[], rulePeriods(rule,month):RulePeriod[], allowedForEmployee(shift,employee):boolean.

## API

POST /api/matrix/optimize accepts PlannerState; response OptimizeResult. Invalid input returns HTTP 400 with {error:string}. Unexpected failures return HTTP 500 without sensitive tracebacks. No database or external AI service is involved. No solver result is applied until validated in frontend. This is still local-only with browser persistence, not a production authentication/persistence milestone.

Globale Mitarbeiterregeln: maximal 11 Arbeitstage in Folge als editierbare gemeinsame Grenze. Rollen und persönliche Grenzen dürfen diese nur verschärfen. Schema 3 ergänzt diese Einstellung; bestehende Matrix-Daten aus Schema 2 werden validiert und ohne Verlust übernommen. Der Browser-Schlüssel bleibt unverändert. Prüfung am Monatsrand weiterhin auf sichtbare Tage beschränkt.


## Planzeilen und Schichtkombinationen (Schema 4)

Jede Schicht hat einen frei benennbaren Bereich (`planRow`). Pro Person entstehen beliebig viele Planzeilen aus ihren rollenberechtigten Schichten, z. B. Verwaltung und Operativ. Die Person bleibt ein Datensatz: Kopfzahlen, Tages-/Wochenstunden, Folgetage, Ruhezeiten und Vertragsziel werden ueber alle Zeilen gemeinsam geprueft. Bestehende Einsaetze bleiben sichtbar, auch wenn ihre Rollenfreigabe spaeter entfaellt.

`companionShiftIds` verknuepft Schichten gegenseitig: beide muessen fuer dieselbe Person am selben Startdatum geplant werden. Verkettete Gruppen mit mehr als zwei Schichten sind moeglich. Der Editor pflegt die Gegenrichtung automatisch. Die manuelle Planung fuegt die gesamte Gruppe hinzu bzw. entfernt sie; jede betroffene Sperre verhindert das Entfernen. Der Optimierer erzwingt die Verknuepfung und alle Rollen-/Zeitregeln gleichzeitig. Unmoegliche Kombinationen werden nicht still aufgeloest. Ein Bereich ist eine Darstellung, keine zusaetzliche Person oder Qualifikation.

Vorhandene Matrix-Daten der Versionen 2 und 3 werden ausdruecklich nach Schema 4 uebernommen: bestehende Schichten erhalten den Bereich Allgemein und keine Verknuepfung. Es werden keine fachlichen Kombinationen aus Kuerzeln geraten. Der Browser-Speicherschluessel bleibt unveraendert. Neue Schichten und Links werden im aktuellen Browser gespeichert; keine Datenbankaenderung.

## Wochenstunden als Vertragsziel (Schema 5)

Die Eingabe erfolgt als Dezimalstunden pro Woche (`weeklyTargetMinutes` intern in ganzen Minuten). Bestehende Zahlen bleiben auf ausdruecklichen Nutzerwunsch unveraendert: aus 38,5 im bisherigen Monatsfeld werden 38,5 Wochenstunden. Die validierte Uebernahme aus Schema 2/3/4 benennt `targetMinutes` um und behaelt alle anderen Daten bei.

Fuer den Monatsoptimierer wird das weiche Soll aus Wochenminuten mal Kalendertagen geteilt durch sieben abgeleitet und auf ganze Minuten gerundet. Beispiel: 38,5 Std./Woche ergeben im Dezember 2026 170,5 Std. und im Februar 2027 154 Std. Ein Monatswechsel berechnet das Soll neu; der Wochenvertrag bleibt gleich. Dies ist ein durchschnittliches Wochenziel, keine verbindliche gleiche Stundenzahl fuer jede ISO-Woche. Bestehende Wochenhoechstgrenzen bleiben eigenstaendige harte Regeln. Das Ziel wirkt im Modus Vertragsziele; der Modus Bedarf minimiert weiterhin Arbeitszeit ohne Auffuellen auf Vertragsstunden.

## Soft weekly goals and visible hour totals (schema 6)

preferredDaysPerWeek is optional (null disables it), integer 1-7. Weekly worked days count a person once per date across all planning rows. Partial ISO weeks use the visible calendar-day fraction. Hard rules remain binding. The optimizer first solves the existing objective; a second optimization improves weekly workday deviations without degrading that objective. Demand mode never adds work solely to fill the preferred week. Existing data upgrades with the goal disabled. The schedule shows person-level monthly target, planned hours and difference once across all rows; planned hours are not recorded attendance.

## Vacation and day-off requests (schema 7)

Urlaub & Wunschfrei provides a monthly calendar and requests with pending/approved/rejected states. Only approved requests block assignments. Blocks are the union of approved date ranges and independent employee unavailableDates; reversing approval never removes independent absences. Pending wishes do not affect optimization yet. Existing assignments and locks are preserved and conflicts are shown. No leave quota, payroll credit, authentication or protected approval workflow is claimed: this is a local planning panel. Requests store only person, type, dates and status, no medical details. Legacy schema 2-6 upgrades with an empty request list.
