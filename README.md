# TradePulse 📈⚡
**End-to-End Financial Trading Data Pipeline & Medallion Analytics Lakehouse**

TradePulse is a high-throughput, production-grade Quantitative Trading & Portfolio Analytics platform developed as a Term Project for **Big Data (BS Data Science - PUCIT)**.

---

## 🏗️ System Architecture

```
[ Nginx ] ──> [ FastAPI (blue / green) ] ──(writes)──> [ PostgreSQL: OLTP + etl control tables ]
                                                                    │
                              [ cron ] ──> [ python -m pipeline.run (PySpark) ]
                                                                    │
                                                                    ▼
                                         [ Bronze ] ──> [ Silver ] ──> [ Gold ]
                                         (raw)         (cleaned)      (star schema)
                                                  Parquet under LAKE_ROOT
                                                                    │
                                                                    ▼
                                                      [ Streamlit Dashboard ]
```

The system is deployed live in the cloud and does not depend on any one provider; the platform will be chosen later. A laptop with Docker is enough for development.

---

## 🚀 Key Pipeline Stages

| Stage | Technology | Purpose |
|---|---|---|
| **1. API Layer** | FastAPI (Python 3.11) | High-performance REST endpoints for orders, portfolios, and quotes |
| **2. Code Quality** | pytest + flake8 | Comprehensive test coverage & PEP8 style compliance |
| **3. Containerization** | Docker & Docker Compose | Multi-stage production container setup |
| **4. CI/CD & Security** | GitHub Actions + SonarQube | Automated testing & static code vulnerability gate |
| **5. Cloud Deployment** | Docker Compose + Nginx (platform TBD) | Zero-downtime blue-green traffic switching |
| **6. OLTP Storage** | PostgreSQL | Primary transactional data store holding 1M+ trade records |
| **7. Data Lake** | Local folder or MinIO, or the chosen cloud's object storage | Bronze, Silver, and Gold Parquet layers |
| **8. Data Processing** | PySpark | Medallion architecture transformations |
| **9. Orchestration** | cron + PostgreSQL control tables | Metadata-driven runs with dependencies, watermarks and a run log |
| **10. Analytical Model** | Dimensional Model (Star Schema) | `fact_daily_trades` surrounded by `dim_stock`, `dim_date`, and `dim_trader` |
| **11. BI Dashboard** | Streamlit | Executive trading analytics, top stocks, and portfolio performance metrics |

## Local setup

Needs Docker Desktop and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-groups
docker compose up -d --wait
uv run alembic upgrade head
uv run python scripts/seed.py --trades 10000 --seed 42
uv run pytest
```

PostgreSQL listens on `localhost:5433`. Add `--reset` to `seed.py` to replace existing data; once a
data lake exists, clear it at the same time. `scripts/fetch_market_data.py` refreshes the committed prices.

## Running the pipeline

Spark runs in a Linux container. Start the database first (see Local setup), then:

```bash
docker build -f pipeline/Dockerfile -t tradepulse-pipeline .
```

PowerShell:

```powershell
docker run --rm --network trade-pulse_default -v "${PWD}:/app" `
  -e DATABASE_URL=postgresql+psycopg2://tradepulse:tradepulse@db:5432/tradepulse `
  tradepulse-pipeline python -m pipeline.run --layer bronze
```

Inside Docker the database is `db:5432`, not `localhost:5433`. Files appear under `data/lake`.
Rows newer than one minute wait for the next run. Replace `python -m pipeline.run --layer bronze`
with `pytest` to run all tests, including the Spark tests that are skipped on Windows.

## 📄 Documentation
* [Project Initiation Document](docs/project-initiation-document.md)
* [OLTP Schema Design](docs/schema-design.md)
* [Metadata-Driven Pipeline Design](docs/pipeline-control-design.md)

---

## 👥 Authors
* **Bisma Munir** (Roll No: BSDSF23M005) — *Data Engineer & Dashboard Lead*
* **Naimah Rehman** (Roll No: BSDSF23M011) — *Backend Developer & DevOps Lead*

**University:** Punjab University College of Information Technology (PUCIT)  
**Department:** Data Science  
**Course:** Big Data (Fall 2026)
