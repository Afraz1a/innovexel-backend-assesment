from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from event_registration.fastapi_app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Event Registration System API.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind the server to.")
    parser.add_argument("--port", default=8000, type=int, help="Port to bind the server to.")
    parser.add_argument(
        "--database",
        default="data/events.sqlite3",
        help="SQLite database path. The parent directory will be created automatically.",
    )
    args = parser.parse_args()

    database_path = Path(args.database)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    app = create_app(str(database_path))

    print(f"Event Registration API running on http://{args.host}:{args.port}")
    print(f"Database: {database_path.resolve()}")

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

