#!/usr/bin/env bash
set -euo pipefail

# Prepare OSRM routing dataset for Lahore / Pakistan using Docker
mkdir -p data/osrm

if [ ! -f data/osrm/pakistan-latest.osm.pbf ]; then
  echo "Downloading Pakistan OSM PBF from Geofabrik..."
  curl -L -o data/osrm/pakistan-latest.osm.pbf https://download.geofabrik.de/asia/pakistan-latest.osm.pbf
fi

echo "Extracting OSRM car profile..."
docker run --rm -t -v "$(pwd)/data/osrm:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-extract -p /opt/car.lua /data/pakistan-latest.osm.pbf

echo "Partitioning & customizing MLD graph..."
docker run --rm -t -v "$(pwd)/data/osrm:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-partition /data/pakistan-latest.osrm
docker run --rm -t -v "$(pwd)/data/osrm:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-customize /data/pakistan-latest.osrm

echo "Done. Start OSRM with: docker compose --profile osrm up -d osrm"
