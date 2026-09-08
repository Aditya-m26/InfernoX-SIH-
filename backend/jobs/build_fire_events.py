import logging
import sys
import os
import time

sys.path.append(
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)

from sqlalchemy import text

from app.database.connection import SessionLocal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 5000
DISTANCE_METERS = 1500


def main():
    start_time = time.perf_counter()
    db = SessionLocal()

    try:
        total = db.execute(
            text("""
                SELECT COUNT(*)
                FROM fire_detections f
                LEFT JOIN fire_event_members m
                    ON m.fire_id = f.id
                WHERE m.fire_id IS NULL
            """)
        ).scalar()

        logger.info(
            f"[EVENTS] Processing {total:,} unassigned fires"
        )

        processed = 0
        new_events = 0
        attached = 0
        last_id = 0

        while True:

            fires = db.execute(
                text("""
                    SELECT
                        f.id,
                        f.latitude,
                        f.longitude,
                        f.acquired_at
                    FROM fire_detections f
                    LEFT JOIN fire_event_members m
                        ON m.fire_id = f.id
                    WHERE m.fire_id IS NULL
                      AND f.id > :last_id
                    ORDER BY f.id
                    LIMIT :batch_size
                """),
                {
                    "last_id": last_id,
                    "batch_size": BATCH_SIZE,
                },
            ).mappings().all()

            if not fires:
                break

            for fire in fires:

                point_match = db.execute(
                    text("""
                        SELECT
                            fe.id
                        FROM fire_events fe
                        WHERE ST_DWithin(
                            fe.geometry::geography,
                            ST_SetSRID(
                                ST_MakePoint(
                                    :longitude,
                                    :latitude
                                ),
                                4326
                            )::geography,
                            :distance
                        )
                        AND fe.first_seen <= :acquired_at
                        AND fe.last_seen >=
                            :acquired_at - INTERVAL '24 hours'
                        ORDER BY
                            fe.geometry <-> ST_SetSRID(
                                ST_MakePoint(
                                    :longitude,
                                    :latitude
                                ),
                                4326
                            )
                        LIMIT 1
                    """),
                    {
                        "longitude": fire["longitude"],
                        "latitude": fire["latitude"],
                        "distance": DISTANCE_METERS,
                        "acquired_at": fire["acquired_at"],
                    },
                ).scalar()

                if point_match is not None:

                    event_id = point_match

                    existing_pass = db.execute(
                        text("""
                            SELECT 1
                            FROM fire_event_members m
                            JOIN fire_detections f
                                ON f.id = m.fire_id
                            WHERE m.event_id = :event_id
                              AND f.acquired_at = :acquired_at
                            LIMIT 1
                        """),
                        {
                            "event_id": event_id,
                            "acquired_at": fire["acquired_at"],
                        },
                    ).first()

                    db.execute(
                        text("""
                            INSERT INTO fire_event_members (
                                event_id,
                                fire_id
                            )
                            VALUES (
                                :event_id,
                                :fire_id
                            )
                            ON CONFLICT DO NOTHING
                        """),
                        {
                            "event_id": event_id,
                            "fire_id": fire["id"],
                        },
                    )

                    db.execute(
                        text("""
                            UPDATE fire_events
                            SET
                                last_seen = GREATEST(
                                    last_seen,
                                    :acquired_at
                                ),
                                observation_count =
                                    observation_count + 1,
                                distinct_pass_count =
                                    distinct_pass_count +
                                    CASE
                                        WHEN :is_new_pass
                                        THEN 1
                                        ELSE 0
                                    END
                            WHERE id = :event_id
                        """),
                        {
                            "event_id": event_id,
                            "acquired_at": fire["acquired_at"],
                            "is_new_pass": existing_pass is None,
                        },
                    )

                    attached += 1

                else:

                    result = db.execute(
                        text("""
                            INSERT INTO fire_events (
                                first_seen,
                                last_seen,
                                observation_count,
                                distinct_pass_count,
                                latitude,
                                longitude,
                                geometry
                            )
                            VALUES (
                                :acquired_at,
                                :acquired_at,
                                1,
                                1,
                                :latitude,
                                :longitude,
                                ST_SetSRID(
                                    ST_MakePoint(
                                        :longitude,
                                        :latitude
                                    ),
                                    4326
                                )
                            )
                            RETURNING id
                        """),
                        {
                            "latitude": fire["latitude"],
                            "longitude": fire["longitude"],
                            "acquired_at": fire["acquired_at"],
                        },
                    )

                    event_id = result.scalar_one()

                    db.execute(
                        text("""
                            INSERT INTO fire_event_members (
                                event_id,
                                fire_id
                            )
                            VALUES (
                                :event_id,
                                :fire_id
                            )
                        """),
                        {
                            "event_id": event_id,
                            "fire_id": fire["id"],
                        },
                    )

                    new_events += 1

            db.commit()

            processed += len(fires)
            last_id = fires[-1]["id"]

            elapsed = time.perf_counter() - start_time

            rate = (
                processed / elapsed
                if elapsed > 0
                else 0
            )

            remaining = total - processed

            eta = (
                remaining / rate
                if rate > 0
                else 0
            )

            logger.info(
                f"[EVENTS] "
                f"{processed:,}/{total:,} "
                f"({processed / total * 100:.1f}%) | "
                f"new={new_events:,} | "
                f"attached={attached:,} | "
                f"rate={rate:.1f}/sec | "
                f"ETA={eta / 60:.1f} min"
            )

        elapsed = time.perf_counter() - start_time

        logger.info(
            "[EVENTS] ========================================"
        )
        logger.info("[EVENTS] EVENT BUILD COMPLETE")
        logger.info(f"[EVENTS] Processed: {processed:,}")
        logger.info(f"[EVENTS] New events: {new_events:,}")
        logger.info(f"[EVENTS] Attached: {attached:,}")
        logger.info(
            f"[EVENTS] Time: {elapsed / 60:.2f} minutes"
        )
        logger.info(
            "[EVENTS] ========================================"
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()