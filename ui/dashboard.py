import io
import os
import sqlite3
import zipfile
from pathlib import Path
import requests
import streamlit as st

st.set_page_config(
    page_title="SchemaForge Agent | AI Semantic Layer",
    page_icon="🛠️",
    layout="wide",
)

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0")
HEALTH_URL = API_BASE.replace("/api/v1", "/health")


def check_api_health() -> bool:
    try:
        res = requests.get(HEALTH_URL, timeout=3)
        return res.status_code == 200
    except Exception:
        return False


def create_sample_dirty_database(db_path: str = "demo_dirty_erp.db") -> str:
    """Portföy ve müşteri demosu için dokümante edilmemiş, kısaltmalı ERP/E-Ticaret veritabanı üretir."""
    path_obj = Path(db_path)
    if path_obj.exists():
        path_obj.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE tbl_usr_mstr (
            usr_id INTEGER PRIMARY KEY,
            usr_nm TEXT NOT NULL,
            usr_eml TEXT,
            usr_flg_01 INTEGER DEFAULT 1,
            crt_ts TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE tbl_ord_hdr (
            ord_id INTEGER PRIMARY KEY,
            usr_id INTEGER,
            tx_amt_net REAL,
            tx_amt_grs REAL,
            ord_sts_cd TEXT,
            ord_dt TEXT,
            legacy_unused_col TEXT
        )
    """)

    cur.executemany(
        "INSERT INTO tbl_usr_mstr VALUES (?, ?, ?, ?, ?)",
        [
            (101, "Ahmet Yılmaz", "ahmet@example.com", 1, "2026-01-10 09:15:00"),
            (102, "Elif Demir", "elif@example.com", 1, "2026-02-14 14:30:00"),
            (103, "Mehmet Kaya", None, 0, "2026-03-01 18:45:00"),
        ],
    )
    cur.executemany(
        "INSERT INTO tbl_ord_hdr VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (5001, 101, 1250.50, 1500.60, "PAID", "2026-03-05", None),
            (5002, 101, 420.00, 504.00, "PAID", "2026-03-08", None),
            (5003, 102, 3100.00, 3720.00, "SHIPPED", "2026-03-11", None),
            (5004, 103, 89.90, 107.88, "CANCELLED", "2026-03-12", None),
        ],
    )
    conn.commit()
    conn.close()
    return f"sqlite:///./{db_path}"


def build_artifacts_zip(artifacts: list) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for art in artifacts:
            zf.writestr(art["file_name"], art["content"])
    buf.seek(0)
    return buf.getvalue()


st.title("🛠️ SchemaForge Agent — Autonomous AI Data Architect")
st.caption("Otonom Şema Keşfi, PK/FK İlişki Çıkarımı, Çift Dilli (TR/EN) İş Sözlüğü ve Semantic Layer / dbt Üreticisi")

for key, default in [("api_key", ""), ("connection_id", ""), ("last_summary", None)]:
    if key not in st.session_state:
        st.session_state[key] = default

with st.sidebar:
    api_online = check_api_health()
    st.markdown(f"**API Durumu:** {'🟢 Çevrimiçi' if api_online else '🔴 Çevrimdışı (Uvicorn başlatın)'}")
    st.divider()

    st.header("1. Kiracı (Tenant) & Yetkilendirme")
    company_name = st.text_input("Şirket Adı", value="Acme Analytics Corp")
    pref_lang = st.selectbox("Varsayılan Çıktı Dili", ["TR", "EN"])

    if st.button("Yeni Kiracı Hesabı & API Key Oluştur", use_container_width=True, disabled=not api_online):
        res = requests.post(
            f"{API_BASE}/tenants/",
            json={"company_name": company_name, "preferred_language": pref_lang},
            timeout=10,
        )
        if res.status_code == 201:
            data = res.json()
            st.session_state["api_key"] = data["api_key"]
            st.success("API Key oluşturuldu!")
        else:
            st.error("Kiracı kaydı oluşturulamadı.")

    api_key_input = st.text_input("Aktif X-API-Key", value=st.session_state["api_key"], type="password")
    st.session_state["api_key"] = api_key_input

    st.divider()
    st.header("2. Veri Kaynağı Bağlantısı")
    if st.button("Örnek Kirli ERP Veritabanı Oluştur", use_container_width=True):
        demo_uri = create_sample_dirty_database()
        st.session_state["demo_uri"] = demo_uri
        st.info(f"Hazır: `{demo_uri}`")

    conn_name = st.text_input("Bağlantı Adı", value="Legacy ERP DWH")
    dialect = st.selectbox("SQL Lehçesi", ["sqlite", "postgresql", "bigquery"])
    uri_hints = {
        "sqlite": st.session_state.get("demo_uri", "sqlite:///./demo_dirty_erp.db"),
        "postgresql": "postgresql://user:pass@localhost:5432/analytics_db",
        "bigquery": "bigquery://my-gcp-project/raw_erp_dataset",
    }
    conn_uri = st.text_input("Connection URI", value=uri_hints[dialect])

    if st.button("Bağlantıyı Kaydet & Test Et", type="primary", use_container_width=True, disabled=not api_online):
        if not st.session_state["api_key"]:
            st.warning("Önce bir API Key oluşturun.")
        else:
            res = requests.post(
                f"{API_BASE}/connections/",
                headers={"X-API-Key": st.session_state["api_key"]},
                json={"connection_name": conn_name, "dialect": dialect, "connection_uri": conn_uri},
                timeout=20,
            )
            if res.status_code == 201:
                st.session_state["connection_id"] = res.json()["id"]
                st.success(f"Bağlandı! ID: {st.session_state['connection_id'][:8]}...")
            else:
                st.error(res.json().get("detail", "Bağlantı hatası."))
headers = {"X-API-Key": st.session_state["api_key"]} if st.session_state["api_key"] else {}
active_conn_id = st.session_state["connection_id"]

if not active_conn_id:
    st.info("👈 Başlamak için sol menüden bir **API Key** oluşturun ve **Örnek Kirli ERP Veritabanını** bağlayın.")
    st.stop()

col_run, col_regen = st.columns([1, 1])
with col_run:
    if st.button("🚀 Otonom Şema Keşfi & AI Sözlük Üretimini Başlat", type="primary", use_container_width=True):
        with st.spinner("Tablolar taranıyor, PK/FK ilişkileri hesaplanıyor ve dbt modelleri üretiliyor..."):
            run_res = requests.post(f"{API_BASE}/discovery/{active_conn_id}/run", headers=headers, timeout=180)
            if run_res.status_code == 200:
                summary = run_res.json()
                summary["process_ms"] = run_res.headers.get("X-Process-Time-Ms", "-")
                st.session_state["last_summary"] = summary
            else:
                st.error(run_res.json().get("detail", "Keşif sırasında hata oluştu."))

with col_regen:
    if st.button("🔄 Onaylanan Terimlerle Çıktıları Yenile (0 AI Maliyeti)", use_container_width=True):
        regen_res = requests.post(
            f"{API_BASE}/discovery/{active_conn_id}/regenerate-artifacts", headers=headers, timeout=60
        )
        if regen_res.status_code == 200:
            st.success("dbt SQL, schema.yml ve BUSINESS_GLOSSARY.md dosyaları güncel onaylarla yenilendi!")
        else:
            st.error(regen_res.json().get("detail", "Yenileme hatası."))

if st.session_state["last_summary"]:
    s = st.session_state["last_summary"]
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Keşfedilen Tablo", s["tables_discovered"])
    m2.metric("Toplam Sütun", s["total_columns"])
    m3.metric("Tespit Edilen FK", s["inferred_relationships"])
    m4.metric("AI Token Kullanımı", s["total_tokens_used"])
    m5.metric("İşlem Süresi (ms)", s.get("process_ms", "-"))

tab_glossary, tab_artifacts = st.tabs(["📚 Çift Dilli İş Sözlüğü & Human-in-the-Loop", "📦 Üretilen dbt & Semantic Layer Dosyaları"])

with tab_glossary:
    tbl_res = requests.get(f"{API_BASE}/discovery/{active_conn_id}/tables", headers=headers, timeout=20)
    if tbl_res.status_code == 200 and tbl_res.json():
        for tbl in tbl_res.json():
            with st.expander(f"🗂️ {tbl['schema_name']}.{tbl['table_name']} — Alan: {tbl['inferred_domain']} ({tbl['row_count']} satır)", expanded=True):
                st.write(f"**EN:** {tbl['business_summary'].get('en', '')}")
                st.write(f"**TR:** {tbl['business_summary'].get('tr', '')}")

                for col in tbl["columns"]:
                    c1, c2, c3, c4, c5 = st.columns([2.2, 2, 2, 1.5, 1.1])
                    status_badge = "✅ Onaylı" if col["is_verified"] else "🤖 AI Taslağı"
                    c1.markdown(f"`{col['raw_column_name']}` ({col['data_type']}) • {status_badge}")
                    if col["is_primary_key"]:
                        c1.caption("🔑 Primary Key")
                    elif col["inferred_fk_target"]:
                        c1.caption(f"🔗 FK → `{col['inferred_fk_target']}` (%{col['fk_confidence_score']*100:.0f})")

                    new_en = c2.text_input("EN Terim", value=col["business_term"].get("en", ""), key=f"en_{col['id']}", label_visibility="collapsed")
                    new_tr = c3.text_input("TR Terim", value=col["business_term"].get("tr", ""), key=f"tr_{col['id']}", label_visibility="collapsed")
                    roles = ["identifier", "measure", "dimension", "timestamp"]
                    cur_role = col["semantic_role"] if col["semantic_role"] in roles else "dimension"
                    new_role = c4.selectbox("Rol", roles, index=roles.index(cur_role), key=f"role_{col['id']}", label_visibility="collapsed")

                    if c5.button("Kaydet", key=f"btn_{col['id']}"):
                        patch_res = requests.patch(
                            f"{API_BASE}/discovery/columns/{col['id']}/verify",
                            headers=headers,
                            json={"business_term_en": new_en, "business_term_tr": new_tr, "semantic_role": new_role, "is_verified": True},
                            timeout=10,
                        )
                        if patch_res.status_code == 200:
                            st.toast(f"{col['raw_column_name']} onaylandı!")
                            st.rerun()
    else:
        st.warning("Henüz keşif çalıştırılmadı. Yukarıdaki 'Otonom Şema Keşfi' butonuna tıklayın.")

with tab_artifacts:
    art_res = requests.get(f"{API_BASE}/discovery/{active_conn_id}/artifacts", headers=headers, timeout=20)
    if art_res.status_code == 200 and art_res.json():
        artifacts = art_res.json()
        st.download_button(
            label="🗜️ Tüm dbt & Semantic Layer Paketini ZIP Olarak İndir",
            data=build_artifacts_zip(artifacts),
            file_name=f"schemaforge_dbt_package_v{artifacts[0]['version']}.zip",
            mime="application/zip",
            type="primary",
        )
        for art in artifacts:
            with st.expander(f"📄 {art['file_name']} (v{art['version']} • {art['file_size_bytes']} bytes)", expanded=(art["file_name"] == "schema.yml")):
                lang_syntax = "sql" if art["file_name"].endswith(".sql") else ("yaml" if art["file_name"].endswith(".yml") else "markdown")
                st.code(art["content"], language=lang_syntax)
                st.download_button(
                    label=f"⬇️ {art['file_name']} İndir",
                    data=art["content"],
                    file_name=art["file_name"],
                    mime="text/plain",
                    key=f"dl_{art['id']}",
                )
