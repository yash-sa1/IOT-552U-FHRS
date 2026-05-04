"""FSA Open Data XML feed client.

Pulls the per-authority XML feed from the FSA endpoint pattern
documented in CONTEXT.md Section 5 and parses each EstablishmentDetail
element into an EstablishmentRecord. The parser is tolerant of missing
or malformed sub-elements (the FSA feed has a long tail of optional
fields and the wrong shape will crash the whole nightly job otherwise).
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Iterable, Iterator, Optional

import httpx

logger = logging.getLogger(__name__)

# Authorities API endpoint pattern (CONTEXT.md Section 5).
FSA_FEED_URL = (
    "https://ratings.food.gov.uk/api/open-data-files/"
    "FHRS{authority_code}en-GB.xml"
)

HTTP_TIMEOUT_SECONDS = 120.0
USER_AGENT = "LEHC-FHRS-Ingest/1.0 (Queen Mary University of London project)"

VALID_RATING_VALUES = {
    "0", "1", "2", "3", "4", "5",
    "Exempt", "AwaitingInspection", "AwaitingPublication",
}


@dataclass(frozen=True)
class EstablishmentRecord:
    """One parsed EstablishmentDetail row from the FSA feed."""
    fhrs_id: int
    business_name: str
    fsa_authority_code: str
    fsa_business_type_id: int
    business_type_name: str
    rating_value: str
    rating_date: Optional[date]
    hygiene_score: Optional[int]
    structural_score: Optional[int]
    confidence_in_management: Optional[int]
    scheme_type: str
    address_line_1: Optional[str]
    address_line_2: Optional[str]
    postcode: Optional[str]
    latitude: Optional[Decimal]
    longitude: Optional[Decimal]


def _text(element: Optional[ET.Element], tag: str) -> Optional[str]:
    if element is None:
        return None
    child = element.find(tag)
    if child is None or child.text is None:
        return None
    text = child.text.strip()
    return text or None


def _truncate(value: Optional[str], max_len: int) -> Optional[str]:
    """Hard-cap a string to the schema's column width.

    The FSA feed occasionally publishes line_1 / line_2 longer than
    VARCHAR(120) and postcode strings longer than VARCHAR(10) (free-text
    "address line in the postcode column" mistakes). Truncating in the
    parser keeps the bulk INSERT path simple and the dirty data out of
    the database.
    """
    if value is None:
        return None
    return value[:max_len] if len(value) > max_len else value


def _to_int(raw: Optional[str]) -> Optional[int]:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _to_decimal(raw: Optional[str]) -> Optional[Decimal]:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def _to_date(raw: Optional[str]) -> Optional[date]:
    """Parse FSA RatingDate which is typically YYYY-MM-DD or ISO datetime."""
    if not raw:
        return None
    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        logger.debug("Unparseable date value %r", raw)
        return None


def fetch_authority_xml(
    authority_code: str,
    client: Optional[httpx.Client] = None,
) -> bytes:
    """Download the raw XML payload for one authority. Caller-owned client
    is reused if supplied so a single ingest run hits the FSA host with
    keep-alive rather than re-establishing TLS for every authority.
    """
    url = FSA_FEED_URL.format(authority_code=authority_code)
    logger.info("Fetching FSA feed for authority %s from %s", authority_code, url)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/xml"}
    if client is None:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, headers=headers) as c:
            response = c.get(url)
    else:
        response = client.get(url, headers=headers)
    response.raise_for_status()
    return response.content


def parse_establishments(xml_bytes: bytes) -> Iterator[EstablishmentRecord]:
    """Yield one EstablishmentRecord per EstablishmentDetail element.

    Skips rows with no FHRSID (FSA occasionally publishes empty stubs)
    and rows whose RatingValue is outside the documented enum.
    """
    root = ET.fromstring(xml_bytes)
    for detail in root.iter("EstablishmentDetail"):
        fhrs_id = _to_int(_text(detail, "FHRSID"))
        if fhrs_id is None:
            continue

        rating_value = _text(detail, "RatingValue")
        if rating_value not in VALID_RATING_VALUES:
            logger.debug(
                "Skipping FHRSID %s with non-standard RatingValue %r",
                fhrs_id, rating_value,
            )
            continue

        scores = detail.find("Scores")
        geocode = detail.find("Geocode")

        yield EstablishmentRecord(
            fhrs_id=fhrs_id,
            business_name=(_text(detail, "BusinessName") or "").strip()[:160] or "(Unknown)",
            fsa_authority_code=(_text(detail, "LocalAuthorityCode") or "").strip(),
            fsa_business_type_id=_to_int(_text(detail, "BusinessTypeID")) or 0,
            business_type_name=(_text(detail, "BusinessType") or "Other").strip()[:80],
            rating_value=rating_value,
            rating_date=_to_date(_text(detail, "RatingDate")),
            hygiene_score=_to_int(_text(scores, "Hygiene")),
            structural_score=_to_int(_text(scores, "Structural")),
            confidence_in_management=_to_int(_text(scores, "ConfidenceInManagement")),
            scheme_type=(_text(detail, "SchemeType") or "FHRS").strip(),
            address_line_1=_truncate(_text(detail, "AddressLine1"), 120),
            address_line_2=_truncate(_text(detail, "AddressLine2"), 120),
            postcode=_truncate(_text(detail, "PostCode"), 10),
            latitude=_to_decimal(_text(geocode, "Latitude")),
            longitude=_to_decimal(_text(geocode, "Longitude")),
        )


def fetch_and_parse(
    authority_codes: Iterable[str],
    client: Optional[httpx.Client] = None,
) -> Iterator[EstablishmentRecord]:
    """Convenience: fetch all named authority feeds and stream every record.

    Errors on a single authority are logged and skipped so a transient
    FSA outage on one borough does not abort the whole nightly run.
    """
    owned_client = client is None
    if owned_client:
        client = httpx.Client(
            timeout=HTTP_TIMEOUT_SECONDS,
            headers={"User-Agent": USER_AGENT, "Accept": "application/xml"},
        )
    try:
        for code in authority_codes:
            try:
                xml_bytes = fetch_authority_xml(code, client=client)
            except httpx.HTTPError as exc:
                logger.error(
                    "Failed to fetch authority %s: %s. Skipping this borough.",
                    code, exc,
                )
                continue
            count = 0
            for record in parse_establishments(xml_bytes):
                count += 1
                yield record
            logger.info("Authority %s: parsed %d establishments", code, count)
    finally:
        if owned_client and client is not None:
            client.close()
