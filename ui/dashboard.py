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

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")
HEALTH_URL = API_BASE.replace("/api/v1", "/health")

UI_TEXT = {
    "EN": {
        "subtitle": "Autonomous Schema Discovery, PK/FK Relationship Inference, Business Glossary & Semantic Layer / dbt Generator",
        "api_status": "API Status",
        "online": "🟢 Online",
        "offline": "🔴 Offline (Start Uvicorn)",
        "sec_tenant": "1. Tenant & Authentication",
        "company_name": "Company Name",
        "display_lang": "Display & Export Language",
        "btn_create_tenant": "Create Tenant & Generate API Key",
        "api_created": "API Key generated!",
        "api_err": "Failed to register tenant.",
        "active_key": "Active X-API-Key",
        "sec_conn": "2. Data Source Connection",
        "btn_sample_db": "Create Sample Dirty ERP Database",
        "sample_ready": "Ready",
        "conn_name": "Connection Name",
        "dialect": "SQL Dialect",
        "btn_connect": "Save & Test Connection",
        "warn_no_key": "Please generate an API Key first.",
        "connected": "Connected! ID",
        "conn_err": "Connection failed.",
        "start_hint": "👈 Generate an **API Key** and connect the **Sample Dirty ERP Database** from the left sidebar to begin.",
        "btn_run": "🚀 Run Autonomous Discovery & AI Glossary",
        "spinner_run": "Profiling tables, inferring PK/FK relationships, and generating dbt models...",
        "run_err": "Error occurred during discovery.",
        "btn_regen": "🔄 Regenerate Artifacts from Verified Terms (0 AI Cost)",
        "regen_ok": "dbt SQL, schema.yml, and BUSINESS_GLOSSARY.md regenerated with verified terms!",
        "regen_err": "Artifact regeneration failed.",
        "m_tables": "Tables Discovered",
        "m_cols": "Total Columns",
        "m_fks": "Inferred FKs",
        "m_tokens": "AI Tokens Used",
        "m_time": "Process Time (ms)",
        "tab_glossary": "📚 Business Glossary (EN) & Human-in-the-Loop",
        "tab_artifacts": "📦 Generated dbt & Semantic Layer Files",
        "rows": "rows",
        "domain": "Domain",
        "summary_lbl": "Business Summary",
        "verified": "✅ Verified",
        "ai_draft": "🤖 AI Draft",
        "btn_save": "Save",
        "toast_saved": "verified & saved!",
        "no_discovery": "No discovery run yet. Click 'Run Autonomous Discovery' above.",
        "btn_zip": "🗜️ Download Full dbt & Semantic Layer Package (.ZIP)",
        "btn_dl": "⬇️ Download",
    },
    "TR": {
        "subtitle": "Otonom Şema Keşfi, PK/FK İlişki Çıkarımı, İş Sözlüğü ve Semantic Layer / dbt Üreticisi",
        "api_status": "API Durumu",
        "online": "🟢 Çevrimiçi",
        "offline": "🔴 Çevrimdışı (Uvicorn başlatın)",
        "sec_tenant": "1. Kiracı (Tenant) & Yetkilendirme",
        "company_name": "Şirket Adı",
        "display_lang": "Görüntüleme ve Çıktı Dili",
        "btn_create_tenant": "Yeni Kiracı Hesabı & API Key Oluştur",
        "api_created": "API Key oluşturuldu!",
        "api_err": "Kiracı kaydı oluşturulamadı.",
        "active_key": "Aktif X-API-Key",
        "sec_conn": "2. Veri Kaynağı Bağlantısı",
        "btn_sample_db": "Örnek Kirli ERP Veritabanı Oluştur",
        "sample_ready": "Hazır",
        "conn_name": "Bağlantı Adı",
        "dialect": "SQL Lehçesi",
        "btn_connect": "Bağlantıyı Kaydet & Test Et",
        "warn_no_key": "Önce bir API Key oluşturun.",
        "connected": "Bağlandı! ID",
        "conn_err": "Bağlantı hatası.",
        "start_hint": "👈 Başlamak için sol menüden bir **API Key** oluşturun ve **Örnek Kirli ERP Veritabanını** bağlayın.",
        "btn_run": "🚀 Otonom Şema Keşfi & AI Sözlük Üretimini Başlat",
        "spinner_run": "Tablolar taranıyor, PK/FK ilişkileri hesaplanıyor ve dbt modelleri üretiliyor...",
        "run_err": "Keşif sırasında hata oluştu.",
        "btn_regen": "🔄 Onaylanan Terimlerle Çıktıları Yenile (0 AI Maliyeti)",
        "regen_ok": "dbt SQL, schema.yml ve BUSINESS_GLOSSARY.md dosyaları güncel onaylarla yenilendi!",
        "regen_err": "Yenileme hatası.",
        "m_tables": "Keşfedilen Tablo",
        "m_cols": "Toplam Sütun",
        "m_fks": "Tespit Edilen FK",
        "m_tokens": "AI Token Kullanımı",
        "m_time": "İşlem Süresi (ms)",
        "tab_glossary": "📚 İş Sözlüğü (TR) & Human-in-the-Loop",
        "tab_artifacts": "📦 Üretilen dbt & Semantic Layer Dosyaları",
        "rows": "satır",
        "domain": "Alan",
        "summary_lbl": "İş Özeti",
        "verified": "✅ Onaylı",
        "ai_draft": "🤖 AI Taslağı",
        "btn_save": "Kaydet",
        "toast_saved": "onaylandı!",
        "no_discovery": "Henüz keşif çalıştırılmadı. Yukarıdaki 'Otonom Şema Keşfi' butonuna tıklayın.",
        "btn_zip": "🗜️ Tüm dbt & Semantic Layer Paketini ZIP Olarak İndir",
        "btn_dl": "⬇️ İndir",
    },
}


