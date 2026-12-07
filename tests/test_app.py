import pytest
from app import create_app

@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"), "SECRET_KEY": "test"})
    return app.test_client()

def post(client, path, **data):
    client.get("/")
    with client.session_transaction() as session:
        data["csrf"] = session["csrf"]
    return client.post(path, data=data)

def test_dashboard(client):
    assert client.get("/").status_code == 200

def test_payment_flow(client):
    assert post(client,"/students",name="Demo",grade="Primaria").status_code == 302
    assert post(client,"/fees",student_id=1,period="2027-03",amount="300").status_code == 302
    assert post(client,"/payments",fee_id=1,amount="100").status_code == 302
    assert b"200.00" in client.get("/").data
    assert post(client,"/payments",fee_id=1,amount="201").status_code == 400
    assert post(client,"/payments",fee_id=1,amount="200").status_code == 302

def test_validation(client):
    assert client.post("/students",data={"name":"Demo"}).status_code == 400
    assert post(client,"/students",name="",grade="Primaria").status_code == 400
    assert post(client,"/fees",student_id=99,period="2027-03",amount="100").status_code == 400
    assert post(client,"/payments",fee_id=1,amount="-1").status_code == 400
