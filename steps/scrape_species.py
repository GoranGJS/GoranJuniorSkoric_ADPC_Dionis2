# Step 1: Scrape bird species (Aves) into MongoDB as backbone.
# Data from aves.regoch.net (mock site using GBIF). Same data fetched via GBIF API (Aves = classKey 212).
# Step skipped if collection already has real scraped data (LO3: avoid duplicates).
import logging
from typing import Any

import requests
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

from config import MONGO_URI, MONGO_DB, SPECIES_COLLECTION

logger = logging.getLogger(__name__)

# --- GBIF API configuration ---
# Aves (birds) = classKey 212 in GBIF taxonomy
GBIF_AVES_CLASS_KEY = 212
GBIF_SPECIES_SEARCH_URL = "https://api.gbif.org/v1/species/search"
# Number of results per API request (pagination)
PAGE_SIZE = 1000
# GBIF API returns 404 for offset >= 10000; cap there.
MAX_SPECIES = 10000


def _doc_from_gbif(item: dict[str, Any]) -> dict[str, Any]:
    # Map one GBIF API result to backbone document. Normalize field names, strip whitespace.
    key = item.get("key")
    scientific_name = (item.get("scientificName") or "").strip()
    canonical_name = (item.get("canonicalName") or "").strip()
    # Prefer canonical name for lookups; fall back to scientific or key
    name = canonical_name or scientific_name
    if not name:
        name = scientific_name or str(key)
    return {
        "species_id": str(key) if key is not None else "",
        "scientific_name": scientific_name,
        "canonical_name": canonical_name,
        "name": name,
        "rank": (item.get("rank") or "").strip(),
        "family": (item.get("family") or "").strip(),
        "order": (item.get("order") or "").strip(),
        "genus": (item.get("genus") or "").strip(),
        "class": (item.get("class") or "").strip(),
    }


def fetch_species_from_gbif() -> list[dict[str, Any]]:
    # Fetch Aves species from GBIF API (same source as aves.regoch.net). Paginated, returns backbone docs.
    species_list: list[dict[str, Any]] = []
    offset = 0

    while len(species_list) < MAX_SPECIES:
        # Query: only species rank under Aves (212), accepted names only (no synonyms)
        params = {
            "highertaxon_key": GBIF_AVES_CLASS_KEY,
            "rank": "SPECIES",
            "limit": PAGE_SIZE,
            "offset": offset,
            "status": "ACCEPTED",  # Avoid duplicate entries from synonym names
        }
        resp = requests.get(GBIF_SPECIES_SEARCH_URL, params=params, timeout=60)
        resp.raise_for_status()
        data = resp.json()

        results = data.get("results") or []
        end_of_records = data.get("endOfRecords", True)
        count = data.get("count", 0)

        for item in results:
            # Double-check: only store accepted names (API may still return some synonyms)
            if item.get("taxonomicStatus") != "ACCEPTED":
                continue
            doc = _doc_from_gbif(item)
            if doc["species_id"] and doc["name"]:
                species_list.append(doc)

        # Stop when no more pages or API limit reached.
        if not results or end_of_records:
            break
        offset += PAGE_SIZE
        if offset >= count:
            break
        logger.info("Fetched %d Aves species so far...", len(species_list))

    return species_list


def run_scrape_species(client: MongoClient | None = None) -> int:
    # Scrape bird species (GBIF Aves) into MongoDB as backbone (LO3). Skips if real data already present. Returns count inserted.
    if client is None:
        client = MongoClient(MONGO_URI)
    db = client[MONGO_DB]
    coll = db[SPECIES_COLLECTION]

    # LO3: skip when collection already has real data (avoid re-scraping and duplicates).
    # Ignore placeholder/Unknown entries so we can replace them with real data
    if coll.count_documents({"species_id": {"$ne": "placeholder"}}) > 0:
        logger.info("Species collection already has scraped data; skipping scrape.")
        return 0

    # Clear any placeholder rows (e.g. "Unknown") so we can insert real backbone
    deleted = coll.delete_many({"species_id": "placeholder"}).deleted_count
    if deleted:
        logger.info("Removed %d placeholder species.", deleted)

    # Fetch up to MAX_SPECIES Aves species from GBIF (paginated)
    logger.info("Fetching Aves species from GBIF API (same data as aves.regoch.net)...")
    species_list = fetch_species_from_gbif()
    if not species_list:
        logger.warning("No species fetched from GBIF; collection left empty.")
        return 0

    # Dedupe by species_id (API can return duplicates across page boundaries)
    seen_ids: set[str] = set()
    unique: list[dict[str, Any]] = []
    for s in species_list:
        if s["species_id"] not in seen_ids:
            seen_ids.add(s["species_id"])
            unique.append(s)
    species_list = unique

    # Indexes: unique species_id (no duplicate entries), non-unique for lookups by name
    coll.create_index("species_id", unique=True)
    coll.create_index("scientific_name", unique=False)
    coll.create_index("name", unique=False)

    try:
        # ordered=False so one duplicate does not abort the whole insert
        result = coll.insert_many(species_list, ordered=False)
        logger.info(
            "Inserted %d species into %s.%s (backbone from GBIF Aves data).",
            len(result.inserted_ids),
            MONGO_DB,
            SPECIES_COLLECTION,
        )
        return len(result.inserted_ids)
    except BulkWriteError as e:
        # Some keys may already exist; count how many were actually inserted
        inserted = e.details.get("nInserted", 0)
        logger.info("Inserted %d species (some duplicates skipped).", inserted)
        return inserted


# Allow running this step standalone: python -m steps.scrape_species
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_scrape_species()
