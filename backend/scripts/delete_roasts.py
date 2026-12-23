"""Delete every saved result about one user, for example when they ask for it.

Uses the database from backend/.env, or the local file if none is set there.
Run from backend/: .venv/bin/python -m scripts.delete_roasts octocat
"""

import asyncio
import sys

from app.config import settings
from app.storage import Storage, StorageError

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.delete_roasts <username>")
    where = "Turso" if settings.turso_database_url else str(settings.local_database)
    if input(f"Delete all results about {sys.argv[1]} from {where}? [y/N] ") != "y":
        sys.exit("Nothing was deleted.")
    try:
        count = asyncio.run(Storage(settings).delete_user(sys.argv[1]))
    except StorageError as error:
        sys.exit(str(error))
    print(f"Deleted {count} result(s).")
