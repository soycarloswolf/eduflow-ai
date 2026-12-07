import sqlite3
import pytest
from app import create_app

PASSWORD = "DemoPassword123!"

@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"), "SECRET_KEY": "test"})
    result = app.test_cli_runner().invoke(args=["init-admin", "--username", "admin", "--password", PASSWORD])
    assert result.exit_code == 0, result.output
    return app

def post(client,path,**data):
    client.get("/login")
    with client.session_transaction() as session:
        data["csrf"] = session["csrf"]
    return client.post(path,data=data)

def login(client,username="admin",password=PASSWORD):
    return post(client,"/login",username=username,password=password)

@pytest.fixture
def client(app):
    client = app.test_client()
    assert login(client).status_code == 302
    return client

def student(client,name="Demo"):
    assert post(client,"/students",name=name,grade="Primaria").status_code == 302

def fee(client,student_id=1,amount="300"):
    return post(client,"/fees",student_id=student_id,period="2027-03",amount=amount)

def test_authentication(app):
    client=app.test_client()
    assert client.get("/").status_code==302
    assert client.get("/reports/fees.csv").status_code==302
    assert login(client,password="wrong").status_code==401
    assert login(client).status_code==302
    assert client.get("/").status_code==200
    assert post(client,"/logout").status_code==302
    assert client.get("/").status_code==302

def test_dashboard(client):
    response=client.get("/")
    assert response.status_code==200
    assert b"EduFlow" in response.data
    assert response.headers["X-Frame-Options"]=="DENY"
    assert response.headers["Cache-Control"]=="no-store"

def test_csrf_and_validation(client):
    assert client.post("/students",data={"name":"Demo"}).status_code==400
    assert post(client,"/students",name="",grade="Primaria").status_code==400
    assert post(client,"/students",name="X"*151,grade="Primaria").status_code==400
    assert fee(client,student_id=99).status_code==404
    student(client)
    assert post(client,"/fees",student_id=1,period="2027-13",amount="100").status_code==400

@pytest.mark.parametrize("amount",["0","-1","0.001","NaN","Infinity","1e2","1000000.01",""])
def test_invalid_amount(client,amount):
    student(client)
    assert fee(client,amount=amount).status_code==400

def test_financial_flow(client):
    student(client)
    assert fee(client).status_code==302
    assert fee(client).status_code==409
    assert post(client,"/payments",fee_id=1,amount="100").status_code==302
    assert b"200.00" in client.get("/").data
    assert post(client,"/payments",fee_id=1,amount="201").status_code==400
    assert post(client,"/payments",fee_id=1,amount="200").status_code==302
    assert post(client,"/payments",fee_id=1,amount="0.01").status_code==400
    assert b"300.00" in client.get("/").data
    assert b"100.00" in client.get("/receipts/1").data
    assert client.get("/receipts/999").status_code==404
    assert "Demo,2027-03,300.00,300.00,0.00" in client.get("/reports/fees.csv").get_data(as_text=True)

def test_exact_money(client):
    student(client)
    assert fee(client,amount="0.30").status_code==302
    assert post(client,"/payments",fee_id=1,amount="0.10").status_code==302
    assert post(client,"/payments",fee_id=1,amount="0.20").status_code==302
    assert "0.30,0.30,0.00" in client.get("/reports/fees.csv").get_data(as_text=True)

def test_academic(client):
    student(client)
    assert post(client,"/grades",student_id=1,subject="Matematica",period="I",score="20").status_code==302
    assert post(client,"/grades",student_id=1,subject="Lengua",period="I",score="0").status_code==302
    assert post(client,"/grades",student_id=1,subject="Ciencia",period="I",score="20.01").status_code==400
    assert post(client,"/grades",student_id=1,subject="Matematica",period="I",score="18").status_code==409
    assert post(client,"/attendance",student_id=1,day="2027-03-01",status="presente").status_code==302
    assert post(client,"/attendance",student_id=1,day="2027-02-30",status="presente").status_code==400
    assert post(client,"/attendance",student_id=1,day="2027-03-01",status="ausente").status_code==409
    assert b"Matematica" in client.get("/").data

