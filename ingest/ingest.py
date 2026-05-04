"""Nightly ingest orchestrator.

Implements Figure 2 (the activity diagram) end to end:

  1. Pull the 8 borough XML feeds from the FSA.
  2. Parse establishments.
  3. Upsert business_type, address, establishment.
  4. Append a real inspection row when the FSA RatingDate is new.
  5. On first sight of an establishment, backfill 3 to 5 synthetic priors
     so the trajectory analytics in the dashboard have history to work
     with on day one. Synthetic rows are flagged with
     source_extract_date = '1900-01-01'.
  6. Recompute risk_score for every live, non-exempt establishment.

All bulk DB writes use either UNNEST-driven single-statement INSERTs or
psycopg's executemany. No per-row round trips.

Entry point: `python -m ingest.ingest` or `python ingest/ingest.py`.
"""

from __future__ import annotations

import logging
import os
import random
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Optional

import httpx
import psycopg
from dotenv import load_dotenv

from ingest.fsa_client import (
    EstablishmentRecord,
    USER_AGENT,
    HTTP_TIMEOUT_SECONDS,
    fetch_and_parse,
)
from ingest.risk_engine import (
    compute_risk_score,
    is_exempt_rating,
)
from ingest.synth import (
    SYNTHETIC_MARKER_DATE,
    NUMERIC_RATINGS,
    SyntheticInspection,
    synthesise_priors,
)

logger = logging.getLogger("ingest")

# Greater London bounding box (matches the CHECK in db/schema.sql). Any
# coordinate outside this is dropped to NULL rather than exploding the
# transaction with a constraint violation.
LON_LAT_MIN = Decimal("51.25")
LON_LAT_MAX = Decimal("51.70")
LON_LNG_MIN = Decimal("-0.55")
LON_LNG_MAX = Decimal("0.35")


# Lightweight risk_class heuristic, applied only on first INSERT of a
# new business_type. Subsequent ingest runs preserve any LEHC-curated
# risk_class set by hand in the database (the ON CONFLICT clause does
# not overwrite it). Keys are lower-cased substrings tested against the
# FSA business type name.
RISK_CLASS_HEURISTIC: list[tuple[str, int]] = [
    ("hospital", 5),
    ("childcare", 5),
    ("caring", 5),
    ("school", 5),
    ("college", 5),
    ("university", 5),
    ("nursery", 5),
    ("mobile", 4),
    ("takeaway", 4),
    ("sandwich", 4),
    ("restaurant", 3),
    ("cafe", 3),
    ("canteen", 3),
    ("pub", 3),
    ("bar", 3),
    ("nightclub", 3),
    ("manufacturer", 4),
    ("packer", 4),
    ("supermarket", 2),
    ("hypermarket", 2),
    ("hotel", 2),
    ("guest house", 2),
    ("bed & breakfast", 2),
    ("retailer", 2),
    ("importer", 1),
    ("exporter", 1),
    ("distributor", 1),
    ("farmer", 1),
    ("grower", 1),
]


def _heuristic_risk_class(type_name: str) -> int:
    name_lower = (type_name or "").lower()
    for needle, klass in RISK_CLASS_HEURISTIC:
        if needle in name_lower:
            return klass
    return 3


def _clamp_london(
    lat: Optional[Decimal], lng: Optional[Decimal]
) -> tuple[Optional[Decimal], Optional[Decimal]]:
    """Drop coordinates outside the Greater London bounding box to NULL.

    Saves the whole transaction from a single dirty geocode and matches
    the defensive CHECK constraint on the address table.
    """
    if lat is None or lng is None:
        return None, None
    if LON_LAT_MIN <= lat <= LON_LAT_MAX and LON_LNG_MIN <= lng <= LON_LNG_MAX:
        return lat, lng
    logger.debug("Dropping out-of-London coords (%s, %s) to NULL", lat, lng)
    return None, None


