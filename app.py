import os
import sqlite3
import secrets
from decimal import Decimal, InvalidOperation
from flask import Flask, g, request, redirect, url_for, render_template, session, abort

def create_app(config=None):
    app = Flask(__name__)
    app.config.update(DATABASE=os.environ.get("EDUFLOW_DB", "eduflow.sqlite3"),
                      SECRET_KEY=os.environ.get("EDUFLOW_SECRET") or secrets.token_hex(32))
    if config:
        app.config.update(config)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close(error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    with app.app_context():
        db().executescript("""
        CREATE TABLE IF NOT EXISTS students (
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, grade TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS fees (
          id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
          period TEXT NOT NULL, cents INTEGER NOT NULL CHECK(cents > 0),
          UNIQUE(student_id, period));
        CREATE TABLE IF NOT EXISTS payments (
          id INTEGER PRIMARY KEY, fee_id INTEGER NOT NULL REFERENCES fees(id),
          cents INTEGER NOT NULL CHECK(cents > 0));
        """)

    def money(value):
        try:
            amount = Decimal(value)
            if not amount.is_finite() or amount <= 0 or amount > 1000000 or amount != amount.quantize(Decimal("0.01")):
                abort(400)
            return int(amount * 100)
        except (InvalidOperation, ValueError, TypeError):
            abort(400)

    @app.before_request
    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(32)
        if request.method == "POST" and not secrets.compare_digest(request.form.get("csrf", ""), session["csrf"]):
            abort(400)

    @app.get("/")
    def index():
        students = db().execute("SELECT * FROM students ORDER BY name").fetchall()
        fees = db().execute("""SELECT f.*, s.name, COALESCE(SUM(p.cents),0) AS paid
            FROM fees f JOIN students s ON s.id=f.student_id
            LEFT JOIN payments p ON p.fee_id=f.id GROUP BY f.id ORDER BY f.period""").fetchall()
        total = sum(f["cents"] for f in fees)
        paid = sum(f["paid"] for f in fees)
        return render_template("index.html", students=students, fees=fees, total=total, paid=paid)

    @app.post("/students")
    def student():
        name = request.form.get("name", "").strip()
        grade = request.form.get("grade", "").strip()
        if not name or not grade or len(name)>150 or len(grade)>80:
            abort(400)
        with db():
            db().execute("INSERT INTO students(name,grade) VALUES (?,?)", (name,grade))
        return redirect(url_for("index"))

    @app.post("/fees")
    def fee():
        period = request.form.get("period", "").strip()
        if not period or len(period)>40:
            abort(400)
        try:
            with db():
                db().execute("INSERT INTO fees(student_id,period,cents) VALUES (?,?,?)",
                             (request.form.get("student_id"),period,money(request.form.get("amount"))))
        except sqlite3.IntegrityError:
            abort(400)
        return redirect(url_for("index"))

    @app.post("/payments")
    def payment():
        amount = money(request.form.get("amount"))
        fee_id = request.form.get("fee_id")
        with db():
            db().execute("BEGIN IMMEDIATE")
            row = db().execute("""SELECT f.cents-COALESCE(SUM(p.cents),0) AS balance
                FROM fees f LEFT JOIN payments p ON p.fee_id=f.id WHERE f.id=? GROUP BY f.id""",
                (fee_id,)).fetchone()
            if row is None or amount > row["balance"]:
                abort(400)
            db().execute("INSERT INTO payments(fee_id,cents) VALUES (?,?)",(fee_id,amount))
        return redirect(url_for("index"))

    return app

if __name__ == "__main__":
    create_app().run()
