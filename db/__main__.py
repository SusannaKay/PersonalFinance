"""Allows `python -m db init` / `python -m db import_csv <path>` (the package
equivalent of the old `python db.py ...` single-file CLI)."""
from . import main

if __name__ == "__main__":
    main()