@dataclass(frozen=True)
class IngestStats:
    """End-of-run summary, returned by run() so the caller can log or assert."""
    authorities_polled: int
    records_parsed: int
    establishments_inserted: int
    establishments_updated: int
    inspections_inserted: int
    synthetic_priors_inserted: int
    risk_scores_upserted: int


# --------------------------------------------------------------------------
# Lookup helpers
# --------------------------------------------------------------------------

def load_authority_map(cur: psycopg.Cursor) -> dict[str, int]:
    """Return {fsa_authority_code: authority_id} for the seeded boroughs."""
    cur.execute("SELECT fsa_authority_code, authority_id FROM local_authority")
    return {code: aid for code, aid in cur.fetchall()}


def upsert_business_types(
    cur: psycopg.Cursor,
    records: Iterable[EstablishmentRecord],
) -> dict[int, int]:
    """Insert any new business_types, then return {fsa_type_id: business_type_id}."""
    seen: dict[int, str] = {}
    for r in records:
        if r.fsa_business_type_id not in seen:
            seen[r.fsa_business_type_id] = r.business_type_name

    if not seen:
        return {}

    fsa_ids = list(seen.keys())
    type_names = [seen[i] for i in fsa_ids]
    risk_classes = [_heuristic_risk_class(seen[i]) for i in fsa_ids]

    cur.execute(
        """
        INSERT INTO business_type (fsa_type_id, type_name, risk_class)
        SELECT * FROM unnest(%s::smallint[], %s::text[], %s::smallint[])
        ON CONFLICT (fsa_type_id) DO UPDATE SET type_name = EXCLUDED.type_name
        """,
        (fsa_ids, type_names, risk_classes),
    )

    cur.execute(
        "SELECT fsa_type_id, business_type_id FROM business_type WHERE fsa_type_id = ANY(%s)",
        (fsa_ids,),
    )
    return {fsa_id: bt_id for fsa_id, bt_id in cur.fetchall()}


def load_existing_establishments(
    cur: psycopg.Cursor, fhrs_ids: list[int]
) -> dict[int, tuple[int, int]]:
    """Return {fhrs_id: (establishment_id, address_id)} for known venues."""
    if not fhrs_ids:
        return {}
    cur.execute(
        "SELECT fhrs_id, establishment_id, address_id FROM establishment "
        "WHERE fhrs_id = ANY(%s)",
        (fhrs_ids,),
    )
    return {fhrs_id: (eid, aid) for fhrs_id, eid, aid in cur.fetchall()}


# --------------------------------------------------------------------------
# Bulk write phases
# --------------------------------------------------------------------------

def insert_new_establishments(
    cur: psycopg.Cursor,
    new_records: list[EstablishmentRecord],
    authority_map: dict[str, int],
    type_map: dict[int, int],
) -> dict[int, int]:
    """Bulk-insert addresses and establishments. Returns {fhrs_id: establishment_id}."""
    if not new_records:
        return {}

    line_1s, line_2s, postcodes, lats, lngs = [], [], [], [], []
    for r in new_records:
        lat, lng = _clamp_london(r.latitude, r.longitude)
        line_1s.append(r.address_line_1)
        line_2s.append(r.address_line_2)
        postcodes.append(r.postcode)
        lats.append(lat)
        lngs.append(lng)

    cur.execute(
        """
        INSERT INTO address (line_1, line_2, postcode, latitude, longitude)
        SELECT * FROM unnest(
            %s::text[], %s::text[], %s::text[], %s::numeric[], %s::numeric[]
        )
        RETURNING address_id
        """,
        (line_1s, line_2s, postcodes, lats, lngs),
    )
    address_ids = [row[0] for row in cur.fetchall()]
    if len(address_ids) != len(new_records):
        raise RuntimeError(
            f"Address insert mismatch: got {len(address_ids)} ids for "
            f"{len(new_records)} records."
        )

    fhrs_ids = [r.fhrs_id for r in new_records]
    business_names = [r.business_name for r in new_records]
    authority_ids = [authority_map.get(r.fsa_authority_code) for r in new_records]
    type_ids = [type_map.get(r.fsa_business_type_id) for r in new_records]
    is_exempts = [is_exempt_rating(r.rating_value) for r in new_records]

    if any(a is None for a in authority_ids):
        unknown = sorted({
            r.fsa_authority_code
            for r, a in zip(new_records, authority_ids) if a is None
        })
        raise RuntimeError(
            f"Unknown FSA authority codes in feed: {unknown}. "
            "Update the seed data in db/schema.sql."
        )
    if any(t is None for t in type_ids):
        raise RuntimeError("type_map missing entries; upsert step did not seed them.")

    cur.execute(
        """
        INSERT INTO establishment (
            fhrs_id, business_name, authority_id, business_type_id,
            address_id, is_exempt
        )
        SELECT * FROM unnest(
            %s::bigint[], %s::text[], %s::smallint[], %s::smallint[],
            %s::bigint[], %s::boolean[]
        )
        RETURNING fhrs_id, establishment_id
        """,
        (fhrs_ids, business_names, authority_ids, type_ids, address_ids, is_exempts),
    )
    return {fhrs_id: eid for fhrs_id, eid in cur.fetchall()}


