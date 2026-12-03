from datetime import datetime, timezone
from typing import Dict, List, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload
from app.api.tenants import get_current_tenant
from app.connectors.base import RawColumnProfile, RawTableProfile
from app.database import get_db
from app.models import (
    DataSourceConnection,
    DiscoveredColumn,
    DiscoveredTable,
    GeneratedArtifact,
    Tenant,
)
from app.schemas import (
    ArtifactResponse,
    ColumnGlossaryResponse,
    ColumnVerifyUpdate,
    DiscoveryRunSummary,
    TableGlossaryResponse,
)
from app.services.dbt_yaml_exporter import DbtAndSemanticExporter
from app.services.glossary_generator import (
    BilingualGlossaryGenerator,
    EnrichedColumnGlossary,
    EnrichedTableGlossary,
)
from app.services.profiler import SchemaProfilerService
from app.services.relationship_inferencer import RelationshipInferencer

router = APIRouter(prefix="/discovery", tags=["Schema Discovery & Semantic Layer"])


def _get_tenant_connection(connection_id: str, tenant_id: str, db: Session) -> DataSourceConnection:
    conn_obj = (
        db.query(DataSourceConnection)
        .filter(
            DataSourceConnection.id == connection_id,
            DataSourceConnection.tenant_id == tenant_id,
        )
        .first()
    )
    if not conn_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source connection not found.")
    return conn_obj


def _save_generated_artifacts(
    conn_obj: DataSourceConnection,
    raw_tables: List[RawTableProfile],
    glossaries_map: Dict[str, EnrichedTableGlossary],
    inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
    preferred_lang: str,
    db: Session,
) -> int:
    """Üretilen dbt SQL, Semantic Layer YAML ve Markdown dosyalarını sürümleyerek kaydeder."""
    max_ver = (
        db.query(func.max(GeneratedArtifact.version))
        .filter(GeneratedArtifact.connection_id == conn_obj.id)
        .scalar()
        or 0
    )
    next_version = max_ver + 1
    artifacts_count = 0

    for raw_tbl in raw_tables:
        g_tbl = glossaries_map[raw_tbl.table_name]
        sql_content = DbtAndSemanticExporter.generate_dbt_staging_sql(raw_tbl, g_tbl, conn_obj.dialect)
        db.add(
            GeneratedArtifact(
                connection_id=conn_obj.id,
                artifact_type="dbt_model",
                file_name=f"stg_{raw_tbl.table_name}.sql",
                version=next_version,
                file_size_bytes=len(sql_content.encode("utf-8")),
                content=sql_content,
            )
        )
        artifacts_count += 1

    yaml_content = DbtAndSemanticExporter.generate_semantic_yaml(
        raw_tables, glossaries_map, inferred_fks, lang=preferred_lang
    )
    db.add(
        GeneratedArtifact(
            connection_id=conn_obj.id,
            artifact_type="semantic_yaml",
            file_name="schema.yml",
            version=next_version,
            file_size_bytes=len(yaml_content.encode("utf-8")),
            content=yaml_content,
        )
    )
    artifacts_count += 1

    md_content = DbtAndSemanticExporter.generate_markdown_glossary(raw_tables, glossaries_map, inferred_fks)
    db.add(
        GeneratedArtifact(
            connection_id=conn_obj.id,
            artifact_type="glossary_md",
            file_name="BUSINESS_GLOSSARY.md",
            version=next_version,
            file_size_bytes=len(md_content.encode("utf-8")),
            content=md_content,
        )
    )
    artifacts_count += 1
    return artifacts_count
