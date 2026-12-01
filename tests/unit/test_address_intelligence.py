"""Unit tests for Address Intelligence Pipeline (mocked external Nominatim)."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.address_intelligence.confidence import (
    AddressIntelligencePipeline,
    compute_confidence_score,
)
from app.address_intelligence.geocoder import NominatimProvider
from app.address_intelligence.landmark_matcher import LandmarkMatcher
from app.address_intelligence.normalizer import find_near_duplicates, normalize_address
from app.address_intelligence.parser import DeterministicAddressParser


def test_normalizer_preserves_urdu_and_expands_abbreviations() -> None:
    res = normalize_address("H.No 24, St. 8, D.H.A. Ph 6, Lhr")
    assert "House 24" in res.normalized
    assert "Street 8" in res.normalized
    assert "DHA" in res.normalized
    assert "Lahore" in res.normalized

    urdu = normalize_address("مکان نمبر 12، گلبرگ 3، لاہور")
    assert urdu.has_urdu_script is True
    assert "مکان" in urdu.normalized

    dups = find_near_duplicates(
        [
            "House 24, Street 8, DHA Phase 6, Lahore",
            "H.No 24, St 8, DHA Ph 6, Lhr",
            "Flat 10, Bahria Town, Lahore",
        ]
    )
    assert len(dups) == 1
    assert dups[0][:2] == (0, 1)


def test_deterministic_parser_does_not_fabricate_missing_fields() -> None:
    parser = DeterministicAddressParser()
    parsed = parser.parse("Near Packages Mall, Walton Road, Lahore")
    assert parsed.house_number is None
    assert parsed.street_number is None
    assert parsed.landmark == "Packages Mall"
    assert parsed.city == "Lahore"


def test_landmark_matcher_exact_and_fuzzy() -> None:
    matcher = LandmarkMatcher()
    exact = matcher.match("Emporium Mall")
    assert exact.match_type == "exact"
    assert exact.similarity_score == 100.0

    fuzzy = matcher.match("Emporum Mal")
    assert fuzzy.matched_name == "Emporium Mall"
    assert fuzzy.similarity_score >= 75.0


def test_nominatim_mocked_and_confidence_scoring(tmp_path) -> None:
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.json.return_value = [{"lat": "31.4673", "lon": "74.2659", "importance": 0.85}]
    mock_client.get.return_value = mock_resp

    provider = NominatimProvider(rate_limit_seconds=0.0, cache_dir=tmp_path, client=mock_client)
    pipeline = AddressIntelligencePipeline(geocoder=provider, landmark_matcher=LandmarkMatcher())
    out = pipeline.resolve("House 12, Block H, Johar Town, near Emporium Mall, Lahore")

    assert out.latitude == 31.4673
    assert out.confidence_category in ("High", "Medium")
    assert 0.0 < out.confidence_score <= 1.0

    score_unres, cat_unres = compute_confidence_score(
        out.parsed_components, 0.0, 0.0, None, None, "none"
    )
    assert score_unres == 0.0
    assert cat_unres == "Unresolved"
