# Dionis pipeline: Step 1 (scrape) -> Step 3 (audio + MinIO + classify) -> Step 4 (CSV report). Entry point: --audio-dir, --lat, --lon, --output.

import argparse
import logging
import sys

from pymongo import MongoClient

from config import MONGO_URI
from steps.scrape_species import run_scrape_species
from steps.audio_pipeline import run_audio_pipeline
from steps.report import run_report


def main() -> int:
    # Logging at INFO level to see what each step is doing
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Command-line options
    parser = argparse.ArgumentParser(description="Dionis bird sightings pipeline")
    parser.add_argument("--audio-dir", default="./audio", help="Directory with audio files")
    parser.add_argument("--lat", type=float, default=45.0, help="Latitude for audio location")
    parser.add_argument("--lon", type=float, default=15.0, help="Longitude for audio location")
    parser.add_argument("--output", "-o", default="./report.csv", help="Output CSV path")
    args = parser.parse_args()

    client = MongoClient(MONGO_URI)

    # Step 1: scrape species from aves.regoch.net into MongoDB

    run_scrape_species(client)

    # Step 3: send each audio clip in --audio-dir to https://aves.regoch.net/api/classify; upload to MinIO; store API results
    run_audio_pipeline(args.audio_dir, args.lat, args.lon, mongo_client=client)

    # Step 4: put the returned data (scientific_name, common_name, confidence, count) into the CSV
    run_report(args.output, mongo_client=client)
    return 0


# Run when executed, not when imported
if __name__ == "__main__":
    sys.exit(main())
