import csv
import logging

logger = logging.getLogger(__name__)


def parse_flare_csv(filepath: str, survey_year: int, country_iso: str = "IND") -> list[dict]:
    """
    Parses a VIIRS Nightfire flare survey CSV, filtered to one country.
    Set country_iso=None to keep all countries (not recommended - files are large).
    """
    results = []
    skipped = 0

    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if country_iso and row.get("cntry_iso") != country_iso:
                continue
            try:
                results.append({
                    "catalog_id": row["catalog_id"],
                    "country_iso": row["cntry_iso"],
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "avg_temp_k": float(row["avg_temp"]) if row.get("avg_temp") else None,
                    "flare_type": row.get("flr_type"),
                    "survey_year": survey_year,
                })
            except (ValueError, KeyError) as e:
                skipped += 1
                logger.warning(f"[FLARE PARSER] Skipping bad row: {e}")

    logger.info(f"[FLARE PARSER] Parsed {len(results)} flare sites for {country_iso}, skipped {skipped}")
    return results