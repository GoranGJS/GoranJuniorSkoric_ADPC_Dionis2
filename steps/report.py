# Step 4: CSV report of species with at least one classification. Reads from classifications collection.
import csv
import logging
from pathlib import Path
from typing import Any

from pymongo import MongoClient

from config import (
    MONGO_URI,
    MONGO_DB,
    SPECIES_COLLECTION,
    CLASSIFICATIONS_COLLECTION,
)

logger = logging.getLogger(__name__)


def _clean_name(s: Any) -> str:
    # Turn value into clean string (no None, no extra spaces).
    if s is None:
        return ""
    t = str(s).strip()
    return t if t else ""


def _clean_float(v: Any) -> float:
    # Turn value into float; return 0.0 if invalid.
    if v is None:
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def run_report(
    output_path: str | Path,
    mongo_client: MongoClient | None = None,
) -> str:
    # Aggregate species with at least one classification from MongoDB, write CSV. Returns output path.
    if mongo_client is None:
        mongo_client = MongoClient(MONGO_URI)
    db = mongo_client[MONGO_DB]
    species_coll = db[SPECIES_COLLECTION]
    class_coll = db[CLASSIFICATIONS_COLLECTION]

    # Aggregate by species_name (data from classify API: scientific_name, common_name, confidence)
    pipeline = [
        {"$group": {
            "_id": "$species_name",
            "common_name": {"$first": "$common_name"},
            "species_id": {"$first": "$species_id"},
            "count": {"$sum": 1},
            "confidences": {"$push": "$confidence"},
            "locations": {"$push": "$location"},
        }},
        {"$match": {"_id": {"$nin": [None, ""]}}},  # skip empty names
    ]
    cursor = class_coll.aggregate(pipeline)
    rows = []
    for doc in cursor:
        # Build one row per species for the CSV
        name = _clean_name(doc["_id"])
        if not name:
            continue
        count = doc.get("count", 0)
        confidences = doc.get("confidences") or []
        locations = doc.get("locations") or []
        avg_confidence = sum(_clean_float(c) for c in confidences) / len(confidences) if confidences else 0.0
        rows.append({
            "scientific_name": name,
            "common_name": _clean_name(doc.get("common_name")),
            "species_id": doc.get("species_id"),
            "classified_sightings_count": count,
            "avg_confidence": round(avg_confidence, 4),
            "num_locations": len(locations),
        })

    fieldnames = ["scientific_name", "common_name", "species_id", "classified_sightings_count", "avg_confidence", "num_locations"]

    # If no classifications, write header only
    if not rows:
        logger.info("No classification data; writing empty report.")
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
        return str(out)

    # Sort by classified_sightings_count descending
    rows.sort(key=lambda r: r["classified_sightings_count"], reverse=True)

    # Write CSV (data from classify API)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    logger.info("Wrote report to %s (%d rows)", out, len(rows))
    return str(out)


# Run when executed directly
if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", "-o", default="./report.csv", help="Output CSV path")
    args = parser.parse_args()
    run_report(args.output)