def update_existing_establishments(
    cur: psycopg.Cursor,
    existing_records: list[tuple[EstablishmentRecord, int, int]],
    authority_map: dict[str, int],
    type_map: dict[int, int],
) -> None:
    """Refresh address and establishment metadata for venues we already track."""
    if not existing_records:
        return

    addr_ids, line_1s, line_2s, postcodes, lats, lngs = [], [], [], [], [], []
    est_ids, business_names, authority_ids, type_ids, is_exempts = [], [], [], [], []
    for r, eid, aid in existing_records:
        lat, lng = _clamp_london(r.latitude, r.longitude)
        addr_ids.append(aid)
        line_1s.append(r.address_line_1)
        line_2s.append(r.address_line_2)
        postcodes.append(r.postcode)
        lats.append(lat)
        lngs.append(lng)
        est_ids.append(eid)
        business_names.append(r.business_name)
        authority_ids.append(authority_map.get(r.fsa_authority_code))
        type_ids.append(type_map.get(r.fsa_business_type_id))
        is_exempts.append(is_exempt_rating(r.rating_value))

    cur.execute(
        """
        UPDATE address SET
            line_1    = u.line_1,
            line_2    = u.line_2,
            postcode  = u.postcode,
            latitude  = u.latitude,
            longitude = u.longitude
        FROM unnest(
            %s::bigint[], %s::text[], %s::text[], %s::text[],
            %s::numeric[], %s::numeric[]
        ) AS u(address_id, line_1, line_2, postcode, latitude, longitude)
        WHERE address.address_id = u.address_id
        """,
        (addr_ids, line_1s, line_2s, postcodes, lats, lngs),
    )

    cur.execute(
        """
        UPDATE establishment SET
            business_name    = u.business_name,
            authority_id     = u.authority_id,
            business_type_id = u.business_type_id,
            is_exempt        = u.is_exempt,
            last_ingested_at = NOW()
        FROM unnest(
            %s::bigint[], %s::text[], %s::smallint[], %s::smallint[], %s::boolean[]
        ) AS u(establishment_id, business_name, authority_id, business_type_id, is_exempt)
        WHERE establishment.establishment_id = u.establishment_id
        """,
        (est_ids, business_names, authority_ids, type_ids, is_exempts),
    )


