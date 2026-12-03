import re
from typing import Dict, List, Optional, Tuple
from app.connectors.base import RawTableProfile


class RelationshipInferencer:
    """
    Explicit FK tanımlanmamış ham veritabanlarında tablo ilişkilerini (PK -> FK)
    isim desenleri, ERP tablo önek/sonek temizliği ve örnek değer örtüşmesi (value overlap) ile tespit eder.
    """

    ALIAS_MAP = {
        "usr": "user",
        "cust": "customer",
        "ord": "order",
        "prod": "product",
        "tx": "transaction",
        "txn": "transaction",
        "inv": "invoice",
        "cat": "category",
        "dept": "department",
        "emp": "employee",
        "acct": "account",
        "org": "organization",
    }

    @staticmethod
    def _singularize(name: str) -> str:
        name = name.lower().strip()
        if name.endswith("ies") and len(name) > 4:
            return name[:-3] + "y"
        if name.endswith("s") and not name.endswith("ss") and len(name) > 3:
            return name[:-1]
        return name

    @classmethod
    def _normalize_entity_token(cls, raw_name: str) -> str:
        """
        tbl_usr_mstr -> user, cust_mstr -> customer, customers -> customer
        gibi kurumsal ERP önek ve soneklerini temizleyerek kanonik varlık adını döndürür.
        """
        cleaned = raw_name.lower().strip()
        cleaned = re.sub(r"^(tbl_|dim_|fct_|fact_|stg_|raw_|src_)", "", cleaned)
        cleaned = re.sub(r"(_mstr|_master|_hdr|_header|_dtl|_detail|_tbl|_table|_dim|_fct)$", "", cleaned)
        singular = cls._singularize(cleaned)
        return cls.ALIAS_MAP.get(singular, singular)

    def _extract_entity_candidate(self, col_name: str) -> Optional[str]:
        """Farklı adlandırma kurallarından (customer_id, id_customer, customerid, created_by) varlık adını çıkarır."""
        c_lower = col_name.lower().strip()
        cleaned = re.sub(r"^(fk_|ref_)", "", c_lower)

        # 1. Standart son ek: customer_id, usr_no, order_uuid
        m_suffix = re.match(r"^([a-z0-9_]+)_(id|uuid|key|no|code)$", cleaned)
        if m_suffix:
            return m_suffix.group(1)

        # 2. Ön ekli ID: id_customer, id_user
        m_prefix = re.match(r"^id_([a-z0-9_]+)$", cleaned)
        if m_prefix:
            return m_prefix.group(1)

        # 3. Alt çizgisiz birleşik: customerid, userid
        m_concat = re.match(r"^([a-z0-9]{3,})id$", cleaned)
        if m_concat:
            return m_concat.group(1)

        # 4. Denetim sütunları: created_by, updated_by -> user
        if cleaned in ("created_by", "updated_by", "approved_by", "owner_id"):
            return "user"

        return None

    def infer_relationships(self, tables: List[RawTableProfile]) -> Dict[Tuple[str, str], Tuple[str, float]]:
        """
        Çıktı formatı:
        {(kaynak_tablo, kaynak_sutun): ("hedef_tablo.hedef_sutun", güven_skoru)}
        """
        inferred: Dict[Tuple[str, str], Tuple[str, float]] = {}

        # 1. Aday Primary Key haritasını çıkar (hem tam tablo adı hem normalize varlık adıyla)
        pk_candidates: Dict[str, Tuple[str, str, set]] = {}
        for tbl in tables:
            t_singular = self._singularize(tbl.table_name)
            t_canonical = self._normalize_entity_token(tbl.table_name)
            for col in tbl.columns:
                c_lower = col.raw_column_name.lower()
                c_entity = self._extract_entity_candidate(c_lower)
                c_canonical = self._normalize_entity_token(c_entity) if c_entity else ""

                is_pk_name = (
                    c_lower in ("id", f"{t_singular}_id", f"id_{t_singular}", f"{t_singular}id")
                    or (c_canonical != "" and c_canonical == t_canonical)
                )
                if col.is_primary_key or is_pk_name:
                    sample_set = set(str(v) for v in col.sample_values if v is not None)
                    pk_candidates[t_singular] = (tbl.table_name, col.raw_column_name, sample_set)
                    pk_candidates[t_canonical] = (tbl.table_name, col.raw_column_name, sample_set)
                    break

        # 2. Diğer tablolardaki sütunları aday PK'larla eşleştir
        for tbl in tables:
            for col in tbl.columns:
                if col.explicit_fk_target:
                    inferred[(tbl.table_name, col.raw_column_name)] = (col.explicit_fk_target, 1.0)
                    continue

                if col.is_primary_key:
                    continue

                raw_entity = self._extract_entity_candidate(col.raw_column_name)
                if not raw_entity:
                    continue

                prefix = self._singularize(raw_entity)
                normalized_prefix = self._normalize_entity_token(raw_entity)

                target = pk_candidates.get(normalized_prefix) or pk_candidates.get(prefix)
                if not target:
                    continue

                target_table, target_col, target_samples = target
                if target_table == tbl.table_name:
                    continue

                confidence = 0.75
                col_samples = set(str(v) for v in col.sample_values if v is not None)
                if col_samples and target_samples:
                    overlap = len(col_samples.intersection(target_samples)) / len(col_samples)
                    confidence = round(min(0.99, 0.75 + (0.24 * overlap)), 2)

                inferred[(tbl.table_name, col.raw_column_name)] = (f"{target_table}.{target_col}", confidence)

        return inferred
