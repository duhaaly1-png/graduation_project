import importlib.util
from pathlib import Path
import sqlite3
import sys

import pytest

FEATURE_BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FEATURE_BACKEND_DIR.parent.parent.parent
SHARED_BACKEND_DIR = REPO_ROOT / "shared" / "backend"
LIVE_DB_PATH = REPO_ROOT / "data" / "sis_database.db"

for p in (str(FEATURE_BACKEND_DIR), str(SHARED_BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _load_feature_app():
    spec = importlib.util.spec_from_file_location(
        "timetable_feature_main", FEATURE_BACKEND_DIR / "main.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.app


def _snapshot_db(src: Path, dst: Path) -> Path:
    src_conn = sqlite3.connect(str(src))
    dst_conn = sqlite3.connect(str(dst))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dst


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory) -> Path:
    tmp_dir = tmp_path_factory.mktemp("sis_timetable_session")
    copied = _snapshot_db(LIVE_DB_PATH, tmp_dir / "test_sis_database.db")
    mp = pytest.MonkeyPatch()
    mp.setenv("SIS_DB_PATH", str(copied))
    yield copied
    mp.undo()


@pytest.fixture(scope="session")
def feature_app(test_db_path):
    return _load_feature_app()


@pytest.fixture(scope="session")
def api_client(feature_app):
    from fastapi.testclient import TestClient

    return TestClient(feature_app)


@pytest.fixture()
def writable_db_copy(test_db_path, tmp_path, monkeypatch) -> Path:
    target = _snapshot_db(test_db_path, tmp_path / "writable_timetable_sis.db")
    monkeypatch.setenv("SIS_DB_PATH", str(target))
    return target
