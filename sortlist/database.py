"""Short-lived transactions for one shared inventory."""

import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from itertools import count, product
from pathlib import Path
from string import ascii_uppercase

from . import categories, markers

NO_STACK = ("", "", None)  # stack, normalized key, position


@contextmanager
def transaction(path: Path, *, write=False):
    conn = sqlite3.connect(path, isolation_level=None, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        # Clear deleted payloads, including photo pages, in the live database.
        if write:
            conn.execute("PRAGMA secure_delete = ON")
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
        initialize_schema(conn)
        markers.initialize(conn)


def initialize_schema(conn):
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
        version = 1
    if version == 1:
        # Keep large images out of the frequently updated quantity rows.
        # The photo ID changes only when the image itself is replaced.
        conn.execute("""
            CREATE TABLE item_photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL UNIQUE REFERENCES items(id) ON DELETE CASCADE,
                photo BLOB NOT NULL,
                thumb BLOB NOT NULL
            )
        """)
        version = 2
    if version == 2:
        # Keep boxes.id (including deleted IDs in sqlite_sequence) for QR codes.
        conn.execute("CREATE TABLE number_series (prefix TEXT PRIMARY KEY, last INTEGER NOT NULL)")
        conn.execute("ALTER TABLE places ADD COLUMN prefix TEXT REFERENCES number_series(prefix)")
        conn.execute("CREATE UNIQUE INDEX places_prefix ON places(prefix)")
        conn.execute("ALTER TABLE boxes ADD COLUMN code TEXT")
        conn.execute("CREATE UNIQUE INDEX boxes_code ON boxes(code)")
        conn.execute("INSERT INTO number_series SELECT 'K', seq FROM sqlite_sequence WHERE name='boxes'")
        for place in conn.execute("SELECT id, name FROM places ORDER BY id").fetchall():
            prefix = assign_prefix(conn, place["id"], place["name"])
            if prefix == "K":
                conn.execute("UPDATE boxes SET code=printf('K%02d',id) WHERE place_id=?", (place["id"],))
            else:
                renumber(conn, place["id"])
        version = 3
    if version == 3:
        # Keep existing item IDs, photos and revisions. No guesswork from names or notes.
        conn.execute("ALTER TABLE items ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0 "
                     "CHECK(favorite IN (0, 1))")
        conn.execute("ALTER TABLE items ADD COLUMN category TEXT NOT NULL DEFAULT '' "
                     "CHECK(length(category) <= 45)")
        for column in ("connector_a", "connector_b"):
            conn.execute(f"ALTER TABLE items ADD COLUMN {column} TEXT NOT NULL DEFAULT '' "
                         f"CHECK(length({column}) <= 40)")
        conn.execute("ALTER TABLE items ADD COLUMN length_cm INTEGER "
                     "CHECK(length_cm BETWEEN 1 AND 999999)")
        version = 4
    if version == 4:
        # An archived entry must survive removal of its parent. References
        # here are historical IDs, never foreign keys to the live tables.
        conn.execute("""
            CREATE TABLE trash (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deleted_at REAL NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('item', 'box', 'place')),
                original_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                rev INTEGER NOT NULL,
                parent_id INTEGER,
                parent_label TEXT NOT NULL DEFAULT '',
                code TEXT NOT NULL DEFAULT '',
                prefix TEXT,
                name_key TEXT,
                quantity INTEGER,
                note TEXT NOT NULL DEFAULT '',
                favorite INTEGER,
                category TEXT,
                connector_a TEXT,
                connector_b TEXT,
                length_cm INTEGER,
                photo BLOB,
                thumb BLOB
            )
        """)
        conn.execute("CREATE INDEX trash_deleted ON trash(deleted_at)")
        version = 5
    if version == 5:
        conn.execute("ALTER TABLE places ADD COLUMN color TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE boxes ADD COLUMN stack TEXT NOT NULL DEFAULT '' CHECK(length(stack) <= 45)")
        conn.execute("ALTER TABLE boxes ADD COLUMN stack_key TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE boxes ADD COLUMN position INTEGER CHECK("
                     "(position IS NULL) = (stack = '') AND (position IS NULL OR position BETWEEN 1 AND 999))")
        conn.execute("CREATE UNIQUE INDEX box_slots ON boxes(place_id, stack_key, position) "
                     "WHERE position IS NOT NULL")
        conn.execute("ALTER TABLE items ADD COLUMN missing INTEGER NOT NULL DEFAULT 0 CHECK(missing IN (0,1))")
        conn.execute("ALTER TABLE trash ADD COLUMN color TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE trash ADD COLUMN stack TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE trash ADD COLUMN position INTEGER")
        conn.execute("ALTER TABLE trash ADD COLUMN missing INTEGER NOT NULL DEFAULT 0")
        version = 6
    if version == 6:
        categories.migrate(conn)
        conn.execute("PRAGMA user_version = 7")
    elif version != 7:
        raise RuntimeError(f"Unbekannte Sortlist-Datenbankversion {version}")


def version(conn):
    return conn.execute("SELECT version FROM inventory WHERE id = 1").fetchone()[0]


def box_code(number):
    """Permanent API and QR identifier, independent of the printed number."""
    return f"K{number:02d}"


def initials(name):
    # The PDF font and manual code entry share a short ASCII alphabet.
    letters = unicodedata.normalize("NFKD", name.upper())
    words = re.findall("[A-Z]+", "".join(c for c in letters if not unicodedata.combining(c)))
    if not words:
        return "X"
    return words[0][0] + (words[-1][0] if len(words) > 1 else "")


def assign_prefix(conn, place_id, name):
    used = {r[0] for r in conn.execute("SELECT prefix FROM places WHERE id != ?", (place_id,))}
    base = initials(name)
    # First try DK, then DKA, DKB, ... for places with the same initials.
    choices = (base + "".join(s) for n in count() for s in product(ascii_uppercase, repeat=n))
    prefix = next(p for p in choices if p not in used)
    conn.execute("INSERT OR IGNORE INTO number_series VALUES (?, 0)", (prefix,))
    conn.execute("UPDATE places SET prefix=? WHERE id=?", (prefix, place_id))
    return prefix


def free_codes(prefix, used):
    """Only live labels reserve a number. The permanent QR ID is independent."""
    for number in count(1):
        code = f"{prefix}{number:02d}"
        if code not in used:
            yield code


def place_codes(conn, place_id):
    # Writers take BEGIN IMMEDIATE before reading these values. The legacy
    # number_series table still backs the prefix FK, but its counter can have gaps.
    prefix = conn.execute("SELECT prefix FROM places WHERE id=?", (place_id,)).fetchone()[0]
    used = {row[0] for row in conn.execute("SELECT code FROM boxes WHERE place_id=?", (place_id,))}
    return prefix, used


def allocate_code(conn, place_id):
    return next(free_codes(*place_codes(conn, place_id)))


def stack_slot(conn, place_id, stack, position, exclude=0):
    """Keep one spelling per stack, including non-ASCII names. None means occupied."""
    key = unicodedata.normalize("NFC", stack.casefold())
    if stack:
        rows = conn.execute("SELECT stack, position FROM boxes WHERE place_id=? AND stack_key=? "
                            "AND position IS NOT NULL AND id!=?", (place_id, key, exclude))
        for row in rows:
            if row["position"] == position:
                return None
            stack = row["stack"]
    return stack, key, position


def renumber(conn, place_id):
    rows = conn.execute("SELECT id FROM boxes WHERE place_id=? ORDER BY length(code),code,id",
                        (place_id,)).fetchall()
    codes = free_codes(*place_codes(conn, place_id))
    for row in rows:
        conn.execute("UPDATE boxes SET code=? WHERE id=?", (next(codes), row["id"]))


def snapshot(conn):
    """The version and all rows come from the same SQLite snapshot."""
    places = [dict(row) for row in conn.execute("SELECT id, name, rev, prefix, color FROM places ORDER BY id")]
    boxes = {}
    for row in conn.execute(
        "SELECT id, code, name, place_id, stack, position, photo IS NOT NULL AS has_photo, rev "
        "FROM boxes ORDER BY id"
    ):
        box_id = box_code(row["id"])
        photo_url = f"./api/boxes/{box_id}/photo?v={row['rev']}"
        boxes[row["id"]] = {
            "id": box_id, "code": row["code"], "name": row["name"], "loc": row["place_id"], "rev": row["rev"],
            "stack": row["stack"], "position": row["position"],
            "img": photo_url if row["has_photo"] else -1, "items": [],
        }
    used = {box["code"] for box in boxes.values()}
    for place in places:
        place["next_code"] = next(free_codes(place["prefix"], used))
    for row in conn.execute("""
        SELECT i.id, i.box_id, i.name, i.quantity, i.note, i.rev, p.id AS photo_id,
               i.favorite, i.missing, i.category, i.connector_a, i.connector_b, i.length_cm
        FROM items AS i LEFT JOIN item_photos AS p ON p.item_id = i.id ORDER BY i.id
    """):
        photo_url = f"./api/items/{row['id']}/photo?v={row['photo_id']}"
        boxes[row["box_id"]]["items"].append({
            "id": row["id"], "name": row["name"], "note": row["note"],
            "n": row["quantity"], "rev": row["rev"],
            "favorite": bool(row["favorite"]), "missing": bool(row["missing"]), "category": row["category"],
            "connector_a": row["connector_a"], "connector_b": row["connector_b"],
            "length_cm": row["length_cm"],
            "img": photo_url if row["photo_id"] else -1,
            "thumb": photo_url + "&thumbnail=1" if row["photo_id"] else -1,
        })
    # AUTOINCREMENT prevents an old label from pointing to a different box.
    last = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'boxes'").fetchone()[0]
    data = {"version": version(conn), "last": last, "places": places, "boxes": list(boxes.values())}
    data["categories"] = [row[0] for row in conn.execute("SELECT name FROM categories ORDER BY name_key")]
    if hasattr(conn, "add_source_photos"):
        conn.add_source_photos(data)
    return data


def changed_snapshot(conn):
    conn.execute("UPDATE inventory SET version = version + 1 WHERE id = 1")
    return snapshot(conn)


def result(conn, changed_id):
    return {"id": changed_id, "inventory": changed_snapshot(conn)}
