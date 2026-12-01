"""Database and PostGIS healthcheck CLI."""

import json
import sys

from app.database.session import check_database_health


def main() -> int:
    status = check_database_health()
    print(json.dumps(status, indent=2))
    return 0 if status.get("connected") else 1


if __name__ == "__main__":
    sys.exit(main())
