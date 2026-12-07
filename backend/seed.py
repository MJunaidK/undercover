"""Reset the database to the seed data.

uv run -m backend.seed
"""

from backend.db import database_path, reset_db


def main() -> None:
    """Empty the database and seed it again."""
    reset_db()
    print(f"Reset {database_path()}")


if __name__ == "__main__":
    main()
