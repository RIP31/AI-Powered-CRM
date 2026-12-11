"""Write the API's OpenAPI schema to a file (the frontend generates its types from it).

Usage (from backend/):
    PYTHONPATH=. uv run python scripts/export_openapi.py ../frontend/src/api/openapi.json
"""

import json
import os
import sys

# The schema doesn't depend on secrets, but settings validation needs one to import the app.
os.environ.setdefault("JWT_SECRET", "openapi-export-only-not-a-real-secret-000000")

from app.main import app  # noqa: E402


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "openapi.json"
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(app.openapi(), fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
