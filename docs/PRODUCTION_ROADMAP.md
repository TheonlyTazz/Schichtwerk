# Roadmap für die generische Rollen- und Regelmatrix

Aktueller Produktentscheid vom 14.12.2026: vollständiger Neustart ohne alte Mitarbeitende, Dienstpläne oder Historie. Die vorherigen speziellen Küchenregeln sind keine allgemeine Produktgrundlage mehr. Der lokale Laravel/Vue-Planer verwendet ein generisches Rollen-, Schicht- und Regelmodell mit einem separaten mathematischen Solver.

## Meilensteine

1. **Domäne und Optimierung:** stabile IDs, mehrere Rollen pro Person, frei editierbare Schichten, additive persönliche Grenzen und Mengenregeln für Tage/ISO-Wochen/Monate. Strikte Eingabeprüfung und unabhängig geprüfte Solverergebnisse. Leere Belegschaft ist gültig.
2. **Lokale Anwendung:** Rollen-/Schicht-/Mitarbeiter-CRUD, Regelmatrix, manueller Dienstplan mit Sperren, Konflikte, JSON-Sicherung und expliziter Optimierung. Neue Browserpersistenz ohne Altimport. Docker Compose mit Laravel, nginx und privatem Solver.
3. **Vollständige Zeitkontexte:** vorhandene Dienste berücksichtigen ISO-Wochenlimits, Ruhezeiten und Folgetage über Monatswechsel hinweg; offen bleiben Standortkalender, Zeitzonen und fachlich bestätigte Anrechnungsregeln.
4. **Persistenz und Versionierung:** PostgreSQL zunächst lokal, später optional Supabase; revisionsgebundene Entwürfe, unveränderliche veröffentlichte Pläne, nachvollziehbare Änderungen und sichere gleichzeitige Bearbeitung. Schemaentwurf und konkrete Ausführungsfreigabe vor jeder Datenbankänderung.
5. **Identität und Mitarbeiterportal:** Anmeldung, rollenbasierte Zugriffe, persönliche Verfügbarkeiten/Wünsche mit Freigabe und Sichtbarkeitsschutz. Produktrollen zur Schichtqualifikation sind von Zugriffsrollen zu unterscheiden.
6. **Erklärbare Planung und optionale KI:** konkrete Konfliktmengen, lesbare Änderungsvorschläge; KI kann freigegebene Wünsche interpretieren, ersetzt aber niemals harte Prüfung. Kein Versand von Personaldaten ohne Freigabe.
7. **Produktionsbetrieb:** Datenschutzkonzept, Aufbewahrung, Zugriffskontrolle, Audit, Sicherungs-/Wiederherstellungsübungen und beobachtbarer Betrieb. Keine automatische Aussage zur arbeitsrechtlichen oder DSGVO-Konformität.

Jeder abgeschlossene Schritt wird lokal mit nachvollziehbarer Prüfung committed. Keine Veröffentlichung privater Daten. php artisan test, Datenbanktests und direkte Datenbankzugriffe bleiben verboten; Migrationen/Seeder benötigen ausdrückliche Erlaubnis. Reine synthetische Domänen-/Solverprüfungen und statische Frontendprüfungen verwenden keine Datenbank.
