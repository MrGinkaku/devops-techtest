import os

os.environ["UPLOAD_DIR"] = "/tmp/test-uploads"
os.environ["DATABASE_URL"] = "postgresql://x:x@127.0.0.1:1/x"

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

main.init_db = lambda: None  # tidak butuh DB untuk unit test
client = TestClient(main.app)


def test_healthz():
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_index_served():
    assert "Notes" in client.get("/").text


def test_readyz_503_without_db():
    assert client.get("/readyz").status_code == 503


def test_note_validation():
    assert client.post("/api/notes", json={"text": "   "}).status_code == 422
