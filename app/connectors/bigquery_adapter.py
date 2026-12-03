from typing import Any, List
from google.cloud import bigquery
from app.connectors.base import (
    BaseDatabaseConnector,
    ProgressCallback,
    RawColumnProfile,
    RawTableProfile,
)


class BigQueryConnector(BaseDatabaseConnector):
    """
    Google Cloud BigQuery için FinOps uyumlu şema ve istatistik çıkarıcı.
    connection_uri formatı: 'bigquery://project_id/dataset_id'
    """

    def __init__(self, connection_uri: str):
        super().__init__(connection_uri)
        clean_uri = connection_uri.replace("bigquery://", "").strip("/")
        parts = clean_uri.split("/")
        self.project_id = parts[0] if len(parts) > 0 and parts[0] else None
        self.dataset_id = parts[1] if len(parts) > 1 and parts[1] else None
        self.client = bigquery.Client(project=self.project_id)

    def close(self) -> None:
        if self.client:
            self.client.close()

    def test_connection(self) -> bool:
        try:
            if self.dataset_id:
                self.client.get_dataset(f"{self.project_id}.{self.dataset_id}")
            else:
                list(self.client.list_datasets(max_results=1))
            return True
        except Exception:
            return False

    def extract_schema_and_stats(
        self,
        sample_limit: int = 5,
        progress_callback: ProgressCallback = None,
    ) -> List[RawTableProfile]:
        if not self.dataset_id:
            raise ValueError("BigQuery connection_uri must include dataset_id: bigquery://project_id/dataset_id")

        dataset_ref = f"{self.project_id}.{self.dataset_id}"
        tables = [t for t in self.client.list_tables(dataset_ref) if t.table_type == "TABLE"]
        total_tables = len(tables)
        results: List[RawTableProfile] = []

        for idx, table_item in enumerate(tables, start=1):
            table_obj = self.client.get_table(table_item.reference)
            if progress_callback:
                progress_callback(idx, total_tables, table_obj.table_id)

            row_count = table_obj.num_rows or 0
            full_table_id = f"`{self.project_id}.{self.dataset_id}.{table_obj.table_id}`"

            # İç içe RECORD ve REPEATED alanları ayrı işaretle (COUNT DISTINCT hatasını önler)
            scalar_fields = [
                f for f in table_obj.schema
                if f.field_type not in ("RECORD", "STRUCT") and f.mode != "REPEATED"
            ]

            stats_map = {}
            if row_count > 0 and scalar_fields:
                # Tüm skaler sütunlar için tek BigQuery job ile maliyet kontrollü profilleme
                agg_parts = ["COUNT(*) AS __sampled_rows"]
                for i, sf in enumerate(scalar_fields):
                    col_ref = f"`{sf.name}`"
                    agg_parts.append(f"COUNTIF({col_ref} IS NULL) AS __null_{i}")
                    agg_parts.append(f"APPROX_COUNT_DISTINCT({col_ref}) AS __dist_{i}")
                    agg_parts.append(f"ARRAY_AGG(DISTINCT CAST({col_ref} AS STRING) IGNORE NULLS LIMIT {sample_limit}) AS __samples_{i}")

                # Büyük tablolarda maliyet kontrolü için TABLESAMPLE veya LIMIT
                sample_clause = "TABLESAMPLE SYSTEM (10 PERCENT)" if row_count > 100_000 else ""
                bulk_sql = f"""
                    WITH src AS (
                        SELECT {', '.join(f'`{sf.name}`' for sf in scalar_fields)}
                        FROM {full_table_id} {sample_clause}
                        LIMIT 10000
                    )
                    SELECT {', '.join(agg_parts)}
                    FROM src
                """
                rows = list(self.client.query(bulk_sql).result())
                if rows:
                    row_data = rows[0]
                    sampled_total = row_data["__sampled_rows"] or 0
                    for i, sf in enumerate(scalar_fields):
                        null_cnt = row_data[f"__null_{i}"] or 0
                        dist_cnt = row_data[f"__dist_{i}"] or 0
                        samples = list(row_data[f"__samples_{i}"] or [])
                        null_ratio = round(float(null_cnt) / float(sampled_total), 4) if sampled_total > 0 else 0.0
                        stats_map[sf.name] = (null_ratio, int(dist_cnt), samples)

            raw_columns: List[RawColumnProfile] = []
            for schema_field in table_obj.schema:
                col_name = schema_field.name
                col_type = (
                    f"ARRAY<{schema_field.field_type}>"
                    if schema_field.mode == "REPEATED"
                    else schema_field.field_type
                )
                null_ratio, distinct_count, samples = stats_map.get(col_name, (0.0, 0, []))
                is_empty = (row_count > 0 and null_ratio >= 1.0)
                is_constant = (row_count > 1 and distinct_count == 1 and null_ratio == 0.0)

                raw_columns.append(
                    RawColumnProfile(
                        raw_column_name=col_name,
                        data_type=col_type,
                        is_primary_key=(col_name.lower() == "id"),
                        explicit_fk_target=None,
                        null_ratio=null_ratio,
                        distinct_count=distinct_count,
                        is_empty=is_empty,
                        is_constant=is_constant,
                        sample_values=samples,
                    )
                )

            results.append(
                RawTableProfile(
                    schema_name=self.dataset_id,
                    table_name=table_obj.table_id,
                    row_count=row_count,
                    columns=raw_columns,
                )
            )

        return results
