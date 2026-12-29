"""Short-lived transactions for one shared inventory."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def transaction(path: Path, *, write=False):
    conn = sqlite3.connect(path, isolation_level=None, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        # A writer must hold the lock before checking any client revision.
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    finally:
        # Closing also rolls back errors and failed commit attempts.
        conn.close()


def initialize(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with transaction(path, write=True) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            # executescript would implicitly commit our schema lock.
            statement = ""
            for line in schema.splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    conn.execute(statement)
                    statement = ""
            if statement.strip():
                raise RuntimeError("Unvollständiges Datenbankschema")
        elif version != 1:
            raise RuntimeError(f"Unbekannte Sortlist-Datenbankversion {version}")


def version(conn):
    return conn.execute("SELECT version FROM inventory WHERE id = 1").fetchone()[0]


def box_code(number):
    return f"K{number:02d}"


def snapshot(conn):
    """The version and all rows come from the same SQLite snapshot."""
    places = [dict(row) for row in conn.execute("SELECT id, name, rev FROM places ORDER BY id")]
    boxes = {}
    for row in conn.execute(
        "SELECT id, name, place_id, photo IS NOT NULL AS has_photo, rev FROM boxes ORDER BY id"
    ):
        code = box_code(row["id"])
        photo_url = f"./api/boxes/{code}/photo?v={row['rev']}"
        boxes[row["id"]] = {
            "id": code, "name": row["name"], "loc": row["place_id"], "rev": row["rev"],
            "img": photo_url if row["has_photo"] else -1, "items": [],
        }
    for row in conn.execute("SELECT id, box_id, name, quantity, note, rev FROM items ORDER BY id"):
        boxes[row["box_id"]]["items"].append({
            "id": row["id"], "name": row["name"], "note": row["note"],
            "n": row["quantity"], "rev": row["rev"],
        })
    # AUTOINCREMENT prevents an old label from pointing to a different box.
    last = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'boxes'").fetchone()[0]
    return {"version": version(conn), "last": last, "places": places, "boxes": list(boxes.values())}


def result(conn, changed_id):
    conn.execute("UPDATE inventory SET version = version + 1 WHERE id = 1")
    return {"id": changed_id, "inventory": snapshot(conn)}
