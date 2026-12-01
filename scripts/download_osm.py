"""Download Lahore OpenStreetMap boundary, road network, and landmarks."""

from app.core.logging import get_logger
from app.geospatial.osm_extractor import (
    extract_lahore_boundary,
    extract_lahore_landmarks,
    extract_lahore_road_network,
)

logger = get_logger(__name__)


def main() -> None:
    logger.info("Step 1/3: Extracting Lahore administrative boundary...")
    extract_lahore_boundary()

    logger.info("Step 2/3: Extracting Lahore drivable road network...")
    _, report = extract_lahore_road_network()
    logger.info("Cleaning report: %s", report)

    logger.info("Step 3/3: Extracting Lahore landmarks...")
    landmarks = extract_lahore_landmarks()
    logger.info("Extracted %d landmarks.", len(landmarks))


if __name__ == "__main__":
    main()
