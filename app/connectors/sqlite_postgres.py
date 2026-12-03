from typing import Any, Dict, List
from sqlalchemy import create_engine, inspect, text
from app.connectors.base import (
    BaseDatabaseConnector,
    ProgressCallback,
    RawColumnProfile,
    RawTableProfile,
)


class SQLAlchemyConnector(BaseDatabaseConnector):
    """SQLite ve PostgreSQL veritabanları için yüksek performanslı şema ve istatistik çıkarıcı."""

    def __init__(self, connection_uri: str):
        super().__init__(connection_uri)
        self.is_sqlite = connection_uri.startswith("sqlite")
        connect_args = (
            {"check_same_thread": False, "timeout": 5}
            if self.is_sqlite
            else {"connect_timeout": 5}
        )
        self.engine = create_engine(connection_uri, connect_args=connect_args, pool_pre_ping=True)

    def close(self) -> None:
        if self.engine:
            self.engine.dispose()

    def test_connection(self) -> bool:
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    @staticmethod
    def _quote_ident(identifier: str) -> str:
        escaped = identifier.replace('"', '""')
        return f'"{escaped}"'

    def extract_schema_and_stats(
        self,
        sample_limit: int = 5,
        progress_callback: ProgressCallback = None,
    ) -> List[RawTableProfile]:
        inspector = inspect(self.engine)
        results: List[RawTableProfile] = []

        schemas = inspector.get_schema_names()
        target_schemas = [s for s in schemas if s not in ("information_schema", "pg_catalog", "pg_toast")]
        if not target_schemas:
            target_schemas = [None]

        # Toplam tablo sayısını önceden hesapla (UX ilerleme çubuğu için)
        work_items = []
        for schema in target_schemas:
            for t_name in inspector.get_table_names(schema=schema):
                if not t_name.startswith("sqlite_"):
                    work_items.append((schema, t_name))

        total_tables = len(work_items)

        with self.engine.connect() as conn:
            for idx, (schema, table_name) in enumerate(work_items, start=1):
                if progress_callback:
                    progress_callback(idx, total_tables, table_name)

                effective_schema = schema or "public"
                pk_constraint = inspector.get_pk_constraint(table_name, schema=schema)
                pk_columns = set(pk_constraint.get("constrained_columns", []))

                fk_map: Dict[str, str] = {}
                for fk in inspector.get_foreign_keys(table_name, schema=schema):
                    constrained = fk.get("constrained_columns", [])
                    referred_table = fk.get("referred_table")
                    referred_cols = fk.get("referred_columns", [])
                    if constrained and referred_table and referred_cols:
                        fk_map[constrained[0]] = f"{referred_table}.{referred_cols[0]}"

                quoted_table = (
                    f"{self._quote_ident(schema)}.{self._quote_ident(table_name)}"
                    if schema and not self.is_sqlite
                    else self._quote_ident(table_name)
                )

                columns_meta = inspector.get_columns(table_name, schema=schema)
                if not columns_meta:
                    continue

                # Tek sorguda satır sayısı + tüm sütunların null ve tekil sayıları
                agg_expressions = ["COUNT(*) AS __total_rows"]
                for i, col in enumerate(columns_meta):
                    q_col = self._quote_ident(col["name"])
                    agg_expressions.append(f"SUM(CASE WHEN {q_col} IS NULL THEN 1 ELSE 0 END) AS __null_{i}")
                    agg_expressions.append(f"COUNT(DISTINCT {q_col}) AS __dist_{i}")

                bulk_query = text(f"SELECT {', '.join(agg_expressions)} FROM {quoted_table}")
                stats_row = conn.execute(bulk_query).mappings().fetchone()
                row_count = int(stats_row["__total_rows"] or 0) if stats_row else 0

                raw_columns: List[RawColumnProfile] = []
                for i, col in enumerate(columns_meta):
                    col_name = col["name"]
                    col_type = str(col["type"])
                    q_col = self._quote_ident(col_name)

                    null_ratio = 0.0
                    distinct_count = 0
                    samples: List[Any] = []

                    if row_count > 0 and stats_row:
                        null_cnt = int(stats_row[f"__null_{i}"] or 0)
                        distinct_count = int(stats_row[f"__dist_{i}"] or 0)
                        null_ratio = round(float(null_cnt) / float(row_count), 4)

                        if null_ratio < 1.0:
                            sample_query = text(
                                f"""
                                SELECT DISTINCT {q_col}
                                FROM {quoted_table}
                                WHERE {q_col} IS NOT NULL
                                LIMIT :limit
                                """
                            )
                            sample_rows = conn.execute(sample_query, {"limit": sample_limit}).fetchall()
                            samples = [self._serialize_val(r[0]) for r in sample_rows]

                    is_empty = (row_count > 0 and null_ratio >= 1.0)
                    is_constant = (row_count > 1 and distinct_count == 1 and null_ratio == 0.0)

                    raw_columns.append(
                        RawColumnProfile(
                            raw_column_name=col_name,
                            data_type=col_type,
                            is_primary_key=(col_name in pk_columns),
                            explicit_fk_target=fk_map.get(col_name),
                            null_ratio=null_ratio,
                            distinct_count=distinct_count,
                            is_empty=is_empty,
                            is_constant=is_constant,
                            sample_values=samples,
                        )
                    )

                results.append(
                    RawTableProfile(
                        schema_name=effective_schema,
                        table_name=table_name,
                        row_count=row_count,
                        columns=raw_columns,
                    )
                )

        return results

    @staticmethod
    def _serialize_val(val: Any) -> Any:
        if val is None or isinstance(val, (int, float, bool, str)):
            return val
        return str(val)
