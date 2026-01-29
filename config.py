#Load settings from environment (.env or os.environ).
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root 
load_dotenv(Path(__file__).resolve().parent / ".env")

# MongoDB: connection string and database name (used in pipeline and steps)
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "dionis")

# MinIO: endpoint, credentials, bucket (used in audio_pipeline for uploads)
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "audio")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() in ("1", "true", "yes")

# MongoDB collection names (used in Steps)
SPECIES_COLLECTION = "species"
AUDIO_FILES_COLLECTION = "audio_files"
CLASSIFICATIONS_COLLECTION = "classifications"
