from pathlib import Path
from typing import List
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.tenants import get_current_tenant
from app.database import get_db
from app.models import DataSourceConnection, Tenant
from app.schemas import ConnectionCreate, ConnectionResponse
from app.services.profiler import SchemaProfilerService

router = APIRouter(prefix="/connections", tags=["Data Source Connections"])

BLOCKED_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata"}
PROTECTED_SYSTEM_FILES = {"schemaforge.db"}


def validate_safe_connection_uri(dialect: str, uri: str) -> None:
    """SSRF saldırılarını ve uygulamanın kendi sistem veritabanına erişimi engeller."""
    clean_uri = uri.strip()
    if dialect == "sqlite":
        if ":memory:" in clean_uri:
            return
        raw_path = clean_uri.replace("sqlite:///", "").replace("sqlite://", "").split("?")[0]
        target_name = Path(raw_path).name.lower()
        if target_name in PROTECTED_SYSTEM_FILES or ".." in raw_path:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access to protected system database or parent path traversal is forbidden.",
            )
    elif dialect in ("postgresql", "postgres"):
        parsed = urlparse(clean_uri)
        hostname = (parsed.hostname or "").lower()
        if hostname in BLOCKED_HOSTS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Connection to restricted internal metadata hosts is forbidden.",
            )


@router.post("/", response_model=ConnectionResponse, status_code=status.HTTP_201_CREATED)
def create_connection(
    payload: ConnectionCreate,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Müşteriye ait yeni bir SQLite, PostgreSQL veya BigQuery bağlantısı kaydeder ve erişimi doğrular."""
    dialect_clean = payload.dialect.lower().strip()
    if dialect_clean == "postgres":
        dialect_clean = "postgresql"

    validate_safe_connection_uri(dialect_clean, payload.connection_uri)

    try:
        with SchemaProfilerService.get_connector(dialect_clean, payload.connection_uri) as connector:
            if not connector.test_connection():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Database connection test failed. Check connection_uri and credentials.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid database connection parameters: {exc}",
        ) from exc

    conn_obj = DataSourceConnection(
        tenant_id=current_tenant.id,
        connection_name=payload.connection_name.strip(),
        dialect=dialect_clean,
        connection_uri=payload.connection_uri.strip(),
        scan_status="pending",
    )
    db.add(conn_obj)
    db.commit()
    db.refresh(conn_obj)
    return conn_obj


@router.get("/", response_model=List[ConnectionResponse])
def list_connections(
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Giriş yapan müşteriye ait tüm veritabanı bağlantılarını listeler."""
    return (
        db.query(DataSourceConnection)
        .filter(DataSourceConnection.tenant_id == current_tenant.id)
        .order_by(DataSourceConnection.created_at.desc())
        .all()
    )


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(
    connection_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Bağlantıyı ve ilişkili tüm keşif/çıktı kayıtlarını siler."""
    conn_obj = (
        db.query(DataSourceConnection)
        .filter(
            DataSourceConnection.id == connection_id,
            DataSourceConnection.tenant_id == current_tenant.id,
        )
        .first()
    )
    if not conn_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")

    db.delete(conn_obj)
    db.commit()
