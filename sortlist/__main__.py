"""Run as an ingress app, or explicitly opt into loopback-only development."""

import argparse
import os
from pathlib import Path

import uvicorn

from .server import create_app


def main():
    parser = argparse.ArgumentParser(description="Sortlist")
    parser.add_argument("--local-db", type=Path, help="Local development database on 127.0.0.1")
    args = parser.parse_args()
    os.umask(0o077)
    ingress = args.local_db is None
    if ingress:
        folder = Path("/data/sortlist")
        folder.mkdir(mode=0o700, exist_ok=True)
        if os.getuid() == 0:
            # Drop privileges before opening the database or accepting requests.
            os.chown(folder, 10001, 10001)
            os.setgroups([])
            os.setgid(10001)
            os.setuid(10001)
        db_path = folder / "inventory.sqlite3"
    else:
        db_path = args.local_db

    uvicorn.run(
        create_app(db_path, ingress=ingress),
        host="0.0.0.0" if ingress else "127.0.0.1",
        port=8099,
        proxy_headers=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
