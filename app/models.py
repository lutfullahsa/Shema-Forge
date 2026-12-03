import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class Tenant(Base):
    """SaaS platformunu kullanan her bir müşteri şirketi temsil eder."""
    __tablename__ = "tenants"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    company_name = Column(String(150), nullable=False)
    api_key = Column(String(64), unique=True, nullable=False, index=True)
    preferred_language = Column(String(5), default="EN", nullable=False)  # EN veya TR
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    connections = relationship("DataSourceConnection", back_populates="tenant", cascade="all, delete-orphan")


class DataSourceConnection(Base):
    """Müşterinin analiz edilecek hedef veritabanı bağlantısı (PostgreSQL, BigQuery, SQLite)."""
    __tablename__ = "data_source_connections"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    connection_name = Column(String(100), nullable=False)
    dialect = Column(String(30), nullable=False)  # sqlite, postgresql, bigquery
    connection_uri = Column(Text, nullable=False)

    # UX Durum Takibi
    scan_status = Column(String(20), default="pending", nullable=False)  # pending, scanning, completed, failed
    error_message = Column(Text, nullable=True)
    last_scanned_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    tenant = relationship("Tenant", back_populates="connections")
    tables = relationship("DiscoveredTable", back_populates="connection", cascade="all, delete-orphan")
    artifacts = relationship("GeneratedArtifact", back_populates="connection", cascade="all, delete-orphan")


class DiscoveredTable(Base):
    """Hedef veritabanından çıkarılan ham tablo meta verileri."""
    __tablename__ = "discovered_tables"
    __table_args__ = (
        UniqueConstraint("connection_id", "schema_name", "table_name", name="uq_connection_schema_table"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    connection_id = Column(String(36), ForeignKey("data_source_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    schema_name = Column(String(100), default="public", nullable=False)
    table_name = Column(String(150), nullable=False)
    row_count = Column(Integer, default=0)

    # Çift Dilli AI Özeti: {"en": "...", "tr": "..."}
    business_summary = Column(JSON, default=dict)
    inferred_domain = Column(String(80), nullable=True)  # Örn: Finance, CRM, E-Commerce
    llm_tokens_used = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    connection = relationship("DataSourceConnection", back_populates="tables")
    columns = relationship("DiscoveredColumn", back_populates="table", cascade="all, delete-orphan")


class DiscoveredColumn(Base):
    """Ham sütun profili, istatistiksel dağılımı ve çift dilli iş sözlüğü karşılığı."""
    __tablename__ = "discovered_columns"
    __table_args__ = (
        UniqueConstraint("table_id", "raw_column_name", name="uq_table_column"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    table_id = Column(String(36), ForeignKey("discovered_tables.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_column_name = Column(String(150), nullable=False)
    data_type = Column(String(50), nullable=False)
    is_primary_key = Column(Boolean, default=False)
    inferred_fk_target = Column(String(200), nullable=True)  # Örn: "customers.id"
    fk_confidence_score = Column(Float, default=0.0)
    null_ratio = Column(Float, default=0.0)
    distinct_count = Column(Integer, default=0)
    sample_values = Column(JSON, default=list)

    # Çift Dilli İş Terimleri Sözlüğü: {"en": "Active User Flag", "tr": "Aktif Kullanıcı Bayrağı"}
    business_term = Column(JSON, default=dict)
    business_description = Column(JSON, default=dict)
    semantic_role = Column(String(30), nullable=True)  # dimension, measure, identifier, timestamp

    # Human-in-the-Loop (Analist Doğrulaması)
    is_verified = Column(Boolean, default=False)

    table = relationship("DiscoveredTable", back_populates="columns")


class GeneratedArtifact(Base):
    """Üretilen Semantic Layer YAML, dbt SQL modelleri ve Markdown sözlük çıktıları."""
    __tablename__ = "generated_artifacts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    connection_id = Column(String(36), ForeignKey("data_source_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    artifact_type = Column(String(50), nullable=False)  # dbt_model, semantic_yaml, glossary_md
    file_name = Column(String(150), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    file_size_bytes = Column(Integer, default=0)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    connection = relationship("DataSourceConnection", back_populates="artifacts")
