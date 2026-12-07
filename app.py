"""EduFlow AI: local-first educational management."""
import csv
import io
import json
import os
import re
import secrets
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from http.client import HTTPConnection, HTTPException

import click
from flask import Flask, g, request, redirect, url_for, render_template, session, abort, flash, Response
from werkzeug.security import generate_password_hash, check_password_hash

VERSION = "0.2.0-beta.1"

def cents(value, maximum=1000000, allow_zero=False):
    try:
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", value or ""):
            abort(400)
        amount = Decimal(value)
        if amount > maximum or amount < 0 or (amount == 0 and not allow_zero):
            abort(400)
        return int(amount * 100)
    except (InvalidOperation, TypeError, ValueError):
        abort(400)

def fmt(value):
    return f"{value // 100}.{value % 100:02d}"

def field(name, limit=150):
    value = request.form.get(name, "").strip()
    if not value or len(value) > limit:
        abort(400)
    return value

def identifier(name):
    try:
        value = int(request.form.get(name, ""))
        if not 0 < value < 2**63:
            abort(400)
        return value
    except ValueError:
        abort(400)

def iso_date(name):
    try:
        value = field(name, 10)
        if date.fromisoformat(value).isoformat() != value:
            abort(400)
        return value
    except ValueError:
        abort(400)

def csv_text(value):
    value = str(value)
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value

