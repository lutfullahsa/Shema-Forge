import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple
from google import genai
from google.genai import types
from app.config import settings
from app.connectors.base import RawTableProfile
from app.services.profiler import SchemaProfilerService


@dataclass
class EnrichedColumnGlossary:
    raw_column_name: str
    clean_alias: str
    business_term: Dict[str, str]
    business_description: Dict[str, str]
    semantic_role: str


@dataclass
class EnrichedTableGlossary:
    schema_name: str
    table_name: str
    inferred_domain: str
    business_summary: Dict[str, str]
    tokens_used: int = 0
    columns: List[EnrichedColumnGlossary] = field(default_factory=list)


class BilingualGlossaryGenerator:
    """
    Ham SQL şemalarını Gemini AI (Structured JSON Output) ile analiz ederek
    TR/EN çift dilli İş Terimleri Sözlüğü ve temiz dbt sütun adları üretir.
    """

    VALID_ROLES = {"identifier", "measure", "dimension", "timestamp"}

    SQL_RESERVED_WORDS = {
        "user", "order", "group", "select", "from", "where", "table", "index",
        "date", "time", "timestamp", "type", "status", "key", "value", "desc",
        "asc", "limit", "offset", "create", "update", "delete", "insert", "by",
    }

    ABBREVIATION_DICT = {
        "usr": ("User", "Kullanıcı"),
        "cust": ("Customer", "Müşteri"),
        "tx": ("Transaction", "İşlem"),
        "txn": ("Transaction", "İşlem"),
        "amt": ("Amount", "Tutarı"),
        "net": ("Net", "Net"),
        "grs": ("Gross", "Brüt"),
        "flg": ("Flag", "Bayrağı"),
        "sts": ("Status", "Durumu"),
        "stat": ("Status", "Durumu"),
        "qty": ("Quantity", "Miktarı"),
        "prc": ("Price", "Fiyatı"),
        "dt": ("Date", "Tarihi"),
        "ts": ("Timestamp", "Zaman Damgası"),
        "cd": ("Code", "Kodu"),
        "no": ("Number", "Numarası"),
        "num": ("Number", "Numarası"),
        "cat": ("Category", "Kategorisi"),
        "dept": ("Department", "Departmanı"),
        "org": ("Organization", "Organizasyonu"),
        "acct": ("Account", "Hesabı"),
        "inv": ("Invoice", "Faturası"),
        "ord": ("Order", "Siparişi"),
        "prod": ("Product", "Ürünü"),
        "desc": ("Description", "Açıklaması"),
        "addr": ("Address", "Adresi"),
        "tel": ("Phone", "Telefonu"),
        "bal": ("Balance", "Bakiyesi"),
        "disc": ("Discount", "İndirimi"),
        "tax": ("Tax", "Vergisi"),
        "curr": ("Currency", "Para Birimi"),
        "id": ("ID", "Kimliği"),
    }

    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY.strip()
        self.model_name = settings.GEMINI_MODEL_NAME
        self.client = genai.Client(api_key=self.api_key) if self.api_key else None

    def generate_for_table(
        self,
        table: RawTableProfile,
        inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
    ) -> EnrichedTableGlossary:
        if self.client:
            try:
                return self._generate_with_gemini(table, inferred_fks)
            except Exception as exc:
                if not settings.ENABLE_RULE_BASED_FALLBACK:
                    raise RuntimeError(f"Gemini glossary generation failed: {exc}") from exc

        return self._generate_with_rules(table, inferred_fks)

    @staticmethod
    def _extract_clean_json(raw_text: str) -> dict:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned)

    def _validate_role(self, role: str, col, row_count: int) -> str:
        normalized = str(role).lower().strip()
        if normalized in self.VALID_ROLES:
            return normalized
        return SchemaProfilerService.classify_semantic_role(col, row_count)
    def _generate_with_gemini(
        self,
        table: RawTableProfile,
        inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
    ) -> EnrichedTableGlossary:
        cols_payload = []
        for col in table.columns:
            fk_info = inferred_fks.get((table.table_name, col.raw_column_name))
            default_role = SchemaProfilerService.classify_semantic_role(col, table.row_count)
            cols_payload.append({
                "raw_name": col.raw_column_name,
                "data_type": col.data_type,
                "is_pk": col.is_primary_key,
                "inferred_fk": fk_info[0] if fk_info else None,
                "null_ratio": col.null_ratio,
                "distinct_count": col.distinct_count,
                "samples": col.sample_values[:5],
                "suggested_role": default_role,
            })

        prompt = f"""
You are an Enterprise Data Architect and Analytics Engineer.
Analyze the following raw SQL table metadata and sample values, then produce a clean, production-grade bilingual (English & Turkish) Business Glossary and clean snake_case dbt column aliases.
Avoid SQL reserved keywords (like user, order, group, date, type, status) as standalone clean_alias names.

Table Name: {table.schema_name}.{table.table_name}
Row Count: {table.row_count}
Columns Metadata:
{json.dumps(cols_payload, ensure_ascii=False, indent=2)}

Return ONLY valid JSON matching this exact schema:
{{
  "inferred_domain": "string (e.g., Finance, E-Commerce, CRM, Logistics, HR, Operations)",
  "business_summary_en": "1-2 sentences describing what this table stores in English",
  "business_summary_tr": "Bu tablonun ne sakladığını açıklayan 1-2 cümlelik Türkçe özet",
  "columns": [
    {{
      "raw_column_name": "exact raw column name from input",
      "clean_alias": "clean_snake_case_english_name_for_dbt (e.g., net_transaction_amount, is_active_user)",
      "business_term_en": "Human-readable English business term",
      "business_term_tr": "Anlaşılır Türkçe iş terimi",
      "business_description_en": "Clear English business definition including sample context",
      "business_description_tr": "Örnek verileri de dikkate alan net Türkçe iş tanımı",
      "semantic_role": "one of: identifier, measure, dimension, timestamp"
    }}
  ]
}}
"""
        assert self.client is not None
        response = self.client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )

        tokens_used = 0
        if getattr(response, "usage_metadata", None):
            tokens_used = getattr(response.usage_metadata, "total_token_count", 0) or 0

        parsed = self._extract_clean_json(response.text or "{}")
        ai_cols_map = {item["raw_column_name"]: item for item in parsed.get("columns", [])}

        enriched_cols: List[EnrichedColumnGlossary] = []
        for col in table.columns:
            ai_item = ai_cols_map.get(col.raw_column_name)
            if ai_item:
                enriched_cols.append(
                    EnrichedColumnGlossary(
                        raw_column_name=col.raw_column_name,
                        clean_alias=self._sanitize_alias(ai_item.get("clean_alias", col.raw_column_name)),
                        business_term={
                            "en": ai_item.get("business_term_en", col.raw_column_name),
                            "tr": ai_item.get("business_term_tr", col.raw_column_name),
                        },
                        business_description={
                            "en": ai_item.get("business_description_en", ""),
                            "tr": ai_item.get("business_description_tr", ""),
                        },
                        semantic_role=self._validate_role(ai_item.get("semantic_role", ""), col, table.row_count),
                    )
                )
            else:
                enriched_cols.append(self._rule_based_column(col, table.row_count))

        return EnrichedTableGlossary(
            schema_name=table.schema_name,
            table_name=table.table_name,
            inferred_domain=parsed.get("inferred_domain", "General"),
            business_summary={
                "en": parsed.get("business_summary_en", f"Stores records for {table.table_name}."),
                "tr": parsed.get("business_summary_tr", f"{table.table_name} tablosuna ait kayıtları içerir."),
            },
            tokens_used=tokens_used,
            columns=enriched_cols,
        )

    def _generate_with_rules(
        self,
        table: RawTableProfile,
        inferred_fks: Dict[Tuple[str, str], Tuple[str, float]],
    ) -> EnrichedTableGlossary:
        enriched_cols = [self._rule_based_column(col, table.row_count) for col in table.columns]
        clean_t = table.table_name.replace("_", " ").title()

        return EnrichedTableGlossary(
            schema_name=table.schema_name,
            table_name=table.table_name,
            inferred_domain="General Analytics",
            business_summary={
                "en": f"Core entity table storing {clean_t} records ({table.row_count} rows).",
                "tr": f"{clean_t} kayıtlarını barındıran temel veri tablosu ({table.row_count} satır).",
            },
            tokens_used=0,
            columns=enriched_cols,
        )

    @staticmethod
    def _split_identifier_tokens(raw_name: str) -> List[str]:
        camel_split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw_name)
        return [t.lower() for t in re.split(r"[_\-\s]+", camel_split) if t]

    def _rule_based_column(self, col, row_count: int) -> EnrichedColumnGlossary:
        tokens = self._split_identifier_tokens(col.raw_column_name)
        en_parts: List[str] = []
        tr_parts: List[str] = []
        alias_parts: List[str] = []

        for tok in tokens:
            if tok.isdigit():
                en_parts.append(tok)
                tr_parts.append(tok)
                alias_parts.append(tok)
            elif tok in self.ABBREVIATION_DICT:
                en_w, tr_w = self.ABBREVIATION_DICT[tok]
                en_parts.append(en_w)
                tr_parts.append(tr_w)
                alias_parts.append(en_w.lower())
            else:
                en_parts.append(tok.capitalize())
                tr_parts.append(tok.capitalize())
                alias_parts.append(tok.lower())

        en_term = " ".join(en_parts) if en_parts else col.raw_column_name
        tr_term = " ".join(tr_parts) if tr_parts else col.raw_column_name
        clean_alias = self._sanitize_alias("_".join(alias_parts))
        role = SchemaProfilerService.classify_semantic_role(col, row_count)

        sample_preview = ", ".join(str(v) for v in col.sample_values[:3]) if col.sample_values else "N/A"
        return EnrichedColumnGlossary(
            raw_column_name=col.raw_column_name,
            clean_alias=clean_alias,
            business_term={"en": en_term, "tr": tr_term},
            business_description={
                "en": f"{en_term} ({col.data_type}). Null ratio: {col.null_ratio:.0%}. Sample values: {sample_preview}.",
                "tr": f"{tr_term} ({col.data_type}). Boşluk oranı: %{col.null_ratio * 100:.0f}. Örnek değerler: {sample_preview}.",
            },
            semantic_role=role,
        )

    @classmethod
    def _sanitize_alias(cls, alias: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", alias.lower()).strip("_")
        cleaned = re.sub(r"_+", "_", cleaned)
        if not cleaned or cleaned[0].isdigit():
            cleaned = f"col_{cleaned}"
        if cleaned in cls.SQL_RESERVED_WORDS:
            cleaned = f"{cleaned}_val"
        return cleaned[:128]
