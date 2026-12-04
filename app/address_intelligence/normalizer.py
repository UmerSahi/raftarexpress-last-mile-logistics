"""Pakistani address normalization preserving Urdu/Roman Urdu and detecting duplicates."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

ABBREVIATION_MAP: dict[str, str] = {
    r"\bh\.?\s*no\.?(?=\s|,|$)": "House",
    r"\bhouse\s*no\.?(?=\s|,|$)": "House",
    r"\bghar\s*no\.?(?=\s|,|$)": "House",
    r"\bmakan\s*no\.?(?=\s|,|$)": "House",
    r"\bst\.?\s*no\.?(?=\s|,|$)": "Street",
    r"\bst\.?(?=\s|,|$)": "Street",
    r"\bgali\s*no\.?(?=\s|,|$)": "Street",
    r"\bgali(?=\s|,|$)": "Street",
    r"\brd\.?(?=\s|,|$)": "Road",
    r"\bsarak(?=\s|,|$)": "Road",
    r"\bblk\.?(?=\s|,|$)": "Block",
    r"\bsec\.?(?=\s|,|$)": "Sector",
    r"\bph\.?(?=\s|,|$)": "Phase",
    r"\bapt\.?(?=\s|,|$)": "Apartment",
    r"\bflt\.?(?=\s|,|$)": "Flat",
    r"\bbldg\.?(?=\s|,|$)": "Building",
    r"\bnr\.?(?=\s|,|$)": "near",
    r"\bopp\.?(?=\s|,|$)": "opposite",
    r"\badj\.?(?=\s|,|$)": "adjacent",
    r"\blhr\.?(?=\s|,|$)": "Lahore",
    r"\bd\.?h\.?a\.?(?=\s|,|$)": "DHA",
    r"\bj\.?t\.?(?=\s|,|$)": "Johar Town",
    r"\bm\.?t\.?(?=\s|,|$)": "Model Town",
    r"\bb\.?t\.?(?=\s|,|$)": "Bahria Town",
}

ROMAN_URDU_TOKENS: dict[str, str] = {
    "kareeb": "near",
    "qareeb": "near",
    "nazdeek": "near",
    "samne": "opposite",
    "saamne": "opposite",
    "peeche": "behind",
    "piche": "behind",
    "chowk": "Chowk",
    "mor": "Mor",
    "adda": "Adda",
    "bazar": "Bazaar",
    "bazaar": "Bazaar",
    "chak": "Chak",
}


@dataclass(frozen=True)
class NormalizedAddress:
    """Result of normalizing a raw Pakistani address."""

    original: str
    normalized: str
    canonical_key: str
    has_urdu_script: bool
    is_empty: bool


def _contains_urdu(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in text)


def normalize_address(raw_address: str | None) -> NormalizedAddress:
    """Normalize a Pakistani address while preserving Urdu script and meaningful tokens."""
    if raw_address is None or not str(raw_address).strip():
        return NormalizedAddress(
            original="" if raw_address is None else str(raw_address),
            normalized="",
            canonical_key="",
            has_urdu_script=False,
            is_empty=True,
        )

    original = str(raw_address)
    has_urdu = _contains_urdu(original)

    # Unicode NFC normalization preserves Urdu characters without corrupting ligatures
    text = unicodedata.normalize("NFC", original)
    # Standardize punctuation and collapse whitespace
    text = re.sub(r"[/|;]+", ", ", text)
    text = re.sub(r"\s*,\s*", ", ", text)
    text = re.sub(r",\s*,+", ", ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,.-")

    # Apply abbreviation normalization (case-insensitive on Latin tokens)
    for pattern, replacement in ABBREVIATION_MAP.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    # Normalize post-positioned Roman Urdu cues ("<landmark> ke kareeb" -> "near <landmark>")
    text = re.sub(
        r"\b([A-Za-z0-9\s'-]+?)\s+ke\s+(?:kareeb|qareeb|nazdeek)\b",
        r"near \1",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b([A-Za-z0-9\s'-]+?)\s+ke\s+(?:samne|saamne)\b",
        r"opposite \1",
        text,
        flags=re.IGNORECASE,
    )

    # Normalize common Roman Urdu spatial prepositions
    for token, replacement in ROMAN_URDU_TOKENS.items():
        text = re.sub(rf"\b{token}\b", replacement, text, flags=re.IGNORECASE)

    # Clean house/street number formatting (e.g., "House # 24" -> "House 24")
    text = re.sub(r"\b(House|Street|Flat|Block|Sector|Phase)\s*#?\s*-?\s*", r"\1 ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ,")

    # Canonical key for duplicate/near-duplicate detection
    canonical = re.sub(r"[^a-z0-9\u0600-\u06FF]+", " ", text.lower()).strip()

    return NormalizedAddress(
        original=original,
        normalized=text,
        canonical_key=canonical,
        has_urdu_script=has_urdu,
        is_empty=False,
    )


def find_near_duplicates(
    addresses: list[str],
    threshold: float = 90.0,
) -> list[tuple[int, int, float]]:
    """Identify pairs of duplicate or near-duplicate addresses using RapidFuzz."""
    normalized = [normalize_address(addr).canonical_key for addr in addresses]
    duplicates: list[tuple[int, int, float]] = []
    for i in range(len(normalized)):
        if not normalized[i]:
            continue
        for j in range(i + 1, len(normalized)):
            if not normalized[j]:
                continue
            score = float(fuzz.token_sort_ratio(normalized[i], normalized[j]))
            if score >= threshold:
                duplicates.append((i, j, round(score, 2)))
    return duplicates