def local_summary(model, facts):
    prompt = ("Resume en español los indicadores financieros agregados. "
              "No inventes datos, no identifiques estudiantes ni recomiendes sanciones. "
              "Distingue hechos de sugerencias. Datos: " + json.dumps(facts))
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    connection = HTTPConnection("127.0.0.1", 11434, timeout=30)
    try:
        connection.request("POST", "/api/generate", body=payload,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        raw = response.read(262145)
        if response.status != 200 or len(raw) > 262144:
            raise ValueError("Invalid model response")
        data = json.loads(raw)
    finally:
        connection.close()
    text = data.get("response")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty model response")
    return text[:12000]

def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    legacy = Path("eduflow.sqlite3")
    app.config.update(
        DATABASE=os.environ.get("EDUFLOW_DB", str(legacy if legacy.exists() else Path(app.instance_path) / "eduflow.sqlite3")),
        SECRET_KEY=os.environ.get("EDUFLOW_SECRET") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("EDUFLOW_HTTPS") == "1",
        MAX_CONTENT_LENGTH=32768, OLLAMA_MODEL=os.environ.get("EDUFLOW_OLLAMA_MODEL", ""),
    )
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.jinja_env.filters["money"] = fmt

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    with app.app_context():
        con = db()
        con.executescript("""
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        INSERT OR IGNORE INTO schools(id,name) VALUES(1,'Institución de demostración');
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','staff','viewer')),
            school_id INTEGER REFERENCES schools(id));
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, grade TEXT NOT NULL,
            school_id INTEGER NOT NULL REFERENCES schools(id));
        CREATE TABLE IF NOT EXISTS fees (
            id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
            period TEXT NOT NULL, cents INTEGER NOT NULL CHECK(cents>0), UNIQUE(student_id,period));
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY, fee_id INTEGER NOT NULL REFERENCES fees(id),
            cents INTEGER NOT NULL CHECK(cents>0));
        CREATE TABLE IF NOT EXISTS grades (
            id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
            subject TEXT NOT NULL, period TEXT NOT NULL, score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 2000),
            UNIQUE(student_id,subject,period));
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
            day TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('presente','ausente','tardanza')),
            UNIQUE(student_id,day));
        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
            school_id INTEGER REFERENCES schools(id), action TEXT NOT NULL, record_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
        if "school_id" not in {r["name"] for r in con.execute("PRAGMA table_info(students)")}:
            con.execute("ALTER TABLE students ADD COLUMN school_id INTEGER NOT NULL DEFAULT 1")
            con.commit()
        con.executescript("""
        CREATE INDEX IF NOT EXISTS students_school ON students(school_id);
        CREATE INDEX IF NOT EXISTS payments_fee ON payments(fee_id);
        CREATE INDEX IF NOT EXISTS audit_school ON audit(school_id);
        """)

    def audit(action, record_id=None):
        db().execute("INSERT INTO audit(user_id,school_id,action,record_id) VALUES(?,?,?,?)",
                     (g.user["id"], g.school, action, record_id))

    def student_id():
        sid = identifier("student_id")
        if not db().execute("SELECT 1 FROM students WHERE id=? AND school_id=?", (sid,g.school)).fetchone():
            abort(404)
        return sid

    def write(sql, args, action):
        try:
            with db():
                record = db().execute(sql,args).lastrowid
                audit(action,record)
        except sqlite3.IntegrityError:
            abort(409)
        flash("Registro guardado.")
        return redirect(url_for("index"))

    def fee_rows():
        return db().execute("""SELECT f.*,s.name,COALESCE(SUM(p.cents),0) AS paid
            FROM fees f JOIN students s ON s.id=f.student_id LEFT JOIN payments p ON p.fee_id=f.id
            WHERE s.school_id=? GROUP BY f.id ORDER BY f.period,s.name""",(g.school,)).fetchall()

    @app.before_request
    def authorize():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(32)
        if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf","").encode(), session["csrf"].encode()):
            abort(400)
        g.user = db().execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()
        if request.endpoint in ("login","static") or request.endpoint is None:
            return
        if g.user is None:
            return redirect(url_for("login"))
        g.school = session.get("school",1) if g.user["role"] == "admin" else g.user["school_id"]
        if not db().execute("SELECT 1 FROM schools WHERE id=?", (g.school,)).fetchone():
            abort(403)
        if request.method == "POST" and g.user["role"] == "viewer" and request.endpoint != "logout":
            abort(403)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        return response

    @app.route("/login",methods=["GET","POST"])
    def login():
        if request.method == "POST":
            username = field("username",80)
            password = field("password",256)
            row = db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            if row is None or not check_password_hash(row["password_hash"],password):
                return render_template("login.html",error="Credenciales incorrectas."),401
            session.clear()
            session["uid"] = row["id"]
            session["csrf"] = secrets.token_hex(32)
            return redirect(url_for("index"))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.cli.command("init-admin")
    @click.option("--username",prompt=True)
    @click.password_option()
    def init_admin(username,password):
        username = username.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}",username) or not 12 <= len(password) <= 256 or password != password.strip():
            raise click.ClickException("Usuario inválido o contraseña de menos de 12 caracteres (sin espacios externos).")
        with db():
            db().execute("BEGIN IMMEDIATE")
            if db().execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
                raise click.ClickException("Ya existe un administrador.")
            db().execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,'admin')",
                         (username,generate_password_hash(password)))
        click.echo("Administrador creado.")

    @app.cli.command("seed-demo")
    def seed_demo():
        with db():
            db().execute("BEGIN IMMEDIATE")
            if db().execute("SELECT 1 FROM students WHERE school_id=1").fetchone():
                raise click.ClickException("La institución de demostración no está vacía.")
            for i in range(1,4):
                sid=db().execute("INSERT INTO students(name,grade,school_id) VALUES(?,?,1)",
                                 (f"Estudiante ficticio {i}","Primaria")).lastrowid
                fid=db().execute("INSERT INTO fees(student_id,period,cents) VALUES(?,'2027-03',30000)",(sid,)).lastrowid
                if i < 3:
                    db().execute("INSERT INTO payments(fee_id,cents) VALUES(?,?)",(fid,10000*i))
        click.echo("Datos ficticios creados.")

    @app.cli.command("backup")
    @click.argument("destination",type=click.Path())
    def backup(destination):
        target = Path(destination)
        try:
            with target.open("xb"):
                pass
        except OSError as exc:
            raise click.ClickException(str(exc))
        try:
            with sqlite3.connect(target) as dest:
                db().backup(dest)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        click.echo("Copia creada. Guárdela de forma privada.")

    @app.get("/")
    def index():
        school=db().execute("SELECT * FROM schools WHERE id=?",(g.school,)).fetchone()
        students=db().execute("SELECT * FROM students WHERE school_id=? ORDER BY name",(g.school,)).fetchall()
        fees=fee_rows()
        grades=db().execute("""SELECT r.*,s.name FROM grades r JOIN students s ON s.id=r.student_id
            WHERE s.school_id=? ORDER BY r.period,r.subject,s.name""",(g.school,)).fetchall()
        attendance=db().execute("""SELECT a.*,s.name FROM attendance a JOIN students s ON s.id=a.student_id
            WHERE s.school_id=? ORDER BY a.day DESC,s.name""",(g.school,)).fetchall()
        payments=db().execute("""SELECT p.*,s.name,f.period FROM payments p JOIN fees f ON f.id=p.fee_id
            JOIN students s ON s.id=f.student_id WHERE s.school_id=? ORDER BY p.id DESC""",(g.school,)).fetchall()
        logs=db().execute("""SELECT a.*,u.username FROM audit a JOIN users u ON u.id=a.user_id
            WHERE a.school_id=? ORDER BY a.id DESC LIMIT 50""",(g.school,)).fetchall() if g.user["role"]=="admin" else []
        schools=db().execute("SELECT * FROM schools ORDER BY name").fetchall() if g.user["role"]=="admin" else []
        return render_template("index.html",version=VERSION,school=school,schools=schools,students=students,
            fees=fees,grades=grades,attendance=attendance,payments=payments,logs=logs,
            total=sum(f["cents"] for f in fees),paid=sum(f["paid"] for f in fees),today=date.today().isoformat(),
            ai_enabled=bool(app.config["OLLAMA_MODEL"]))

    @app.post("/schools")
    def school_create():
        if g.user["role"]!="admin":
            abort(403)
        return write("INSERT INTO schools(name) VALUES(?)",(field("name"),),"school.create")

    @app.post("/schools/select")
    def school_select():
        if g.user["role"]!="admin":
            abort(403)
        sid=identifier("school_id")
        if not db().execute("SELECT 1 FROM schools WHERE id=?",(sid,)).fetchone():
            abort(404)
        session["school"]=sid
        return redirect(url_for("index"))

    @app.post("/users")
    def user_create():
        if g.user["role"]!="admin":
            abort(403)
        username=field("username",80)
        password=request.form.get("password","")
        role=field("role",10)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}",username) or not 12<=len(password)<=256 or password!=password.strip() or role not in ("staff","viewer"):
            abort(400)
        return write("INSERT INTO users(username,password_hash,role,school_id) VALUES(?,?,?,?)",
                     (username,generate_password_hash(password),role,g.school),"user.create")

    @app.post("/students")
    def student():
        return write("INSERT INTO students(name,grade,school_id) VALUES(?,?,?)",
                     (field("name"),field("grade",80),g.school),"student.create")

    @app.post("/fees")
    def fee():
        period=field("period",7)
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",period) or period.startswith("0000"):
            abort(400)
        return write("INSERT INTO fees(student_id,period,cents) VALUES(?,?,?)",
                     (student_id(),period,cents(request.form.get("amount"))),"fee.create")

    @app.post("/payments")
    def payment():
        amount=cents(request.form.get("amount"))
        fid=identifier("fee_id")
        with db():
            db().execute("BEGIN IMMEDIATE")
            row=db().execute("""SELECT f.cents-COALESCE(SUM(p.cents),0) AS balance
                FROM fees f JOIN students s ON s.id=f.student_id LEFT JOIN payments p ON p.fee_id=f.id
                WHERE f.id=? AND s.school_id=? GROUP BY f.id""",(fid,g.school)).fetchone()
            if row is None:
                abort(404)
            if amount>row["balance"]:
                abort(400)
            pid=db().execute("INSERT INTO payments(fee_id,cents) VALUES(?,?)",(fid,amount)).lastrowid
            audit("payment.create",pid)
        flash("Pago registrado.")
        return redirect(url_for("index"))

    @app.post("/grades")
    def grade():
        return write("INSERT INTO grades(student_id,subject,period,score) VALUES(?,?,?,?)",
                     (student_id(),field("subject",100),field("period",40),cents(request.form.get("score"),20,True)),
                     "grade.create")

    @app.post("/attendance")
    def attend():
        status=field("status",10)
        if status not in ("presente","ausente","tardanza"):
            abort(400)
        return write("INSERT INTO attendance(student_id,day,status) VALUES(?,?,?)",
                     (student_id(),iso_date("day"),status),"attendance.create")

    @app.get("/receipts/<int:pid>")
    def receipt(pid):
        if pid>=2**63:
            abort(404)
        row=db().execute("""SELECT p.*,s.name,s.grade,f.period,sc.name AS school
            FROM payments p JOIN fees f ON f.id=p.fee_id JOIN students s ON s.id=f.student_id
            JOIN schools sc ON sc.id=s.school_id WHERE p.id=? AND s.school_id=?""",(pid,g.school)).fetchone()
        if row is None:
            abort(404)
        return render_template("receipt.html",payment=row)

    @app.get("/reports/fees.csv")
    def report():
        out=io.StringIO()
        writer=csv.writer(out)
        writer.writerow(["Estudiante","Periodo","Pensión (PEN)","Pagado (PEN)","Saldo (PEN)"])
        for row in fee_rows():
            writer.writerow([csv_text(row["name"]),csv_text(row["period"]),fmt(row["cents"]),fmt(row["paid"]),fmt(row["cents"]-row["paid"])])
        return Response("\ufeff"+out.getvalue(),content_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":"attachment; filename=eduflow-pensiones.csv"})

    @app.post("/insights")
    def insights():
        model=app.config["OLLAMA_MODEL"]
        if not model:
            abort(503)
        rows=fee_rows()
        facts={"pensiones":len(rows),"total_PEN":fmt(sum(r["cents"] for r in rows)),
               "pagado_PEN":fmt(sum(r["paid"] for r in rows))}
        try:
            summary=local_summary(model,facts)
        except (OSError,HTTPException,ValueError,TypeError,AttributeError):
            return render_template("insights.html",summary="No se pudo consultar el modelo local. Revise Ollama y el nombre del modelo."),502
        return render_template("insights.html",summary=summary)

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(413)
    @app.errorhandler(503)
    def error(exc):
        return render_template("error.html",code=exc.code),exc.code

    return app

if __name__=="__main__":
    create_app().run(host="127.0.0.1",debug=False)
