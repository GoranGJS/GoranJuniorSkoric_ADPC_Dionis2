# Step 3: Process audio files in a target directory (local path).
# Per file: upload to MinIO, store file-metadata association in MongoDB (LO2), call classify API, store results (LO3).
# All files in the directory share one position (--lat, --lon).
import logging
import uuid
from pathlib import Path
from typing import Any

import requests
from minio import Minio
from pymongo import MongoClient

from config import (
    MONGO_URI,
    MONGO_DB,
    MINIO_ENDPOINT,
    MINIO_ACCESS_KEY,
    MINIO_SECRET_KEY,
    MINIO_BUCKET,
    MINIO_SECURE,
    SPECIES_COLLECTION,
    AUDIO_FILES_COLLECTION,
    CLASSIFICATIONS_COLLECTION,
)

logger = logging.getLogger(__name__)

# Classifier API and allowed audio extensions
AVES_CLASSIFY_URL = "https://aves.regoch.net/api/classify"
# File types processed
AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".webm", ".aac"}


def get_minio_client() -> Minio:
    # Build MinIO client from config (endpoint, keys).
    return Minio(
        MINIO_ENDPOINT,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=MINIO_SECURE,
    )


def ensure_bucket(client: Minio) -> None:
    # Create bucket if missing
    if not client.bucket_exists(MINIO_BUCKET):
        client.make_bucket(MINIO_BUCKET)
        logger.info("Created MinIO bucket %s", MINIO_BUCKET)


def classify_audio(file_path: Path) -> dict[str, Any]:
    # POST audio to classify API; returns species list or empty on failure.
    try:
        with open(file_path, "rb") as f:
            files = {"file": f}
            response = requests.post(AVES_CLASSIFY_URL, files=files, timeout=60)
        if response.status_code != 200:
            logger.warning("Classify API returned %s for %s", response.status_code, file_path.name)
            return {"species": [], "raw": response.text[:500]}
        data = response.json()
        # API returns {"results": [{"scientific_name": "...", "confidence": 0.98, ...}]}
        species = (
            data.get("results")
            or data.get("species")
            or data.get("predictions")
            or data.get("birds")
            or (data if isinstance(data, list) else [])
        )
        if isinstance(species, list):
            return {"species": species, "raw": data}
        return {"species": [species], "raw": data}
    except requests.RequestException as e:
        logger.warning("Classify API request failed for %s: %s", file_path.name, e)
        return {"species": [], "error": str(e)}
    except Exception as e:
        logger.warning("Classify failed for %s: %s", file_path.name, e)
        return {"species": [], "error": str(e)}


def run_audio_pipeline(
    audio_dir: str | Path,
    lat: float,
    lon: float,
    mongo_client: MongoClient | None = None,
) -> int:
    # List audio in dir, upload to MinIO, store metadata in MongoDB (LO2), classify, store results (LO3). Returns count processed
    audio_path = Path(audio_dir)
    if not audio_path.is_dir():
        logger.error("Audio directory does not exist: %s", audio_dir)
        return 0

    # Mongo: audio_files = file-metadata association (LO2); classifications = bird results (LO3)
    if mongo_client is None:
        mongo_client = MongoClient(MONGO_URI)
    db = mongo_client[MONGO_DB]
    species_coll = db[SPECIES_COLLECTION]
    audio_coll = db[AUDIO_FILES_COLLECTION]
    class_coll = db[CLASSIFICATIONS_COLLECTION]

    # MinIO client and bucket
    minio_client = get_minio_client()
    ensure_bucket(minio_client)

    # Find all audio files in the target directory
    files = [
        p
        for p in audio_path.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    ]
    if not files:
        logger.info("No audio files found in %s", audio_dir)
        return 0

    location = {"lat": lat, "lon": lon}
    processed = 0

    for file_path in files:
        file_id = str(uuid.uuid4())  # unique id for later lookup
        object_name = f"{file_id}_{file_path.name}"  # unique name in MinIO bucket

        # Upload to MinIO (unique ID per file)
        try:
            minio_client.fput_object(
                MINIO_BUCKET,
                object_name,
                str(file_path),
                content_type="application/octet-stream",
            )
        except Exception as e:
            logger.warning("MinIO upload failed for %s: %s", file_path.name, e)
            continue

        # Store file metadata in MongoDB location, filename, so file can be found in MinIO
        audio_coll.insert_one({
            "file_id": file_id,
            "object_name": object_name,
            "filename": file_path.name,
            "location": location,
        })

        # Send file to classify API and get back list of birds + confidence
        classification = classify_audio(file_path)
        species_list = classification.get("species") or []

        # Save each detected bird to MongoDB (for the report CSV)
        for item in species_list:
            if isinstance(item, dict):
                name = item.get("scientific_name") or item.get("name") or item.get("species") or item.get("label") or ""
                common_name = item.get("common_name") or ""
                confidence = item.get("confidence") or item.get("score") or 0.0
            else:
                name = str(item)
                common_name = ""
                confidence = 0.0
            if not name:
                continue
            # Link to species backbone (species_id from backbone when available)
            species_doc = species_coll.find_one(
                {"$or": [{"name": name}, {"scientific_name": name}, {"canonical_name": name}]}
            )
            class_coll.insert_one({
                "file_id": file_id,
                "species_name": name,
                "common_name": common_name,
                "species_id": species_doc["species_id"] if species_doc else None,
                "confidence": float(confidence),
                "location": location,
            })

        processed += 1
        logger.info("Processed %s -> %s", file_path.name, file_id)

    logger.info("Processed %d audio files", processed)
    return processed


# Run when executed directly
if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio-dir", default="./audio", help="Directory with audio files")
    parser.add_argument("--lat", type=float, default=45.0)
    parser.add_argument("--lon", type=float, default=15.0)
    args = parser.parse_args()
    run_audio_pipeline(args.audio_dir, args.lat, args.lon)