def insert_real_inspections(
    cur: psycopg.Cursor,
    records: list[EstablishmentRecord],
    fhrs_to_eid: dict[int, int],
    extract_date: date,
) -> int:
    """Append today's snapshot of each establishment's latest inspection.

    The UNIQUE (establishment_id, inspection_date) constraint plus
    ON CONFLICT DO NOTHING gives us idempotence: re-running on the same
    day or re-ingesting an unchanged feed inserts zero new rows.
    """
    rows = [
        (
            fhrs_to_eid[r.fhrs_id],
            r.rating_date,
            r.rating_value,
            r.hygiene_score,
            r.structural_score,
            r.confidence_in_management,
            extract_date,
        )
        for r in records
        if r.rating_date is not None and r.fhrs_id in fhrs_to_eid
    ]
    if not rows:
        return 0
    before = cur.rowcount
    cur.executemany(
        """
        INSERT INTO inspection (
            establishment_id, inspection_date, rating_value,
            hygiene_score, structural_score, confidence_in_management,
            source_extract_date
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (establishment_id, inspection_date) DO NOTHING
        """,
        rows,
    )
    # psycopg3's executemany sums affected rows; ON CONFLICT DO NOTHING
    # reports 0 for skipped rows, so this counts only true inserts.
    return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0


def insert_synthetic_priors(
    cur: psycopg.Cursor,
    new_records: list[EstablishmentRecord],
    fhrs_to_eid: dict[int, int],
    rng: random.Random,
) -> int:
    """For each newly-inserted establishment with a numeric rating,
    generate 3 to 5 prior inspections and bulk-insert them with the
    SYNTHETIC_MARKER_DATE flag on source_extract_date.
    """
    rows: list[tuple] = []
    for r in new_records:
        if r.rating_value not in NUMERIC_RATINGS or r.rating_date is None:
            continue
        eid = fhrs_to_eid.get(r.fhrs_id)
        if eid is None:
            continue
        priors: list[SyntheticInspection] = synthesise_priors(
            current_rating=r.rating_value,
            current_inspection_date=r.rating_date,
            rng=rng,
        )
        for p in priors:
            rows.append((
                eid,
                p.inspection_date,
                p.rating_value,
                p.hygiene_score,
                p.structural_score,
                p.confidence_in_management,
                p.source_extract_date,
            ))
    if not rows:
        return 0
    cur.executemany(
        """
        INSERT INTO inspection (
            establishment_id, inspection_date, rating_value,
            hygiene_score, structural_score, confidence_in_management,
            source_extract_date
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (establishment_id, inspection_date) DO NOTHING
        """,
        rows,
    )
    return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0


# --------------------------------------------------------------------------
# Risk-score recompute
# --------------------------------------------------------------------------

def recompute_risk_scores(
    cur: psycopg.Cursor,
    today: date,
) -> int:
    """Pull (top-2 inspections, risk_class) per live establishment and
    upsert risk_score in one bulk write. Establishments that are
    is_exempt or have zero inspections on file are skipped (no row in
    risk_score, which means they do not appear on the worklist).
    """
    cur.execute(
        """
        WITH ranked AS (
            SELECT
                establishment_id,
                rating_value,
                inspection_date,
                ROW_NUMBER() OVER (
                    PARTITION BY establishment_id
                    ORDER BY inspection_date DESC
                ) AS rn
            FROM inspection
        )
        SELECT
            e.establishment_id,
            bt.risk_class,
            r.rating_value,
            r.inspection_date,
            r.rn
        FROM establishment e
        JOIN business_type bt ON bt.business_type_id = e.business_type_id
        LEFT JOIN ranked r
               ON r.establishment_id = e.establishment_id
              AND r.rn <= 2
        WHERE e.is_exempt = FALSE
        ORDER BY e.establishment_id, r.rn
        """
    )
    grouped: dict[int, dict] = defaultdict(lambda: {
        "risk_class": 3,
        "current_rating": None,
        "current_date": None,
        "prior_rating": None,
    })
    for eid, risk_class, rating_value, inspection_date, rn in cur.fetchall():
        bucket = grouped[eid]
        bucket["risk_class"] = risk_class
        if rn == 1:
            bucket["current_rating"] = rating_value
            bucket["current_date"] = inspection_date
        elif rn == 2:
            bucket["prior_rating"] = rating_value

    score_rows = []
    for eid, info in grouped.items():
        if info["current_rating"] is None:
            # No inspection on file: leave as Unscored (no risk_score row).
            continue
        rs = compute_risk_score(
            current_rating=info["current_rating"],
            prior_rating=info["prior_rating"],
            last_inspection_date=info["current_date"],
            risk_class=info["risk_class"],
            today=today,
        )
        score_rows.append((
            eid,
            rs.composite_score,
            rs.rating_component,
            rs.recency_component,
            rs.trajectory_delta,
            rs.type_risk_weight,
        ))

    if not score_rows:
        return 0

    cur.executemany(
        """
        INSERT INTO risk_score (
            establishment_id, composite_score, rating_component,
            recency_component, trajectory_delta, type_risk_weight
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (establishment_id) DO UPDATE SET
            composite_score   = EXCLUDED.composite_score,
            rating_component  = EXCLUDED.rating_component,
            recency_component = EXCLUDED.recency_component,
            trajectory_delta  = EXCLUDED.trajectory_delta,
            type_risk_weight  = EXCLUDED.type_risk_weight,
            computed_at       = NOW()
        """,
        score_rows,
    )
    return len(score_rows)


