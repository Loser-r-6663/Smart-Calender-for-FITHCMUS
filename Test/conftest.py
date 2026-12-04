from pathlib import Path
import sys
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

@pytest.fixture(autouse=True)
def isolated_owner_store(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_TASK_DB_DIR", str(tmp_path / "owner-stores"))


@pytest.fixture(autouse=True)
def offline_requests(monkeypatch):
    from requests import ConnectionError

    def blocked(*args, **kwargs):
        raise ConnectionError("Unmocked HTTP is disabled in the offline test suite")

    monkeypatch.setattr("requests.sessions.Session.request", blocked)
