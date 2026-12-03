import sqlite3
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base, get_db
from app.main import app

TEST_DB_FILE = Path("test_schemaforge_meta.db")
TEST_SQLALCHEMY_DATABASE_URL = f"sqlite:///./{TEST_DB_FILE.name}"

engine = create_engine(TEST_SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    yield
    engine.dispose()
    if TEST_DB_FILE.exists():
        TEST_DB_FILE.unlink()


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def sample_customer_sqlite(tmp_path):
    db_file = tmp_path / "customer_erp.db"
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute("CREATE TABLE cust_mstr (cust_id INTEGER PRIMARY KEY, cust_nm TEXT NOT NULL)")
    cur.execute("CREATE TABLE inv_hdr (inv_id INTEGER PRIMARY KEY, cust_id INTEGER, tx_amt_net REAL)")
    cur.executemany(
        "INSERT INTO cust_mstr VALUES (?, ?)",
        [
            (1, "Alpha Ltd"),
            (2, "Beta Inc"),
            (3, "Gamma Corp"),
            (4, "Delta LLC"),
            (5, "Epsilon Co"),
        ],
    )
    cur.executemany(
        "INSERT INTO inv_hdr VALUES (?, ?, ?)",
        [
            (10, 1, 500.0),
            (11, 2, 1200.0),
            (12, 3, 750.5),
            (13, 4, 320.0),
            (14, 5, 980.0),
            (15, 1, 410.0),
        ],
    )
    conn.commit()
    conn.close()
    return f"sqlite:///{db_file.as_posix()}"