# --------------------------------------------------------------------------
# Top-level run()
# --------------------------------------------------------------------------

def run(
    db_url: str,
    today: Optional[date] = None,
    rng_seed: Optional[int] = None,
) -> IngestStats:
    """End to end nightly job. Returns counts so the caller can log them."""
    if today is None:
        today = date.today()
    rng = random.Random(rng_seed)

    with httpx.Client(
        timeout=HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "application/xml"},
    ) as http_client, psycopg.connect(db_url) as conn:

        with conn.cursor() as cur:
            authority_map = load_authority_map(cur)

        if not authority_map:
            raise RuntimeError(
                "local_authority table is empty. Run db/schema.sql to seed it."
            )

        logger.info("Loaded %d authorities from DB", len(authority_map))

        records = list(fetch_and_parse(authority_map.keys(), client=http_client))
        logger.info("Parsed %d establishment records across all boroughs", len(records))

        with conn.cursor() as cur:
            type_map = upsert_business_types(cur, records)
            logger.info("Business types in scope after upsert: %d", len(type_map))

            existing = load_existing_establishments(
                cur, [r.fhrs_id for r in records]
            )

            new_records = [r for r in records if r.fhrs_id not in existing]
            existing_records = [
                (r, *existing[r.fhrs_id]) for r in records if r.fhrs_id in existing
            ]
            logger.info(
                "Establishments: %d new, %d existing",
                len(new_records), len(existing_records),
            )

            new_fhrs_to_eid = insert_new_establishments(
                cur, new_records, authority_map, type_map
            )
            update_existing_establishments(
                cur, existing_records, authority_map, type_map
            )

            fhrs_to_eid: dict[int, int] = {}
            fhrs_to_eid.update(new_fhrs_to_eid)
            for fhrs_id, (eid, _aid) in existing.items():
                fhrs_to_eid[fhrs_id] = eid

            inspections_inserted = insert_real_inspections(
                cur, records, fhrs_to_eid, today
            )
            logger.info("Real inspections inserted: %d", inspections_inserted)

            synthetic_inserted = insert_synthetic_priors(
                cur, new_records, fhrs_to_eid, rng
            )
            logger.info("Synthetic prior inspections inserted: %d", synthetic_inserted)

            risk_upserted = recompute_risk_scores(cur, today)
            logger.info("Risk scores upserted: %d", risk_upserted)

        conn.commit()

    return IngestStats(
        authorities_polled=len(authority_map),
        records_parsed=len(records),
        establishments_inserted=len(new_records),
        establishments_updated=len(existing_records),
        inspections_inserted=inspections_inserted,
        synthetic_priors_inserted=synthetic_inserted,
        risk_scores_upserted=risk_upserted,
    )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )

    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root / ".env")
    load_dotenv(repo_root / ".env.local", override=True)

    db_url = os.environ.get("SUPABASE_DB_URL")
    if not db_url:
        logger.error(
            "SUPABASE_DB_URL not set. Copy .env.example to .env and fill it in."
        )
        return 2

    stats = run(db_url=db_url)
    logger.info("Run complete: %s", stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
