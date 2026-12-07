# EduFlow AI

**0.2.0-beta.1 · MIT · Local-first educational management**

[![Tests](https://github.com/soycarloswolf/eduflow-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/soycarloswolf/eduflow-ai/actions/workflows/tests.yml)

EduFlow AI es un proyecto de código abierto para experimentar con la gestión educativa, financiera y académica de pequeñas instituciones. Esta beta funcional utiliza exclusivamente datos ficticios. No es un sistema certificado ni está listo para producción.

## Módulos

| Módulo | Funciones |
|---|---|
| Core | Instituciones, estudiantes y roles administrador, operador y consulta |
| Finance | Pensiones mensuales, pagos parciales, saldos exactos en céntimos y constancias internas |
| Academic | Calificaciones de 0 a 20 y asistencia |
| Analytics | Indicadores por institución y exportación CSV compatible con Excel |
| Docs | Constancia de pago imprimible desde el navegador |
| Intelligence | Resumen opcional de indicadores agregados mediante Ollama local |

## Instalación rápida (Windows PowerShell)

Requiere Git y Python 3.11–3.13. Desde PowerShell:

```powershell
git clone https://github.com/soycarloswolf/eduflow-ai.git
cd eduflow-ai
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app init-admin
.\.venv\Scripts\python.exe -m flask --app app seed-demo
.\.venv\Scripts\python.exe app.py
```

Elige un nombre de usuario y una contraseña privada de al menos 12 caracteres al crear el administrador. El comando seed-demo es opcional y debe ejecutarse una sola vez. Abre http://127.0.0.1:5000 e inicia sesión. Para detener el servidor, presiona Ctrl+C.

### Linux/macOS

```sh
git clone https://github.com/soycarloswolf/eduflow-ai.git
cd eduflow-ai
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app app init-admin
.venv/bin/python -m flask --app app seed-demo
.venv/bin/python app.py
```

## Pruebas

Windows: `.\.venv\Scripts\python.exe -m pytest -q`. Linux/macOS: `.venv/bin/python -m pytest -q`. GitHub Actions compila el código y ejecuta la suite en Python 3.11, 3.12 y 3.13.

## Operación

1. Inicia sesión como administrador.
2. Selecciona la institución de demostración o crea una institución ficticia.
3. Registra estudiantes, pensiones, pagos, calificaciones y asistencias.
4. Consulta el historial, las constancias y los saldos; descarga el CSV.
5. Crea cuentas de operador o consulta para la institución activa.

La base de datos se guarda en instance/eduflow.sqlite3 de forma predeterminada. Las instalaciones antiguas conservan eduflow.sqlite3 si existe en el directorio de trabajo. Antes de actualizar, crea una copia privada. La migración asigna los registros antiguos a la institución de demostración.

Para hacer una copia con la aplicación detenida o en ejecución: `python -m flask --app app backup backups.sqlite3` (usa el Python del entorno virtual). No sobrescribe archivos existentes. Para restaurar, detén la aplicación y sustituye la base de datos por una copia verificada. No compartas bases de datos, exportaciones ni credenciales en GitHub.

## Inteligencia artificial (opcional)

Instala [Ollama](https://ollama.com/) y descarga un modelo local compatible, por ejemplo `ollama pull llama3.2`. Inicia Ollama. En PowerShell define `$env:EDUFLOW_OLLAMA_MODEL="llama3.2"` antes de iniciar EduFlow; en Linux/macOS usa `export EDUFLOW_OLLAMA_MODEL=llama3.2`. El modelo debe ser local y no reenviar peticiones a servicios remotos. La aplicación consulta únicamente 127.0.0.1:11434 y envía cifras agregadas, sin nombres. El resumen requiere revisión humana. Las pruebas automatizadas simulan el modelo; la ejecución con un modelo real depende de la instalación del usuario. No se necesita suscripción a una API externa.

## Configuración

- EDUFLOW_DB: ruta privada de SQLite.
- EDUFLOW_SECRET: secreto aleatorio persistente para sesiones. Si no se define, las sesiones se invalidan al reiniciar.
- EDUFLOW_HTTPS: establece 1 solo si existe HTTPS correctamente configurado.
- EDUFLOW_OLLAMA_MODEL: nombre del modelo local; vacío desactiva IA.

## Límites y seguridad

Beta local, sin despliegue público. No usar datos personales reales. No incluye facturación tributaria, integración SIAGIE, escala literal oficial, conciliación bancaria, recuperación de contraseña ni flujos de rectificación de registros. No existe auditoría independiente ni certificación de seguridad. Ver SECURITY.md. No se promete ausencia absoluta de defectos.

## English

EduFlow AI is an open-source local-first educational administration beta with multi-school isolation, role-based access, student records, fee and payment tracking, grades, attendance, printable internal receipts, CSV exports and optional local LLM summaries. Use fictional data only. Install the dependencies, run `python -m flask --app app init-admin`, optionally run `python -m flask --app app seed-demo`, then launch `python app.py` and visit http://127.0.0.1:5000. Run `python -m pytest -q` for tests. Production deployment and real personal data are not supported.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) and [SECURITY.md](SECURITY.md).

## License

MIT. See LICENSE.
