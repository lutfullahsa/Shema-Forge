import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class Tenant(Base):
    """SaaS platformunu kullanan her bir kurumsal müşteriyi (kiracıyı) temsil eder."""
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_name: Mapped[str] = mapped_column(String(150), nullable=False)
    api_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    preferred_language: Mapped[str] = mapped_column(String(5), default="EN", nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(20), default="free", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    connections: Mapped[List["DataSourceConnection"]] = relationship(
        "DataSourceConnection", back_populates="tenant", cascade="all, delete-orphan"
    )


class DataSourceConnection(Base):
    """Müşteriye ait harici veritabanı veya veri ambarı bağlantısı (PostgreSQL, BigQuery, SQLite)."""
    __tablename__ = "data_source_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_name: Mapped[str] = mapped_column(String(100), nullable=False)
    dialect: Mapped[str] = mapped_column(String(30), nullable=False)
    connection_uri: Mapped[str] = mapped_column(Text, nullable=False)
    scan_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_scanned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="connections")
    discovered_tables: Mapped[List["DiscoveredTable"]] = relationship(
        "DiscoveredTable", back_populates="connection", cascade="all, delete-orphan"
    )
    artifacts: Mapped[List["GeneratedArtifact"]] = relationship(
        "GeneratedArtifact", back_populates="connection", cascade="all, delete-orphan"
    )


class DiscoveredTable(Base):
    """Veritabanında keşfedilen ham tablo ve AI tarafından üretilen çift dilli iş özeti."""
    __tablename__ = "discovered_tables"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_source_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    schema_name: Mapped[str] = mapped_column(String(100), default="public", nullable=False)
    table_name: Mapped[str] = mapped_column(String(150), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    business_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    inferred_domain: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    llm_tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    connection: Mapped["DataSourceConnection"] = relationship("DataSourceConnection", back_populates="discovered_tables")
    columns: Mapped[List["DiscoveredColumn"]] = relationship(
        "DiscoveredColumn", back_populates="table", cascade="all, delete-orphan"
    )


class DiscoveredColumn(Base):
    """Tablo içindeki her bir sütunun profil istatistikleri, FK ilişkisi ve iş sözlüğü kaydı."""
    __tablename__ = "discovered_columns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    table_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("discovered_tables.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_column_name: Mapped[str] = mapped_column(String(150), nullable=False)
    data_type: Mapped[str] = mapped_column(String(50), nullable=False)
    is_primary_key: Mapped[bool] = mapped_column(Boolean, default=False)
    inferred_fk_target: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    fk_confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    null_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    distinct_count: Mapped[int] = mapped_column(Integer, default=0)
    sample_values: Mapped[List[Any]] = mapped_column(JSON, default=list)
    business_term: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    business_description: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    semantic_role: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    table: Mapped["DiscoveredTable"] = relationship("DiscoveredTable", back_populates="columns")


class GeneratedArtifact(Base):
    """Üretilen Semantic Layer YAML, dbt model SQL ve Markdown İş Sözlüğü çıktıları."""
    __tablename__ = "generated_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    connection_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_source_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(30), nullable=False)
    file_name: Mapped[str] = mapped_column(String(150), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    connection: Mapped["DataSourceConnection"] = relationship("DataSourceConnection", back_populates="artifacts")
