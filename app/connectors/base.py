from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional

ProgressCallback = Optional[Callable[[int, int, str], None]]


@dataclass
class RawColumnProfile:
    raw_column_name: str
    data_type: str
    is_primary_key: bool = False
    explicit_fk_target: Optional[str] = None
    null_ratio: float = 0.0
    distinct_count: int = 0
    is_empty: bool = False
    is_constant: bool = False
    sample_values: List[Any] = field(default_factory=list)


@dataclass
class RawTableProfile:
    schema_name: str
    table_name: str
    row_count: int
    columns: List[RawColumnProfile] = field(default_factory=list)


class BaseDatabaseConnector(ABC):
    """Tüm veritabanı bağlayıcıları (SQLite, PostgreSQL, BigQuery) için ortak arayüz."""

    def __init__(self, connection_uri: str):
        self.connection_uri = connection_uri

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def close(self) -> None:
        """Bağlantı havuzunu ve açık kaynakları serbest bırakır."""
        pass

    @abstractmethod
    def test_connection(self) -> bool:
        """Veritabanı bağlantısının erişilebilirliğini doğrular."""
        pass

    @abstractmethod
    def extract_schema_and_stats(
        self,
        sample_limit: int = 5,
        progress_callback: ProgressCallback = None,
    ) -> List[RawTableProfile]:
        """Tabloları, sütun tiplerini, null oranlarını, tekil sayılarını ve örnek verileri çıkarır."""
        pass