def test_school_isolation_and_roles(app,client):
    student(client,"OnlySchoolOne")
    assert fee(client).status_code==302
    assert post(client,"/payments",fee_id=1,amount="25").status_code==302
    assert post(client,"/schools",name="School Two").status_code==302
    assert post(client,"/schools/select",school_id=2).status_code==302
    assert b"OnlySchoolOne" not in client.get("/").data
    assert client.get("/receipts/1").status_code==404
    assert fee(client,student_id=1).status_code==404
    assert post(client,"/payments",fee_id=1,amount="25").status_code==404
    assert post(client,"/grades",student_id=1,subject="Math",period="I",score="10").status_code==404
    assert post(client,"/attendance",student_id=1,day="2027-03-01",status="presente").status_code==404
    assert post(client,"/users",username="viewer",password=PASSWORD,role="viewer").status_code==302
    assert post(client,"/users",username="staff",password=PASSWORD,role="staff").status_code==302
    viewer=app.test_client()
    assert login(viewer,"viewer").status_code==302
    assert post(viewer,"/students",name="Forbidden",grade="Primaria").status_code==403
    assert viewer.get("/reports/fees.csv").status_code==200
    staff=app.test_client()
    assert login(staff,"staff").status_code==302
    assert post(staff,"/schools/select",school_id=1).status_code==403
    assert post(staff,"/users",username="other",password=PASSWORD,role="staff").status_code==403
    assert post(staff,"/schools",name="Forbidden").status_code==403
    student(staff,"OnlySchoolTwo")
    assert b"OnlySchoolTwo" in staff.get("/").data
    assert b"OnlySchoolOne" not in staff.get("/reports/fees.csv").data
    assert b"student.create" in client.get("/").data

def test_export_formula_escape(client):
    student(client,"=1+1")
    assert fee(client).status_code==302
    assert "'=1+1" in client.get("/reports/fees.csv").get_data(as_text=True)

def test_ai_disabled(client):
    assert post(client,"/insights").status_code==503

def test_ai_only_aggregate(app,client,monkeypatch):
    student(client,"Private Student Name")
    assert fee(client).status_code==302
    app.config["OLLAMA_MODEL"]="test-model"
    def fake(model,facts):
        assert model=="test-model"
        assert facts=={"pensiones":1,"total_PEN":"300.00","pagado_PEN":"0.00"}
        return "Resumen verificado"
    monkeypatch.setattr("app.local_summary",fake)
    assert b"Resumen verificado" in post(client,"/insights").data
    def fail(*args):
        raise OSError("offline")
    monkeypatch.setattr("app.local_summary",fail)
    assert post(client,"/insights").status_code==502

def test_seed_and_backup(app,tmp_path):
    runner=app.test_cli_runner()
    assert runner.invoke(args=["seed-demo"]).exit_code==0
    assert runner.invoke(args=["seed-demo"]).exit_code!=0
    target=tmp_path/"backup.sqlite3"
    assert runner.invoke(args=["backup",str(target)]).exit_code==0
    assert runner.invoke(args=["backup",str(target)]).exit_code!=0
    with sqlite3.connect(target) as con:
        assert con.execute("SELECT COUNT(*) FROM students").fetchone()[0]==3

def test_legacy_migration(tmp_path):
    path=tmp_path/"old.sqlite3"
    with sqlite3.connect(path) as con:
        con.executescript("CREATE TABLE students(id INTEGER PRIMARY KEY,name TEXT NOT NULL,grade TEXT NOT NULL); INSERT INTO students VALUES(1,'Old Demo','Primaria');")
    app=create_app({"TESTING":True,"DATABASE":str(path),"SECRET_KEY":"test"})
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT school_id FROM students").fetchone()[0]==1
    assert app.test_cli_runner().invoke(args=["init-admin","--username","admin","--password",PASSWORD]).exit_code==0
    client=app.test_client()
    assert login(client).status_code==302
    assert b"Old Demo" in client.get("/").data