def check_api_health() -> bool:
    try:
        res = requests.get(HEALTH_URL, timeout=3)
        return res.status_code == 200
    except Exception:
        return False


def create_sample_dirty_database(db_path: str = "demo_dirty_erp.db") -> str:
    path_obj = Path(db_path)
    if path_obj.exists():
        path_obj.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE tbl_usr_mstr (usr_id INTEGER PRIMARY KEY, usr_nm TEXT NOT NULL, usr_eml TEXT, usr_flg_01 INTEGER DEFAULT 1, crt_ts TEXT)")
    cur.execute("CREATE TABLE tbl_ord_hdr (ord_id INTEGER PRIMARY KEY, usr_id INTEGER, tx_amt_net REAL, tx_amt_grs REAL, ord_sts_cd TEXT, ord_dt TEXT, legacy_unused_col TEXT)")
    cur.executemany("INSERT INTO tbl_usr_mstr VALUES (?, ?, ?, ?, ?)", [(101, "Ahmet Yilmaz", "ahmet@example.com", 1, "2026-01-10 09:15:00"), (102, "Elif Demir", "elif@example.com", 1, "2026-02-14 14:30:00"), (103, "Mehmet Kaya", None, 0, "2026-03-01 18:45:00")])
    cur.executemany("INSERT INTO tbl_ord_hdr VALUES (?, ?, ?, ?, ?, ?, ?)", [(5001, 101, 1250.50, 1500.60, "PAID", "2026-03-05", None), (5002, 101, 420.00, 504.00, "PAID", "2026-03-08", None), (5003, 102, 3100.00, 3720.00, "SHIPPED", "2026-03-11", None), (5004, 103, 89.90, 107.88, "CANCELLED", "2026-03-12", None)])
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
for key, default in [("api_key", ""), ("connection_id", ""), ("last_summary", None), ("display_lang", "EN"), ("plan_tier", "free")]:
    if key not in st.session_state:
        st.session_state[key] = default

t = UI_TEXT[st.session_state["display_lang"]]

st.title("🛠️ SchemaForge Agent — Autonomous AI Data Architect")
st.caption(t["subtitle"])

