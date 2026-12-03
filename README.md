# 🛠️ SchemaForge Agent — Autonomous AI Data Architect & Semantic Layer Engine

[![Python 3.12+](https://shields.io)](https://python.org)
[![FastAPI](https://shields.io)](https://tiangolo.com)
[![Google Gemini](https://shields.io)](https://google.dev)
[![Streamlit](https://shields.io)](https://streamlit.io)
[![Docker Ready](https://shields.io)](https://docker.com)
[![CI Pipeline](https://shields.io)](https://github.com)

> **🇬🇧 English** | **[🇹🇷 Türkçe Dokümantasyon İçin Aşağı Kaydırın](#-schemaforge-agent--otonom-yapay-zeka-veri-mimarı-ve-semantik-katman-motoru)**

**SchemaForge Agent** is a multi-tenant B2B SaaS platform that autonomously connects to undocumented, legacy databases (**PostgreSQL, Google BigQuery, SQLite**), infers hidden Primary/Foreign Key relationships, generates a bilingual (**EN/TR**) Business Glossary with **Human-in-the-Loop** verification, and compiles production-ready **Semantic Layer YAML** and **Managed Transformation Pipelines** without exposing proprietary transformation logic.

---

### 🏗️ Enterprise System Architecture

```mermaid
flowchart LR
    subgraph Client ["Client & Analyst Layer"]
        UI["Streamlit Control Panel\n(EN / TR Dynamic UI)"]
        API_Client["REST / Swagger Client\n(X-API-Key Auth)"]
    end

    subgraph Security ["Security & Multi-Tenancy Gateway"]
        Auth["SHA-256 API Key Auth\n& Tenant Isolation"]
        SSRF["SSRF & Read-Only\nSQL Firewall"]
        Tier["Freemium / Pro\nPaywall & Preview Mask"]
    end

    subgraph Core ["Autonomous Discovery & AI Engine"]
        Conn["SQLAlchemy & BigQuery\nRead-Only Connectors"]
        Rel["Heuristic + Value Overlap\nPK/FK Inferencer"]
        LLM["Gemini 2.5 Flash Structurer\n+ Zero-Cost Rule Fallback"]
        HITL["Human-in-the-Loop\nAnalyst Verification"]
    end

    subgraph Outputs ["Deliverables & Managed Runtime"]
        YAML["Semantic Layer YAML\n& Business Glossary (.md)"]
        Exec["SchemaForge Managed\nExecution Runtime"]
    end

    UI & API_Client --> Auth --> SSRF --> Conn
    Conn --> Rel --> LLM --> HITL
    HITL --> Tier
    Tier -->|Free Preview| YAML
    Tier -->|Pro Plan| Exec & YAML
```

---

### ✨ Key Engineering & Product Highlights

* **Autonomous Schema Profiling & PK/FK Inference:** Automatically detects undocumented foreign key relationships across legacy ERP tables (e.g., `tbl_ord_hdr.usr_id` $\rightarrow$ `tbl_usr_mstr.usr_id`) using canonical token normalization and sample value overlap scoring (**up to 99% confidence**).
* **Hybrid AI + Zero-Cost Fallback Engine:** Powered by **Google Gemini 2.5** with structured JSON output (`Pydantic`) and automatic **PII masking** before LLM transmission. Includes a deterministic rule-based engine for offline/zero-token execution.
* **Human-in-the-Loop (HITL) Governance:** Data analysts can review, edit, and approve AI-generated business terms (`identifier`, `measure`, `dimension`, `timestamp`) and regenerate all downstream artifacts at **zero AI token cost**.
* **Enterprise Security & SaaS Monetization:**
  * **Multi-Tenant Isolation:** Cryptographic `SHA-256` hashed API keys (`sf_live_...`) with strict row-level tenant scoping.
  * **SSRF & Read-Only Protection:** Blocks internal metadata IPs (`169.254.169.254`), loopback system DBs, and enforces `READ ONLY` transactions.
  * **Tiered Access & IP Protection:** Free users get a 14-line preview; Pro subscribers unlock full Semantic YAML exports and **Managed Semantic Execution** without exposing internal source code.

---

### 🚀 Quick Start (One-Click or Docker)

#### Option 1: One-Click Local Launch (Windows / Python)
```bash
git clone https://github.comlutfullahsa/Shema-Forge.git
cd Shema-Forge
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

# Starts FastAPI Backend + Streamlit UI automatically
python run_app.py
```

#### Option 2: Production Docker Compose (Non-Root Containers)
```bash
docker compose up --build
# API Docs: http://localhost:8000/docs
# Dashboard: http://localhost:8501
```

#### Run Automated Pytest Suite
```bash
python -m pytest -v
```
---

## 🇹🇷 SchemaForge Agent — Otonom Yapay Zeka Veri Mimarı ve Semantik Katman Motoru

**SchemaForge Agent**, dokümante edilmemiş karmaşık ve eski veritabanlarına (**PostgreSQL, Google BigQuery, SQLite**) salt-okunur (read-only) olarak bağlanan; gizli **Primary Key / Foreign Key** ilişkilerini otomatik keşfeden, **Human-in-the-Loop** onay mekanizmalı çift dilli (**TR/EN**) İş Sözlüğü üreten ve arka plan dönüşüm kodlarını dışarıya sızdırmadan üretime hazır **Semantic Layer YAML** katmanı oluşturan çok kiracılı (multi-tenant) bir B2B SaaS platformudur.

### 🎯 Çözdüğü Kurumsal Problem
Kurumsal şirketlerdeki eski ERP ve veri ambarı sistemlerinde yüzlerce kısaltmalı tablo (`tbl_ord_hdr`, `tx_amt_net`, `usr_flg_01`) bulunur ve bu tablolar arasında açık `FOREIGN KEY` kısıtları tanımlı değildir. Veri mühendislerinin ve analistlerin bu yapıyı manuel haritalandırması haftalar sürer ve şirket içi AI / Text-to-SQL ajanlarının hatalı sorgu üretmesine yol açar. **SchemaForge Agent bu süreci saniyelere indirir.**

### 🛡️ Öne Çıkan Mimari ve Güvenlik Özellikleri

| Katman | Teknoloji & Yaklaşım | Sağladığı İş Değeri |
| :--- | :--- | :--- |
| **Veri Keşfi & İlişki Çıkarımı** | SQLAlchemy Inspector + BigQuery + Değer Örtüşme Algoritması | Açık FK olmayan tablolarda **%99 güven skoruyla** gizli ilişkileri bulur. |
| **Yapay Zeka & Gizlilik** | Gemini 2.5 + PII Maskeleme + Kural Tabanlı Yedek Motor | Hassas verileri (e-posta, TC, telefon) maskeler; API olmadan da çalışır. |
| **Human-in-the-Loop (HITL)** | Analist Onay Akışı + Versiyonlu Artifact Üretimi | Onaylanan terimlerle **0 AI token maliyetiyle** çıktı dosyalarını yeniler. |
| **Siber Güvenlik & SaaS** | SHA-256 API Key + SSRF Kalkanı + Free/Pro Paywall | Kiracı izolasyonu sağlar, iç ağ saldırılarını engeller, fikri mülkiyeti korur. |

### 📂 Proje Dizin Yapısı

```text
p11-ShemaForge/
├── app/
│   ├── api/            # FastAPI uç noktaları (Tenants, Connections, Discovery, Managed Sync)
│   ├── connectors/     # PostgreSQL, BigQuery ve SQLite salt-okunur bağlayıcıları
│   ├── services/       # PK/FK ilişki çıkarımı, Gemini AI yapılandırıcı, Semantic YAML üreteci
│   ├── security.py     # SHA-256 API Key doğrulama ve SSRF güvenlik kalkanı
│   └── models.py       # SQLAlchemy 2.0 çok kiracılı veri modelleri
├── ui/
│   └── dashboard.py    # Dinamik EN/TR Streamlit kontrol paneli ve canlı ERP demosu
├── tests/              # Uçtan uca izolasyon, güvenlik ve paywall Pytest test paketi
├── run_app.py          # Tek komutla Backend + UI başlatıcı
├── Dockerfile          # Non-root (appuser) güvenlikli üretim imajı
└── docker-compose.yml  # API ve UI servis orkestrasyonu
```

### 👤 Geliştirici / Developer
**Lütfullah** — *AI Data Architect & Full-Stack Backend Engineer*
