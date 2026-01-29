# Dionis

Minimum LO2/LO3 pipeline: scrape species, upload audio to MinIO, store metadata and classification in MongoDB, generate CSV report.

## Prerequisites
- **Docker Desktop**
- **Python 3.10+**

## 1. Start MongoDB and MinIO

From the project root:

```bash
docker-compose -f docker-initial.yml up -d
```

Check both are up:

```bash
docker-compose -f docker-initial.yml ps
```

- MongoDB: `localhost:27017`
- MinIO API: `localhost:9000`, console: `localhost:9001` (login: `minioadmin` / `minioadmin`)

## 2. Python environment

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Optional: copy `.env.example` to `.env` and change `MONGO_URI`, MinIO credentials, or bucket name if needed.

## 3. Run the pipeline

```bash
python pipeline.py --audio-dir ./audio --lat 45.0 --lon 15.0
```

Optional: `--output report.csv` to change the report path.

## Steps

1. **Scrape species** from https://aves.regoch.net into MongoDB (skipped if collection already has data).
2. **Audio**: list files in `--audio-dir`, upload each to MinIO (unique ID), call classifier API, store metadata and classification in MongoDB.
3. **Report**: aggregate species with at least one classification, write CSV.

## Layout

- `docker-initial.yml` – MongoDB + MinIO containers
- `config.py` – settings from `.env`
- `pipeline.py` – single entry point
- `steps/scrape_species.py` – Step 1
- `steps/audio_pipeline.py` – Step 3
- `steps/report.py` – Step 4