with st.sidebar:
    api_online = check_api_health()
    st.markdown(f"**{t['api_status']}:** {t['online'] if api_online else t['offline']}")
    tier_badge = "💎 PRO PLAN" if st.session_state["plan_tier"] == "pro" else "🆓 FREE PREVIEW"
    st.markdown(f"**Subscription:** `{tier_badge}`")
    st.divider()

    st.header(t["sec_tenant"])
    company_name = st.text_input(t["company_name"], value="Acme Analytics Corp")
    pref_lang = st.selectbox(t["display_lang"], ["EN", "TR"], index=0 if st.session_state["display_lang"] == "EN" else 1)
    if pref_lang != st.session_state["display_lang"]:
        st.session_state["display_lang"] = pref_lang
        st.rerun()

    if st.button(t["btn_create_tenant"], use_container_width=True, disabled=not api_online):
        res = requests.post(f"{API_BASE}/tenants/", json={"company_name": company_name, "preferred_language": pref_lang}, timeout=10)
        if res.status_code == 201:
            data = res.json()
            st.session_state["api_key"] = data["api_key"]
            st.session_state["plan_tier"] = data.get("plan_tier", "free")
            st.success(t["api_created"])
        else:
            st.error(t["api_err"])

    if st.session_state["api_key"] and st.session_state["plan_tier"] != "pro":
        if st.button("⚡ Upgrade to Pro (Unlock Full Layer)", type="primary", use_container_width=True):
            up_res = requests.post(f"{API_BASE}/tenants/upgrade", headers={"X-API-Key": st.session_state["api_key"]}, timeout=10)
            if up_res.status_code == 200:
                st.session_state["plan_tier"] = "pro"
                st.success("Upgraded to Pro!")
                st.rerun()

    api_key_input = st.text_input(t["active_key"], value=st.session_state["api_key"], type="password")
    st.session_state["api_key"] = api_key_input

    st.divider()
    st.header(t["sec_conn"])
    if st.button(t["btn_sample_db"], use_container_width=True):
        demo_uri = create_sample_dirty_database()
        st.session_state["demo_uri"] = demo_uri
        st.info(f"{t['sample_ready']}: `{demo_uri}`")

    conn_name = st.text_input(t["conn_name"], value="Legacy ERP DWH")
    dialect = st.selectbox(t["dialect"], ["sqlite", "postgresql", "bigquery"])
    uri_hints = {
        "sqlite": st.session_state.get("demo_uri", "sqlite:///./demo_dirty_erp.db"),
        "postgresql": "postgresql://user:pass@localhost:5432/analytics_db",
        "bigquery": "bigquery://my-gcp-project/raw_erp_dataset",
    }
    conn_uri = st.text_input("Connection URI", value=uri_hints[dialect])

    if st.button(t["btn_connect"], type="primary", use_container_width=True, disabled=not api_online):
        if not st.session_state["api_key"]:
            st.warning(t["warn_no_key"])
        else:
            res = requests.post(
                f"{API_BASE}/connections/",
                headers={"X-API-Key": st.session_state["api_key"]},
                json={"connection_name": conn_name, "dialect": dialect, "connection_uri": conn_uri},
                timeout=20,
            )
            if res.status_code == 201:
                st.session_state["connection_id"] = res.json()["id"]
                st.success(f"{t['connected']}: {st.session_state['connection_id'][:8]}...")
            else:
                st.error(res.json().get("detail", t["conn_err"]))
headers = {"X-API-Key": st.session_state["api_key"]} if st.session_state["api_key"] else {}
active_conn_id = st.session_state["connection_id"]
lang_key = st.session_state["display_lang"].lower()

if not active_conn_id:
    st.info(t["start_hint"])
    st.stop()

col_run, col_regen = st.columns([1, 1])
with col_run:
    if st.button(t["btn_run"], type="primary", use_container_width=True):
        with st.spinner(t["spinner_run"]):
            run_res = requests.post(f"{API_BASE}/discovery/{active_conn_id}/run", headers=headers, timeout=180)
            if run_res.status_code == 200:
                summary = run_res.json()
                summary["process_ms"] = run_res.headers.get("X-Process-Time-Ms", "-")
                st.session_state["last_summary"] = summary
            else:
                st.error(run_res.json().get("detail", t["run_err"]))

with col_regen:
    if st.button(t["btn_regen"], use_container_width=True):
        regen_res = requests.post(f"{API_BASE}/discovery/{active_conn_id}/regenerate-artifacts", headers=headers, timeout=60)
        if regen_res.status_code == 200:
            st.success(t["regen_ok"])
        else:
            st.error(regen_res.json().get("detail", t["regen_err"]))

if st.session_state["last_summary"]:
    s = st.session_state["last_summary"]
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(t["m_tables"], s["tables_discovered"])
    m2.metric(t["m_cols"], s["total_columns"])
    m3.metric(t["m_fks"], s["inferred_relationships"])
    m4.metric(t["m_tokens"], s["total_tokens_used"])
    m5.metric(t["m_time"], s.get("process_ms", "-"))

tab_glossary, tab_artifacts, tab_managed = st.tabs([
    t["tab_glossary"],
    "📄 Semantic Layer & Glossary",
    "⚙️ Managed Semantic Execution",
])

