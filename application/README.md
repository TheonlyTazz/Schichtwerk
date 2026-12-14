# Schichtwerk Laravel foundation

Run this application through the repository-root Docker Compose stack; see ../docs/LOCAL_DEVELOPMENT.md. The Vue/Inertia entry page links to the preserved prototype. There is no Laravel scheduling persistence or authentication yet.

No Composer lifecycle hook runs migrations, creates databases or seeds data. Dependency resolution was performed with scripts disabled. File sessions/cache and synchronous jobs keep the foundation independent of a database. No tests or database commands are authorized; do not use php artisan test.

Safe source checks after installing dependencies: `composer validate --strict`, `npm run typecheck`, `npm run build`, and PHP syntax lint. No generated starter migrations, seeders or database test harness are included.
