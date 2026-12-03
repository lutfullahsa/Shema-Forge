from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# --- Tenant (Müşteri) Şemaları ---
class TenantCreate(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=150, examples=["Acme Analytics Corp"])
    preferred_language: str = Field(default="EN", pattern="^(EN|TR|en|tr)$")


class TenantResponse(BaseModel):
    id: str
    company_name: str
    api_key: str
    preferred_language: str
    plan_tier: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- DataSourceConnection (Veritabanı Bağlantısı) Şemaları ---
class ConnectionCreate(BaseModel):
    connection_name: str = Field(..., min_length=2, max_length=100, examples=["Production DWH"])
    dialect: str = Field(..., pattern="^(sqlite|postgresql|postgres|bigquery)$")
    connection_uri: str = Field(..., min_length=5, examples=["sqlite:///./sample_retail.db"])


class ConnectionResponse(BaseModel):
    id: str
    tenant_id: str
    connection_name: str
    dialect: str
    scan_status: str
    error_message: Optional[str] = None
    last_scanned_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Keşfedilen Tablo ve Sütun Şemaları ---
class ColumnGlossaryResponse(BaseModel):
    id: str
    raw_column_name: str
    data_type: str
    is_primary_key: bool
    inferred_fk_target: Optional[str] = None
    fk_confidence_score: float
    null_ratio: float
    distinct_count: int
    sample_values: List[Any]
    business_term: Dict[str, str]
    business_description: Dict[str, str]
    semantic_role: Optional[str] = None
    is_verified: bool

    model_config = ConfigDict(from_attributes=True)


class ColumnVerifyUpdate(BaseModel):
    business_term_en: Optional[str] = None
    business_term_tr: Optional[str] = None
    business_description_en: Optional[str] = None
    business_description_tr: Optional[str] = None
    semantic_role: Optional[str] = Field(default=None, pattern="^(identifier|measure|dimension|timestamp)$")
    is_verified: bool = True


class TableGlossaryResponse(BaseModel):
    id: str
    schema_name: str
    table_name: str
    row_count: int
    business_summary: Dict[str, str]
    inferred_domain: Optional[str] = None
    llm_tokens_used: int
    columns: List[ColumnGlossaryResponse] = []

    model_config = ConfigDict(from_attributes=True)


# --- Üretilen Çıktılar (dbt SQL, Semantic YAML, Markdown) ---
class ArtifactResponse(BaseModel):
    id: str
    artifact_type: str
    file_name: str
    version: int
    file_size_bytes: int
    content: str
    is_locked: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DiscoveryRunSummary(BaseModel):
    connection_id: str
    scan_status: str
    tables_discovered: int
    total_columns: int
    inferred_relationships: int
    total_tokens_used: int
    artifacts_generated: int