with tab_glossary:
    tbl_res = requests.get(f"{API_BASE}/discovery/{active_conn_id}/tables", headers=headers, timeout=20)
    if tbl_res.status_code == 200 and tbl_res.json():
        for tbl in tbl_res.json():
            with st.expander(f"🗂️ {tbl['schema_name']}.{tbl['table_name']} — {t['domain']}: {tbl['inferred_domain']} ({tbl['row_count']} {t['rows']})", expanded=True):
                summary_text = tbl["business_summary"].get(lang_key) or tbl["business_summary"].get("en", "")
                st.write(f"**{t['summary_lbl']}:** {summary_text}")

                for col in tbl["columns"]:
                    c1, c2, c3, c4 = st.columns([2.5, 3, 1.8, 1.2])
                    badge = t["verified"] if col["is_verified"] else t["ai_draft"]
                    c1.markdown(f"`{col['raw_column_name']}` ({col['data_type']}) • {badge}")
                    if col["is_primary_key"]:
                        c1.caption("🔑 Primary Key")
                    elif col["inferred_fk_target"]:
                        c1.caption(f"🔗 FK → `{col['inferred_fk_target']}` ({col['fk_confidence_score']*100:.0f}%)")

                    current_term = col["business_term"].get(lang_key) or col["business_term"].get("en", "")
                    new_term = c2.text_input("Term", value=current_term, key=f"term_{lang_key}_{col['id']}", label_visibility="collapsed")

                    roles = ["identifier", "measure", "dimension", "timestamp"]
                    cur_role = col["semantic_role"] if col["semantic_role"] in roles else "dimension"
                    new_role = c3.selectbox("Role", roles, index=roles.index(cur_role), key=f"role_{col['id']}", label_visibility="collapsed")

                    if c4.button(t["btn_save"], key=f"btn_{col['id']}"):
                        patch_payload = {
                            "semantic_role": new_role,
                            "is_verified": True,
                            "business_term_tr" if lang_key == "tr" else "business_term_en": new_term,
                        }
                        patch_res = requests.patch(f"{API_BASE}/discovery/columns/{col['id']}/verify", headers=headers, json=patch_payload, timeout=10)
                        if patch_res.status_code == 200:
                            st.toast(f"{col['raw_column_name']} {t['toast_saved']}")
                            st.rerun()
    else:
        st.warning(t["no_discovery"])

with tab_artifacts:
    art_res = requests.get(f"{API_BASE}/discovery/{active_conn_id}/artifacts", headers=headers, timeout=20)
    if art_res.status_code == 200 and art_res.json():
        artifacts = art_res.json()
        is_locked = artifacts[0].get("is_locked", True)

        if is_locked:
            st.warning("🔒 Free Preview Mode: Only the first 14 lines are visible. Upgrade to Pro in the sidebar to unlock full Semantic Layer & downloads.")
        else:
            st.download_button(
                label="🗜️ Download Semantic Layer & Glossary Package (.ZIP)",
                data=build_artifacts_zip(artifacts),
                file_name=f"schemaforge_semantic_package_v{artifacts[0]['version']}.zip",
                mime="application/zip",
                type="primary",
            )

        for art in artifacts:
            with st.expander(f"📄 {art['file_name']} (v{art['version']} • {art['file_size_bytes']} bytes)", expanded=True):
                lang_syntax = "yaml" if art["file_name"].endswith(".yml") else "markdown"
                st.code(art["content"], language=lang_syntax)
                if not is_locked:
                    st.download_button(
                        label=f"{t['btn_dl']} {art['file_name']}",
                        data=art["content"],
                        file_name=art["file_name"],
                        mime="text/plain",
                        key=f"dl_{art['id']}",
                    )

with tab_managed:
    st.subheader("SchemaForge Managed Execution Engine")
    st.caption("Transformations and semantic views are executed directly inside SchemaForge without exposing internal pipeline source code.")
    if st.session_state["plan_tier"] != "pro":
        st.info("🔒 Upgrade to **Pro Plan** in the left sidebar to execute managed semantic transformations.")
    else:
        if st.button("▶️ Execute Managed Semantic Layer Sync", type="primary"):
            exec_res = requests.post(f"{API_BASE}/discovery/{active_conn_id}/execute-managed-sync", headers=headers, timeout=30)
            if exec_res.status_code == 200:
                st.success("Managed Semantic Layer synchronized successfully!")
                st.json(exec_res.json())
            else:
                st.error(exec_res.json().get("detail", "Execution error."))