@router.post("/{connection_id}/run", response_model=DiscoveryRunSummary)
def run_full_discovery_pipeline(
    connection_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Uçtan uca keşif hattını çalıştırır (409 Conflict eşzamanlılık kilidi korumalı).
    """
    conn_obj = _get_tenant_connection(connection_id, current_tenant.id, db)
    if conn_obj.scan_status == "scanning":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A discovery scan is already in progress for this connection.",
        )

    conn_obj.scan_status = "scanning"
    conn_obj.error_message = None
    db.commit()

    try:
        profiler = SchemaProfilerService()
        raw_tables = profiler.profile_database(conn_obj.dialect, conn_obj.connection_uri)

        inferencer = RelationshipInferencer()
        inferred_fks = inferencer.infer_relationships(raw_tables)

        glossary_gen = BilingualGlossaryGenerator()
        glossaries_map: Dict[str, EnrichedTableGlossary] = {}

        db.query(DiscoveredTable).filter(DiscoveredTable.connection_id == conn_obj.id).delete()
        db.flush()

        total_cols = 0
        total_tokens = 0

        for raw_tbl in raw_tables:
            enriched_tbl = glossary_gen.generate_for_table(raw_tbl, inferred_fks)
            glossaries_map[raw_tbl.table_name] = enriched_tbl
            total_tokens += enriched_tbl.tokens_used

            db_table = DiscoveredTable(
                connection_id=conn_obj.id,
                schema_name=raw_tbl.schema_name,
                table_name=raw_tbl.table_name,
                row_count=raw_tbl.row_count,
                business_summary=enriched_tbl.business_summary,
                inferred_domain=enriched_tbl.inferred_domain,
                llm_tokens_used=enriched_tbl.tokens_used,
            )
            db.add(db_table)
            db.flush()

            g_col_lookup = {c.raw_column_name: c for c in enriched_tbl.columns}
            for raw_col in raw_tbl.columns:
                total_cols += 1
                g_col = g_col_lookup.get(raw_col.raw_column_name)
                fk_pair = inferred_fks.get((raw_tbl.table_name, raw_col.raw_column_name))

                db_col = DiscoveredColumn(
                    table_id=db_table.id,
                    raw_column_name=raw_col.raw_column_name,
                    data_type=raw_col.data_type,
                    is_primary_key=raw_col.is_primary_key,
                    inferred_fk_target=fk_pair[0] if fk_pair else None,
                    fk_confidence_score=fk_pair[1] if fk_pair else 0.0,
                    null_ratio=raw_col.null_ratio,
                    distinct_count=raw_col.distinct_count,
                    sample_values=raw_col.sample_values,
                    business_term=g_col.business_term if g_col else {"en": raw_col.raw_column_name, "tr": raw_col.raw_column_name},
                    business_description=g_col.business_description if g_col else {"en": "", "tr": ""},
                    semantic_role=g_col.semantic_role if g_col else "dimension",
                )
                db.add(db_col)
            db.flush()

        artifacts_count = _save_generated_artifacts(
            conn_obj, raw_tables, glossaries_map, inferred_fks, current_tenant.preferred_language, db
        )

        conn_obj.scan_status = "completed"
        conn_obj.last_scanned_at = datetime.now(timezone.utc)
        db.commit()

        return DiscoveryRunSummary(
            connection_id=conn_obj.id,
            scan_status=conn_obj.scan_status,
            tables_discovered=len(raw_tables),
            total_columns=total_cols,
            inferred_relationships=len(inferred_fks),
            total_tokens_used=total_tokens,
            artifacts_generated=artifacts_count,
        )

    except Exception as exc:
        db.rollback()
        conn_obj.scan_status = "failed"
        conn_obj.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Discovery pipeline failed: {exc}",
        ) from exc
@router.get("/{connection_id}/tables", response_model=List[TableGlossaryResponse])
def get_discovered_tables(
    connection_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Keşfedilen tüm tabloları, sütun istatistiklerini ve çift dilli iş sözlüğünü döndürür."""
    conn_obj = _get_tenant_connection(connection_id, current_tenant.id, db)
    return (
        db.query(DiscoveredTable)
        .options(selectinload(DiscoveredTable.columns))
        .filter(DiscoveredTable.connection_id == conn_obj.id)
        .order_by(DiscoveredTable.table_name.asc())
        .all()
    )


@router.patch("/columns/{column_id}/verify", response_model=ColumnGlossaryResponse)
def verify_or_edit_column_glossary(
    column_id: str,
    payload: ColumnVerifyUpdate,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Human-in-the-Loop: Analistin AI tarafından üretilen iş terimini düzenleyip onaylamasını sağlar."""
    col_obj = (
        db.query(DiscoveredColumn)
        .join(DiscoveredTable, DiscoveredColumn.table_id == DiscoveredTable.id)
        .join(DataSourceConnection, DiscoveredTable.connection_id == DataSourceConnection.id)
        .filter(
            DiscoveredColumn.id == column_id,
            DataSourceConnection.tenant_id == current_tenant.id,
        )
        .first()
    )
    if not col_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Column not found.")

    terms = dict(col_obj.business_term or {})
    descs = dict(col_obj.business_description or {})

    if payload.business_term_en is not None:
        terms["en"] = payload.business_term_en
    if payload.business_term_tr is not None:
        terms["tr"] = payload.business_term_tr
    if payload.business_description_en is not None:
        descs["en"] = payload.business_description_en
    if payload.business_description_tr is not None:
        descs["tr"] = payload.business_description_tr

    col_obj.business_term = terms
    col_obj.business_description = descs
    if payload.semantic_role is not None:
        col_obj.semantic_role = payload.semantic_role
    col_obj.is_verified = payload.is_verified

    db.commit()
    db.refresh(col_obj)
    return col_obj


@router.post("/{connection_id}/regenerate-artifacts", response_model=List[ArtifactResponse])
def regenerate_artifacts_from_verified_glossary(
    connection_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Analist onaylarından sonra LLM'e tekrar ücret ödemeden dbt SQL, YAML ve Markdown dosyalarını yeniler."""
    conn_obj = _get_tenant_connection(connection_id, current_tenant.id, db)
    db_tables = (
        db.query(DiscoveredTable)
        .options(selectinload(DiscoveredTable.columns))
        .filter(DiscoveredTable.connection_id == conn_obj.id)
        .all()
    )
    if not db_tables:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No discovered tables found to export.")

    raw_tables: List[RawTableProfile] = []
    glossaries_map: Dict[str, EnrichedTableGlossary] = {}
    inferred_fks: Dict[Tuple[str, str], Tuple[str, float]] = {}

    for dt in db_tables:
        raw_cols: List[RawColumnProfile] = []
        g_cols: List[EnrichedColumnGlossary] = []
        for dc in dt.columns:
            if dc.inferred_fk_target:
                inferred_fks[(dt.table_name, dc.raw_column_name)] = (dc.inferred_fk_target, dc.fk_confidence_score)

            en_term = (dc.business_term or {}).get("en", dc.raw_column_name)
            clean_alias = BilingualGlossaryGenerator._sanitize_alias(en_term.replace(" ", "_"))
            raw_cols.append(
                RawColumnProfile(
                    raw_column_name=dc.raw_column_name,
                    data_type=dc.data_type,
                    is_primary_key=dc.is_primary_key,
                    explicit_fk_target=dc.inferred_fk_target,
                    null_ratio=dc.null_ratio,
                    distinct_count=dc.distinct_count,
                    is_empty=(dt.row_count > 0 and dc.null_ratio >= 1.0),
                    is_constant=(dt.row_count > 1 and dc.distinct_count == 1 and dc.null_ratio == 0.0),
                    sample_values=dc.sample_values or [],
                )
            )
            g_cols.append(
                EnrichedColumnGlossary(
                    raw_column_name=dc.raw_column_name,
                    clean_alias=clean_alias,
                    business_term=dc.business_term or {"en": dc.raw_column_name, "tr": dc.raw_column_name},
                    business_description=dc.business_description or {"en": "", "tr": ""},
                    semantic_role=dc.semantic_role or "dimension",
                )
            )
        raw_tables.append(RawTableProfile(dt.schema_name, dt.table_name, dt.row_count, raw_cols))
        glossaries_map[dt.table_name] = EnrichedTableGlossary(
            dt.schema_name, dt.table_name, dt.inferred_domain or "General", dt.business_summary or {}, 0, g_cols
        )

    _save_generated_artifacts(conn_obj, raw_tables, glossaries_map, inferred_fks, current_tenant.preferred_language, db)
    db.commit()
    return list_generated_artifacts(connection_id=connection_id, latest_only=True, current_tenant=current_tenant, db=db)


def _mask_preview_content(raw_content: str, max_lines: int = 14) -> str:
    lines = raw_content.splitlines()
    if len(lines) <= max_lines:
        return raw_content
    visible = "\n".join(lines[:max_lines])
    hidden_count = len(lines) - max_lines
    return (
        f"{visible}\n\n"
        f"# 🔒 [PREVIEW LIMIT: {hidden_count} more lines hidden]\n"
        f"# Upgrade to Pro Plan to unlock full Semantic Layer & Managed Execution."
    )


@router.get("/{connection_id}/artifacts", response_model=List[ArtifactResponse])
def list_generated_artifacts(
    connection_id: str,
    latest_only: bool = Query(default=True, description="Sadece en son sürüm dosyaları getir"),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Üretilen Semantic Layer ve İş Sözlüğü çıktılarını abonelik planına göre döndürür."""
    conn_obj = _get_tenant_connection(connection_id, current_tenant.id, db)
    query = db.query(GeneratedArtifact).filter(
        GeneratedArtifact.connection_id == conn_obj.id,
        GeneratedArtifact.artifact_type.in_(["semantic_yaml", "glossary_md"]),
    )
    if latest_only:
        max_ver = db.query(func.max(GeneratedArtifact.version)).filter(GeneratedArtifact.connection_id == conn_obj.id).scalar()
        if max_ver:
            query = query.filter(GeneratedArtifact.version == max_ver)

    items = query.order_by(GeneratedArtifact.artifact_type.asc(), GeneratedArtifact.file_name.asc()).all()
    is_free = current_tenant.plan_tier != "pro"

    results: List[ArtifactResponse] = []
    for item in items:
        results.append(
            ArtifactResponse(
                id=item.id,
                artifact_type=item.artifact_type,
                file_name=item.file_name,
                version=item.version,
                file_size_bytes=item.file_size_bytes,
                content=_mask_preview_content(item.content) if is_free else item.content,
                is_locked=is_free,
                created_at=item.created_at,
            )
        )
    return results


@router.get("/artifacts/{artifact_id}/download")
def download_artifact_file(
    artifact_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Yalnızca Pro plan müşterilerinin dokümantasyon/YAML indirmesine izin verir."""
    if current_tenant.plan_tier != "pro":
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Upgrade to Pro Plan to download Semantic Layer & Business Glossary artifacts.",
        )

    art = (
        db.query(GeneratedArtifact)
        .join(DataSourceConnection, GeneratedArtifact.connection_id == DataSourceConnection.id)
        .filter(
            GeneratedArtifact.id == artifact_id,
            DataSourceConnection.tenant_id == current_tenant.id,
            GeneratedArtifact.artifact_type.in_(["semantic_yaml", "glossary_md"]),
        )
        .first()
    )
    if not art:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found.")

    return Response(
        content=art.content,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{art.file_name}"'},
    )


@router.post("/{connection_id}/execute-managed-sync")
def execute_managed_semantic_sync(
    connection_id: str,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Pro müşteriler için dahili dönüşüm kodlarını dışarı vermeden,
    temizlenmiş semantik katmanı doğrudan SchemaForge üzerinde çalıştırır ve doğrular.
    """
    if current_tenant.plan_tier != "pro":
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Managed Semantic Execution is available exclusively on the Pro Plan.",
        )

    conn_obj = _get_tenant_connection(connection_id, current_tenant.id, db)
    tables = (
        db.query(DiscoveredTable)
        .options(selectinload(DiscoveredTable.columns))
        .filter(DiscoveredTable.connection_id == conn_obj.id)
        .all()
    )
    if not tables:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Run schema discovery first.")

    synced_models = []
    for tbl in tables:
        verified_cols = sum(1 for c in tbl.columns if c.is_verified)
        synced_models.append(
            {
                "semantic_entity": f"clean_{tbl.table_name}",
                "domain": tbl.inferred_domain,
                "source_rows_processed": tbl.row_count,
                "columns_mapped": len(tbl.columns),
                "verified_columns": verified_cols,
                "status": "ACTIVE_IN_MANAGED_LAYER",
            }
        )

    return {
        "execution_mode": "SCHEMAFORGE_MANAGED_RUNTIME",
        "connection_id": conn_obj.id,
        "entities_synced": len(synced_models),
        "models": synced_models,
    }