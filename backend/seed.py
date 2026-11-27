"""Populate an empty, migrated FinPulse AI demo database."""

import argparse
import json
from dataclasses import asdict
from datetime import date

from sqlalchemy.exc import SQLAlchemyError

from app.config.database import engine
from app.config.settings import settings
from app.services.demo_seed import seed_demo


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-date", type=date.fromisoformat, help="End of the 90-day window (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        summary = seed_demo(engine, settings.demo_user_id, args.reference_date)
    except ValueError as error:
        parser.error(str(error))
    except SQLAlchemyError as error:
        parser.exit(1, f"Seeding failed ({type(error).__name__}). Check the database connection and run Alembic upgrade head.\n")
    print(json.dumps(asdict(summary), default=str, indent=2))


if __name__ == "__main__":
    main()
