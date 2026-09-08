import logging
from collections import defaultdict

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.services.landcover_client import (
    _get_dataset,
    _tile_name_for,
    LANDCOVER_CLASSES,
)

logger = logging.getLogger(__name__)

SAMPLE_BATCH_SIZE = 1000


def _get_nearest_facilities_batch(db: Session, fire_ids: list[int]) -> dict:
    query = text(
        """
        SELECT
            f.id AS fire_id,
            i.facility_type,
            i.name,
            ST_Distance(
                f.geometry::geography,
                i.geometry::geography
            ) AS distance_m
        FROM fire_detections f
        LEFT JOIN LATERAL (
            SELECT
                facility_type,
                name,
                geometry
            FROM industrial_facilities
            ORDER BY geometry <-> f.geometry
            LIMIT 1
        ) i ON TRUE
        WHERE f.id IN :fire_ids
        """
    ).bindparams(bindparam("fire_ids", expanding=True))

    rows = db.execute(
        query,
        {"fire_ids": fire_ids},
    ).mappings().all()

    result = {}

    for row in rows:
        result[row["fire_id"]] = {
            "distance_to_facility_m": (
                round(float(row["distance_m"]), 1)
                if row["distance_m"] is not None
                else None
            ),
            "nearest_facility_type": row["facility_type"],
            "nearest_facility_name": row["name"],
        }

    return result


def _get_landcover_batch(
    points: list[tuple[int, float, float]],
) -> dict[int, str | None]:
    """
    points:
        [(fire_id, latitude, longitude), ...]

    Returns:
        {fire_id: land_cover}
    """

    results: dict[int, str | None] = {}

    grouped: dict[str, list[tuple[int, float, float]]] = defaultdict(list)

    for fire_id, latitude, longitude in points:
        tile_name = _tile_name_for(latitude, longitude)
        grouped[tile_name].append(
            (fire_id, latitude, longitude)
        )

    for tile_name, tile_points in grouped.items():
        try:
            dataset = _get_dataset(tile_name)
        except Exception as e:
            logger.warning(
                f"[LANDCOVER] Failed to open tile "
                f"{tile_name}: {e}"
            )

            for fire_id, _, _ in tile_points:
                results[fire_id] = None

            continue

        for start in range(
            0,
            len(tile_points),
            SAMPLE_BATCH_SIZE,
        ):
            chunk = tile_points[
                start:start + SAMPLE_BATCH_SIZE
            ]

            coordinates = [
                (longitude, latitude)
                for _, latitude, longitude in chunk
            ]

            try:
                samples = dataset.sample(coordinates)

                for (
                    fire_id,
                    _,
                    _,
                ), sample in zip(chunk, samples):

                    try:
                        value = int(sample[0])
                        results[fire_id] = LANDCOVER_CLASSES.get(
                            value,
                            "unknown",
                        )
                    except (TypeError, ValueError, IndexError):
                        results[fire_id] = None

            except Exception as e:
                logger.warning(
                    f"[LANDCOVER] Batch sampling failed "
                    f"for tile {tile_name}: {e}"
                )

                for fire_id, _, _ in chunk:
                    results[fire_id] = None

    return results


def generate_features_batch(
    db: Session,
    fires,
) -> list[dict]:

    fire_ids = [fire.id for fire in fires]

    facility_features = _get_nearest_facilities_batch(
        db,
        fire_ids,
    )

    points = [
        (
            fire.id,
            fire.latitude,
            fire.longitude,
        )
        for fire in fires
    ]

    landcover_features = _get_landcover_batch(points)

    features = []

    for fire in fires:

        facility = facility_features.get(
            fire.id,
            {
                "distance_to_facility_m": None,
                "nearest_facility_type": None,
                "nearest_facility_name": None,
            },
        )

        features.append(
            {
                "fire_id": fire.id,
                "distance_to_facility_m": facility[
                    "distance_to_facility_m"
                ],
                "nearest_facility_type": facility[
                    "nearest_facility_type"
                ],
                "nearest_facility_name": facility[
                    "nearest_facility_name"
                ],
                "land_cover": landcover_features.get(
                    fire.id
                ),
            }
        )

    return features