from collections import defaultdict
from typing import Dict, List, Tuple
import sqlglot
import yaml
from app.connectors.base import RawTableProfile
from app.services.glossary_generator import EnrichedTableGlossary


class DbtAndSemanticExporter:
    """
    Keşfedilen şema, FK ilişkileri ve çift dilli iş sözlüğünden:
    1. sqlglot ile sözdizimi doğrulanmış dbt Staging SQL modelleri (stg_<table_name>.sql)
    2. dbt sources, veri kalitesi testleri ve Semantic Layer metrikleri içeren schema.yml
    3. HTML/Markdown güvenli çift dilli İş Sözlüğü (BUSINESS_GLOSSARY.md) üretir.
    """

    @staticmethod
    def _validate_sql_syntax(sql_code: str, dialect: str) -> bool:
        target_dialect = "bigquery" if dialect.lower() == "bigquery" else "postgres"
        testable_sql = sql_code.replace("{{ config(materialized='view') }}", "")
        testable_sql = testable_sql.replace("{{", "").replace("}}", "")
        try:
            sqlglot.parse_one(testable_sql, read=target_dialect)
            return True
        except Exception:
            return False

    @classmethod
    def generate_dbt_staging_sql(
        cls,
        table: RawTableProfile,
        glossary: EnrichedTableGlossary,
        dialect: str = "postgresql",
    ) -> str:
        glossary_map = {c.raw_column_name: c for c in glossary.columns}
        lines: List[str] = [
            f"-- Model: stg_{table.table_name}",
            f"-- Domain: {glossary.inferred_domain}",
            f"-- Description (EN): {glossary.business_summary.get('en', '')}",
            f"-- Açıklama (TR): {glossary.business_summary.get('tr', '')}",
            "",
            "{{ config(materialized='view') }}",
            "",
            "WITH source_data AS (",
            f"    SELECT * FROM {{{{ source('raw_{table.schema_name}', '{table.table_name}') }}}}",
            "),",
            "",
            "renamed_and_cleaned AS (",
            "    SELECT",
        ]

        select_items: List[str] = []
        used_aliases = set()

        for col in table.columns:
            g_col = glossary_map.get(col.raw_column_name)
            alias = g_col.clean_alias if g_col else col.raw_column_name.lower()

            if alias in used_aliases:
                alias = f"{alias}_{col.raw_column_name.lower()}"
            used_aliases.add(alias)

            escaped_raw = col.raw_column_name.replace('"', '""').replace("`", "")
            q_raw = f"`{escaped_raw}`" if dialect.lower() == "bigquery" else f'"{escaped_raw}"'

            comment_parts = []
            if g_col:
                comment_parts.append(f"{g_col.business_term.get('en', '')} / {g_col.business_term.get('tr', '')}")
            if col.is_empty:
                comment_parts.append("[WARNING: 100% NULL column in source]")
            elif col.is_constant:
                comment_parts.append("[INFO: Constant single-value column]")

            comment_str = f"  -- {' | '.join(comment_parts)}" if comment_parts else ""
            select_items.append(f"        {q_raw} AS {alias},{comment_str}")

        if select_items:
            last_line = select_items[-1]
            if "  --" in last_line:
                expr, cmt = last_line.split("  --", 1)
                select_items[-1] = f"{expr.rstrip(',')}  --{cmt}"
            else:
                select_items[-1] = last_line.rstrip(",")

        lines.extend(select_items)
        lines.extend([
            "    FROM source_data",
            ")",
            "",
            "SELECT * FROM renamed_and_cleaned",
        ])

        final_sql = "\n".join(lines)
        if not cls._validate_sql_syntax(final_sql, dialect):
            final_sql = f"-- [WARNING: SQLGlot syntax check flagged a dialect warning]\n{final_sql}"

        return final_sql
    @staticmethod
    def generate_semantic_yaml(
        tables: List[RawTableProfile],
        glossaries: Dict[str, EnrichedTableGlossary],
        inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
        lang: str = "EN",
    ) -> str:
        lang_key = "tr" if lang.upper() == "TR" else "en"
        models_list = []
        semantic_models_list = []
        sources_by_schema: Dict[str, List[dict]] = defaultdict(list)

        alias_lookup: Dict[Tuple[str, str], str] = {}
        for t_name, g_obj in glossaries.items():
            for c_obj in g_obj.columns:
                alias_lookup[(t_name, c_obj.raw_column_name)] = c_obj.clean_alias

        for tbl in tables:
            g_tbl = glossaries.get(tbl.table_name)
            g_col_map = {c.raw_column_name: c for c in g_tbl.columns} if g_tbl else {}

            sources_by_schema[tbl.schema_name].append({
                "name": tbl.table_name,
                "description": g_tbl.business_summary.get(lang_key, "") if g_tbl else "",
            })

            yaml_cols = []
            entities = []
            dimensions = []
            measures = []

            for col in tbl.columns:
                g_col = g_col_map.get(col.raw_column_name)
                clean_name = g_col.clean_alias if g_col else col.raw_column_name.lower()
                desc = (
                    g_col.business_description.get(lang_key, "")
                    if g_col
                    else f"Raw column: {col.raw_column_name}"
                )

                tests = []
                if col.is_primary_key:
                    tests.extend(["unique", "not_null"])
                elif col.null_ratio == 0.0 and tbl.row_count > 0:
                    tests.append("not_null")

                fk_target = inferred_fks.get((tbl.table_name, col.raw_column_name))
                if fk_target:
                    target_str, _ = fk_target
                    if "." in target_str:
                        ref_tbl, ref_col = target_str.split(".", 1)
                        ref_clean_col = alias_lookup.get((ref_tbl, ref_col), ref_col.lower())
                        tests.append({
                            "relationships": {
                                "to": f"ref('stg_{ref_tbl}')",
                                "field": ref_clean_col,
                            }
                        })

                col_entry = {
                    "name": clean_name,
                    "description": desc,
                    "meta": {
                        "raw_column": col.raw_column_name,
                        "data_type": col.data_type,
                        "semantic_role": g_col.semantic_role if g_col else "dimension",
                        "null_ratio": col.null_ratio,
                    },
                }
                if tests:
                    col_entry["tests"] = tests
                yaml_cols.append(col_entry)

                role = g_col.semantic_role if g_col else "dimension"
                if role == "identifier":
                    entities.append({
                        "name": clean_name,
                        "type": "primary" if col.is_primary_key else "foreign",
                        "expr": clean_name,
                    })
                elif role == "measure":
                    measures.append({
                        "name": f"total_{clean_name}",
                        "agg": "sum",
                        "expr": clean_name,
                        "description": desc,
                    })
                elif role == "timestamp":
                    dimensions.append({
                        "name": clean_name,
                        "type": "time",
                        "type_params": {"time_granularity": "day"},
                    })
                else:
                    dimensions.append({
                        "name": clean_name,
                        "type": "categorical",
                        "description": desc,
                    })

            models_list.append({
                "name": f"stg_{tbl.table_name}",
                "description": g_tbl.business_summary.get(lang_key, "") if g_tbl else "",
                "meta": {
                    "domain": g_tbl.inferred_domain if g_tbl else "General",
                    "source_table": f"{tbl.schema_name}.{tbl.table_name}",
                    "row_count": tbl.row_count,
                },
                "columns": yaml_cols,
            })

            semantic_models_list.append({
                "name": f"sem_{tbl.table_name}",
                "model": f"ref('stg_{tbl.table_name}')",
                "description": g_tbl.business_summary.get(lang_key, "") if g_tbl else "",
                "entities": entities,
                "dimensions": dimensions,
                "measures": measures,
            })

        sources_list = [
            {
                "name": f"raw_{schema_name}",
                "schema": schema_name,
                "tables": tbl_entries,
            }
            for schema_name, tbl_entries in sources_by_schema.items()
        ]

        full_yaml_doc = {
            "version": 2,
            "sources": sources_list,
            "models": models_list,
            "semantic_models": semantic_models_list,
        }
        return yaml.safe_dump(full_yaml_doc, sort_keys=False, allow_unicode=True)

    @staticmethod
    def _escape_md_cell(text: str) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ").replace("\r", "")

    @classmethod
    def generate_markdown_glossary(
        cls,
        tables: List[RawTableProfile],
        glossaries: Dict[str, EnrichedTableGlossary],
        inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
    ) -> str:
        md_lines = [
            "# Enterprise Bilingual Business Glossary & Data Catalog (TR / EN)",
            "",
            "> Auto-generated by **SchemaForge Agent** for Text-to-SQL AI Agents & BI Semantic Layer.",
            "",
        ]

        for tbl in tables:
            g_tbl = glossaries.get(tbl.table_name)
            g_col_map = {c.raw_column_name: c for c in g_tbl.columns} if g_tbl else {}

            summary_en = cls._escape_md_cell(g_tbl.business_summary.get("en", "") if g_tbl else "")
            summary_tr = cls._escape_md_cell(g_tbl.business_summary.get("tr", "") if g_tbl else "")

            md_lines.extend([
                f"## Table: `{tbl.schema_name}.{tbl.table_name}` (`stg_{tbl.table_name}`)",
                f"- **Domain / Alan:** {g_tbl.inferred_domain if g_tbl else 'General'}",
                f"- **Row Count / Satır Sayısı:** {tbl.row_count:,}",
                f"- **Summary (EN):** {summary_en}",
                f"- **Özet (TR):** {summary_tr}",
                "",
                "| Raw Column | Clean dbt Alias | Role | Business Term (EN / TR) | Inferred FK | Null % | Description (EN / TR) |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ])

            for col in tbl.columns:
                g_col = g_col_map.get(col.raw_column_name)
                alias = g_col.clean_alias if g_col else col.raw_column_name.lower()
                role = g_col.semantic_role if g_col else "dimension"

                term_en = cls._escape_md_cell(g_col.business_term.get("en", "") if g_col else col.raw_column_name)
                term_tr = cls._escape_md_cell(g_col.business_term.get("tr", "") if g_col else col.raw_column_name)
                term_pair = f"**{term_en}** / *{term_tr}*"

                fk_info = inferred_fks.get((tbl.table_name, col.raw_column_name))
                fk_str = f"`{fk_info[0]}` ({fk_info[1]:.0%})" if fk_info else ("**PK**" if col.is_primary_key else "-")

                desc_en = cls._escape_md_cell(g_col.business_description.get("en", "") if g_col else "")
                desc_tr = cls._escape_md_cell(g_col.business_description.get("tr", "") if g_col else "")
                desc_pair = f"{desc_en} <br> *{desc_tr}*"

                md_lines.append(
                    f"| `{col.raw_column_name}` | `{alias}` | `{role}` | {term_pair} | {fk_str} | {col.null_ratio:.1%} | {desc_pair} |"
                )

            md_lines.append("")

        return "\n".join(md_lines)
