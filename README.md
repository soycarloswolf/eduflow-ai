# EduFlow AI

**Version 0.1.0 · Local prototype · MIT**

Open-source educational administration software for small institutions.

## Español

EduFlow AI permite registrar estudiantes, crear pensiones por periodo, registrar pagos parciales y consultar saldos e indicadores en soles peruanos. Los importes se almacenan como céntimos enteros en SQLite.

### Instalación

Requiere Python 3.12 recomendado.

```sh
git clone https://github.com/soycarloswolf/eduflow-ai.git
cd eduflow-ai
python -m venv .venv
```

Activa el entorno: Windows PowerShell: `.venv\Scripts\Activate.ps1`; Linux/macOS: `source .venv/bin/activate`.

```sh
pip install -r requirements.txt
python app.py
```

Abre http://127.0.0.1:5000. Registra un estudiante ficticio, crea una pensión y registra un pago.

### Pruebas

```sh
python -m pytest -q
```

### Arquitectura

- Flask: rutas y validación.
- SQLite: estudiantes, pensiones y pagos.
- Jinja: interfaz web adaptable.
- pytest: pruebas de integración.
- GitHub Actions: ejecución automática de pruebas.

## English

EduFlow AI is a local educational administration prototype. It supports student registration, fee creation, partial payments and outstanding balance reporting. Follow the installation commands above and open http://127.0.0.1:5000.

## Roadmap

- Authentication, role-based access and audit logs.
- Institutional separation and exports.
- Document generation and optional AI integrations.

AI features are not implemented in this version. No production deployment or real personal data is supported. Use fictional data only. See SECURITY.md.

## Contributing

Open an issue to propose a change, create a branch, add tests and submit a pull request. Do not include student records or credentials.

## License

MIT.
