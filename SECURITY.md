# Security / Seguridad

EduFlow AI is a local beta for fictional data only. It is not approved for processing real student information or public deployment.

Implemented controls: Werkzeug password hashing, authenticated sessions, CSRF validation, role checks, school-scoped queries, parameterized SQL, exact integer accounting, atomic payment balance validation, escaping in templates and CSV, security headers, and database ignore rules.

Remaining risks: no independent security audit, rate limiting, account recovery, password rotation UI, immutable audit log, database encryption, production server, TLS setup, regulatory compliance review or restore automation. Restrict access to the local machine and keep backups private. The optional AI adapter sends aggregates to a loopback HTTP endpoint; use a truly local model and verify its output.

Report suspected vulnerabilities privately to the repository owner using GitHub's private vulnerability reporting if enabled. Do not post credentials, personal data or private database files in public issues. Include a minimal fictional reproduction, affected version, impact and suggested remediation.

## Español

No utilizar datos reales ni publicar este servidor en Internet. Mantener bases de datos, contraseñas y copias de seguridad fuera del repositorio. Informar vulnerabilidades de forma privada.
