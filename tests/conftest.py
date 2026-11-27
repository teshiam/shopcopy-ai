import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.db import init_db


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "llm_provider", "template")
    monkeypatch.setattr(settings, "shopify_store", "")
    monkeypatch.setattr(settings, "shopify_access_token", "")
    init_db()
    # No `with` block: the lifespan would re-run init_db, which we've already done.
    return TestClient(main.app)
