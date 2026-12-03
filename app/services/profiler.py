from typing import List
from app.connectors.base import (
    BaseDatabaseConnector,
    ProgressCallback,
    RawColumnProfile,
    RawTableProfile,
)
from app.connectors.sqlite_postgres import SQLAlchemyConnector
from app.connectors.bigquery_adapter import BigQueryConnector


class SchemaProfilerService:
    """Veritabanı lehçesine göre uygun bağlayıcıyı başlatır ve sütunların anlamsal rollerini sınıflandırır."""

    @staticmethod
    def get_connector(dialect: str, connection_uri: str) -> BaseDatabaseConnector:
        normalized = dialect.lower().strip()
        if normalized in ("sqlite", "postgresql", "postgres"):
            return SQLAlchemyConnector(connection_uri)
        elif normalized == "bigquery":
            return BigQueryConnector(connection_uri)
        raise ValueError(f"Unsupported database dialect: {dialect}")

    @staticmethod
    def classify_semantic_role(col: RawColumnProfile, table_row_count: int) -> str:
        """
        Sütun adı, veri tipi ve kardinaliteye göre anlamsal rol atar:
        - identifier: PK, FK veya yüksek tekillikli ID sütunları
        - timestamp: Tarih ve saat sütunları
        - measure: Toplanabilir/ölçülebilir sayısal değerler (tutar, miktar, oran vb.)
        - dimension: Kategorik kırılım alanları (durum, ülke, bayrak, isim vb.)
        """
        name_lower = col.raw_column_name.lower()
        dtype_lower = col.data_type.lower()

        if col.is_primary_key or col.explicit_fk_target:
            return "identifier"
        if name_lower == "id" or name_lower.endswith(("_id", "_uuid", "_key", "_no", "_code")) or name_lower.startswith("id_"):
            return "identifier"

        if any(t in dtype_lower for t in ("date", "time", "timestamp")):
            return "timestamp"
        if name_lower.endswith(("_at", "_date", "_dt", "_ts", "tarih")):
            return "timestamp"

        numeric_types = ("int", "float", "decimal", "numeric", "double", "real", "money")
        is_numeric = any(t in dtype_lower for t in numeric_types)

        if is_numeric:
            if col.distinct_count <= 5 and any(k in name_lower for k in ("flg", "flag", "status", "type", "tip", "durum", "is_")):
                return "dimension"
            return "measure"

        return "dimension"

    def profile_database(
        self,
        dialect: str,
        connection_uri: str,
        sample_limit: int = 5,
        progress_callback: ProgressCallback = None,
    ) -> List[RawTableProfile]:
        with self.get_connector(dialect, connection_uri) as connector:
            if not connector.test_connection():
                raise ConnectionError(f"Failed to connect to {dialect} database.")
            return connector.extract_schema_and_stats(
                sample_limit=sample_limit,
                progress_callback=progress_callback,
            )
