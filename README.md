# 🛠️ SchemaForge Agent | Autonomous Semantic Layer & Bilingual Business Glossary Platform

[![Python 3.11+](https://shields.io)](https://python.org)
[![FastAPI](https://shields.io)](https://tiangolo.com)
[![Streamlit](https://shields.io)](https://streamlit.io)
[![Docker Ready](https://shields.io)](https://docker.com)

[🇹🇷 Türkçe](#-türkçe) | [🇬🇧 English](#-english)

---

## 🇹🇷 Türkçe

### 🎥 Proje Tanıtım Videosu
> **[▶️ Loom Tanıtım Videosunu İzlemek İçin Tıklayın](https://www.loom.com/share/c644e2b8aad84da8879b279d2520a9c6)**

---

### 📌 Proje Hakkında ve Amacı
**SchemaForge Agent** (Katalog Proje #11), dokümante edilmemiş ve karmaşık eski veritabanlarını (**PostgreSQL, Google BigQuery, SQLite**) otonom olarak analiz edip üretime hazır bir **Semantik Katman (`schema.yml`)** ve **Çift Dilli (EN/TR) İş Sözlüğü (`BUSINESS_GLOSSARY.md`)** oluşturan çok kiracılı (**multi-tenant**) bir B2B SaaS platformudur.

Temel hedefi; veri ekiplerinin ve yapay zeka ajanlarının (Text-to-SQL / BI) karmaşık, anlamsız tablo/sütun adlarını (`tbl_usr_mstr`, `cust_mstr`, `inv_hdr`) anlamlandırmak için harcadığı haftalar süren manuel eforu ortadan kaldırmak, kişisel verileri (PII/KVKK) koruyarak güvenilir bir veri temeli sunmaktır.

---

### 🏗️ Genel Mimari Yapı

Sistem, veri güvenliğini ve fikri mülkiyeti (IP) koruyacak şekilde dört temel katmandan oluşur:

```mermaid
graph TD
    Client["🖥️ İstemci & Kontrol Katmanı<br/>(ui/dashboard.py & Swagger API)"] -->|X-API-Key SHA-256| Gateway["🛡️ Güvenlik & Çok Kiracılı Ağ Geçidi<br/>(tenants.py, connections.py, SSRF Shield)"]
    Gateway -->|READ-ONLY Bağlantı| DB[("🗄️ Müşteri Veritabanları<br/>(PostgreSQL / BigQuery / SQLite)")]
    Gateway --> Engine["🧠 Otonom Keşif & Hibrit AI Motoru<br/>(RelationshipInferencer + PII Masking + Gemini 2.5)"]
    Engine -->|Human-in-the-Loop Onay| Delivery["📦 Ticari Teslimat & Managed Runtime<br/>(Free/Pro Kilit + execute-managed-sync)"]
```

1. **İstemci & Kontrol Katmanı (`ui/dashboard.py` & REST API):**
   * Tercihe bağlı İngilizce / Türkçe dinamik arayüz, kiracı yönetimi, canlı ERP demo veritabanı üreticisi ve Swagger/OpenAPI (`/docs`) dokümantasyonu sunar.
2. **Güvenlik & Çok Kiracılı Ağ Geçidi (`app/api/tenants.py`, `app/api/connections.py`):**
   * `SHA-256` özetlemeli API anahtarları (`X-API-Key`) ile tam kiracı izolasyonu sağlar.
   * **SSRF Kalkanı** ve zorunlu **`READ-ONLY`** bağlantı kurallarıyla hem iç ağı hem de müşteri veritabanını korur.
3. **Otonom Keşif & Hibrit AI Motoru (`app/connectors/`, `app/services/`):**
   * Şema profilleme, PII (kişisel veri) maskeleme, gizli PK/FK ilişki çıkarımı ve **Google Gemini 2.5** yapılandırılmış JSON çıkarımı yapar; API anahtarı olmadığında sıfır maliyetli kural tabanlı yedek motor devreye girer.
4. **Ticari Teslimat & Yönetilen Çalıştırma Katmanı (`app/api/discovery.py`):**
   * Abonelik seviyesine göre (`free` / `pro`) önizleme kısıtlaması uygular; dahili dönüşüm kodlarını dışarıya vermeden **Managed Semantic Execution** motoruyla işlemleri doğrudan SchemaForge üzerinde yürütür.

---

### ✨ Öne Çıkan Özellikler ve Son İyileştirmeler

* **Akıllı ERP İlişki Çıkarımı (`RelationshipInferencer`):** Veritabanında açık `FOREIGN KEY` tanımı bulunmasa bile `tbl_usr_mstr`, `cust_mstr`, `inv_hdr` gibi kurumsal önek/sonekleri normalize edip örnek veri örtüşmesini hesaplayarak **%99 güven skoruyla** PK/FK bağlantılarını tespit eder.
* **Human-in-the-Loop (Analist Onay Akışı) & Sıfır AI Maliyeti:** Veri analistleri AI taslağı iş terimlerini ve semantik rolleri (`identifier`, `measure`, `dimension`, `timestamp`) onaylayabilir (`✅ Verified`); onay sonrasında çıktı dosyaları LLM'e tekrar istek atılmadan **0 token maliyetiyle** yenilenir.
* **Ticari Freemium / Pro Kilit ve IP Koruması:**
  * *Free Plan:* Üretilen `schema.yml` ve `BUSINESS_GLOSSARY.md` dosyalarının yalnızca ilk 14 satırlık önizlemesini gösterir; indirmeleri (`402 Payment Required`) kilitler.
  * *Pro Plan & Managed Runtime:* Dahili SQL dönüşüm kodlarını müşteriye vermeden fikri mülkiyeti korur; temizlenmiş semantik varlıkları doğrudan platformun kendi yürütme motorunda (`execute-managed-sync`) çalıştırır.
* **Tek Tıkla Başlatma & Üretim Hazırlığı:** `run_app.py` ve `start_schemaforge.bat` ile FastAPI sunucusunu ve Streamlit arayüzünü tek adımda başlatır; ayrıca non-root Docker imajı ve uçtan uca Pytest testleriyle üretim ortamına hazırdır.

---

### 🛠️ Kullanılan Teknolojiler
* **Dil & Backend:** Python 3.11+, FastAPI, SQLAlchemy, Pydantic, SQLGlot
* **Veritabanı & Bağlayıcılar:** PostgreSQL, Google BigQuery, SQLite
* **Yapay Zeka & Veri İşleme:** Google Gemini 2.5 (Structured JSON) + Kural Tabanlı Hibrit Fallback Motoru, Pandas
* **Arayüz & DevOps:** Streamlit (EN/TR), Docker & Docker Compose (Non-Root), Pytest, GitHub Actions CI

---

### ⚙️ Kurulum ve Kullanım

#### Seçenek 1: Tek Tıkla / Yerel Kurulum
1. **Depoyu klonlayın ve ortam değişkenlerini ayarlayın:**
   ```bash
   git clone https://github.com/lutfullahsa/Shema-Forge
   cd Shema-Forge
   cp .env.example .env
   ```
2. **Gereksinimleri yükleyin ve uygulamayı başlatın:**
   ```bash
   pip install -r requirements.txt
   python run_app.py
   ```
   *(Windows kullanıcıları doğrudan `start_schemaforge.bat` dosyasına çift tıklayarak hem FastAPI `/docs` hem de Streamlit arayüzünü başlatabilir.)*

#### Seçenek 2: Docker ile Tek Komutta Kurulum
```bash
docker-compose up -d --build
```
* **Streamlit Kontrol Paneli:** `http://localhost:8501`
* **FastAPI Swagger Dokümantasyonu:** `http://localhost:8000/docs`

---

## 🇬🇧 English

### 🎥 Project Demo Video
> **[▶️ Click Here to Watch the Loom Demo Video](https://www.loom.com/share/c644e2b8aad84da8879b279d2520a9c6)**

---

### 📌 About the Project & Purpose
**SchemaForge Agent** (Catalog Project #11) is a multi-tenant B2B SaaS platform that autonomously analyzes undocumented, legacy databases (**PostgreSQL, Google BigQuery, SQLite**) to generate production-ready **Semantic Layers (`schema.yml`)** and **Bilingual (EN/TR) Business Glossaries (`BUSINESS_GLOSSARY.md`)**.

It eliminates weeks of manual data modeling overhead for data engineering teams and AI agents (Text-to-SQL / BI) by automatically decoding cryptic ERP/legacy schemas (`tbl_usr_mstr`, `cust_mstr`, `inv_hdr`) while strictly protecting sensitive PII data and intellectual property.

---

### 🏗️ System Architecture

The platform is built on a four-layer security-first and IP-protected architecture:

1. **Client & Control Layer (`ui/dashboard.py` & REST API):**
   * Provides a dynamic bilingual (EN/TR) Streamlit dashboard, tenant management, a live ERP demo database generator, and interactive Swagger/OpenAPI (`/docs`) documentation.
2. **Security & Multi-Tenant Gateway (`app/api/tenants.py`, `app/api/connections.py`):**
   * Enforces strict tenant isolation using `SHA-256` hashed API keys (`X-API-Key`).
   * Protects internal networks and client databases via an **SSRF Shield** and mandatory **`READ-ONLY`** connection enforcement.
3. **Autonomous Discovery & Hybrid AI Engine (`app/connectors/`, `app/services/`):**
   * Executes schema profiling, PII masking, hidden PK/FK relationship inference, and **Google Gemini 2.5** structured JSON extraction—with a zero-cost rule-based fallback engine when no API key is configured.
4. **Commercial Delivery & Managed Runtime Layer (`app/api/discovery.py`):**
   * Applies subscription-based (`free` / `pro`) preview gating and executes semantic transformations directly inside SchemaForge via the **Managed Semantic Execution** runtime without exposing proprietary SQL transformation code.

---

### ✨ Key Features & Recent Enhancements

* **Intelligent ERP Relationship Inference (`RelationshipInferencer`):** Detects hidden PK/FK links with up to **99% confidence** even without explicit `FOREIGN KEY` constraints by normalizing enterprise prefixes/suffixes (`tbl_usr_mstr`, `cust_mstr`, `inv_hdr`) and calculating sample data overlap.
* **Human-in-the-Loop Analyst Approval & Zero-Token Regeneration:** Data analysts can review and verify AI-drafted business terms and semantic roles (`identifier`, `measure`, `dimension`, `timestamp`); post-approval artifacts regenerate at **0 token cost** without re-querying the LLM.
* **Commercial Freemium / Pro Gating & IP Protection:**
  * *Free Plan:* Displays a 14-line preview of generated `schema.yml` and `BUSINESS_GLOSSARY.md` artifacts while gating full downloads (`402 Payment Required`).
  * *Pro Plan & Managed Runtime:* Protects proprietary SQL transformation logic while running cleansed semantic entities directly on the platform's managed engine (`execute-managed-sync`).
* **One-Click Launch & Production Readiness:** Launches both FastAPI and Streamlit simultaneously via `run_app.py` or `start_schemaforge.bat`, backed by a non-root Docker image and end-to-end Pytest suites.

---

### 🛠️ Tech Stack
* **Core & Backend:** Python 3.11+, FastAPI, SQLAlchemy, Pydantic, SQLGlot
* **Databases & Connectors:** PostgreSQL, Google BigQuery, SQLite
* **AI & Data Profiling:** Google Gemini 2.5 (Structured JSON) + Rule-Based Hybrid Fallback, Pandas
* **Frontend & DevOps:** Streamlit (EN/TR), Non-Root Docker & Docker Compose, Pytest, GitHub Actions CI

---

### ⚙️ Installation & Quick Start

#### Option 1: Local One-Click Launch
```bash
git clone https://github.com/lutfullahsa/Shema-Forge
cd Shema-Forge
cp .env.example .env
pip install -r requirements.txt
python run_app.py
```
*(On Windows, double-click `start_schemaforge.bat` to launch both FastAPI and Streamlit in one step.)*


Option 2: Docker Compose

bash docker-compose up -d --build 
• Streamlit Dashboard: http://localhost:8501
• FastAPI Swagger Docs: http://localhost:8000/docs
