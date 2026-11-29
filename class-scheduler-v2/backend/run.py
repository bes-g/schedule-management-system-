"""Convenient Windows-friendly launcher for Class Scheduler v2."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run University Class Scheduler v2 server")
    parser.add_argument("--host", default=os.getenv("SCHEDULER_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("SCHEDULER_PORT", "8000")))
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    os.environ["SCHEDULER_HOST"] = args.host
    os.environ["SCHEDULER_PORT"] = str(args.port)

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
