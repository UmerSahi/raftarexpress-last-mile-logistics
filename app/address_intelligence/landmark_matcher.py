"""Fuzzy landmark matching against Lahore OSM landmarks with geographic plausibility checks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

from app.core.config import get_settings
from app.geospatial.road_network import haversine_km

# Built-in fallback landmarks if OSM reference CSV has not been extracted yet
CORE_LAHORE_LANDMARKS = [
    {"landmark_id": "REF-01", "name": "Emporium Mall", "category": "mall", "latitude": 31.4673, "longitude": 74.2659},
    {"landmark_id": "REF-02", "name": "Packages Mall", "category": "mall", "latitude": 31.4716, "longitude": 74.3547},
    {"landmark_id": "REF-03", "name": "Liberty Market", "category": "market", "latitude": 31.5112, "longitude": 74.3425},
    {"landmark_id": "REF-04", "name": "Shaukat Khanum Hospital", "category": "hospital", "latitude": 31.4666, "longitude": 74.2673},
    {"landmark_id": "REF-05", "name": "LUMS", "category": "university", "latitude": 31.4706, "longitude": 74.4096},
    {"landmark_id": "REF-06", "name": "Jinnah Hospital", "category": "hospital", "latitude": 31.4847, "longitude": 74.2979},
    {"landmark_id": "REF-07", "name": "Model Town Park", "category": "park", "latitude": 31.4835, "longitude": 74.3274},
    {"landmark_id": "REF-08", "name": "Fortress Stadium", "category": "commercial", "latitude": 31.5318, "longitude": 74.3652},
    {"landmark_id": "REF-09", "name": "Gaddafi Stadium", "category": "commercial", "latitude": 31.5137, "longitude": 74.3333},
    {"landmark_id": "REF-10", "name": "Data Darbar", "category": "commercial", "latitude": 31.5766, "longitude": 74.3039},
]


@dataclass(frozen=True)
class LandmarkMatch:
    """Result of matching a landmark query against the Lahore reference dataset."""

    landmark_id: str | None
    matched_name: str | None
    category: str | None
    latitude: float | None
    longitude: float | None
    similarity_score: float
    match_type: str  # exact | fuzzy | ambiguous | none
    geographically_plausible: bool


class LandmarkMatcher:
    """RapidFuzz-powered Lahore landmark matcher with spatial plausibility checks."""

    def __init__(self, landmarks_df: pd.DataFrame | None = None, csv_path: Path | None = None) -> None:
        if landmarks_df is not None:
            self.df = landmarks_df.copy()
        else:
            path = csv_path or (get_settings().reference_dir / "lahore_landmarks.csv")
            if path.exists():
                self.df = pd.read_csv(path)
            else:
                self.df = pd.DataFrame(CORE_LAHORE_LANDMARKS)
                self.df["normalized_name"] = self.df["name"].str.lower()

        if "normalized_name" not in self.df.columns:
            self.df["normalized_name"] = self.df["name"].astype(str).str.lower()
        self._names = self.df["normalized_name"].astype(str).tolist()

    def match(
        self,
        query: str | None,
        anchor_coords: tuple[float, float] | None = None,
        max_plausible_km: float = 12.0,
        min_score: float = 75.0,
    ) -> LandmarkMatch:
        """Match a landmark string and verify geographic plausibility if an anchor is known."""
        if not query or not query.strip() or self.df.empty:
            return LandmarkMatch(None, None, None, None, None, 0.0, "none", False)

        q_norm = query.strip().lower()
        exact = self.df[self.df["normalized_name"] == q_norm]
        if not exact.empty:
            row = exact.iloc[0]
            plausible = True
            if anchor_coords is not None:
                dist = haversine_km(
                    anchor_coords[0], anchor_coords[1], float(row["latitude"]), float(row["longitude"])
                )
                plausible = dist <= max_plausible_km
            return LandmarkMatch(
                landmark_id=str(row["landmark_id"]),
                matched_name=str(row["name"]),
                category=str(row["category"]),
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
                similarity_score=100.0,
                match_type="exact" if plausible else "ambiguous",
                geographically_plausible=plausible,
            )

        candidates = process.extract(q_norm, self._names, scorer=fuzz.WRatio, limit=3)
        if not candidates or candidates[0][1] < min_score:
            return LandmarkMatch(None, None, None, None, None, 0.0, "none", False)

        best_name, best_score, best_idx = candidates[0]
        row = self.df.iloc[best_idx]
        ambiguous = len(candidates) > 1 and (best_score - candidates[1][1]) < 4.0 and candidates[1][1] >= min_score

        plausible = True
        if anchor_coords is not None:
            dist = haversine_km(
                anchor_coords[0], anchor_coords[1], float(row["latitude"]), float(row["longitude"])
            )
            plausible = dist <= max_plausible_km

        match_type = "ambiguous" if (ambiguous or not plausible) else "fuzzy"
        return LandmarkMatch(
            landmark_id=str(row["landmark_id"]),
            matched_name=str(row["name"]),
            category=str(row["category"]),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            similarity_score=round(float(best_score), 2),
            match_type=match_type,
            geographically_plausible=plausible,
        )
