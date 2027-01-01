"""Reversible inventory deletions. Every move uses the caller's write lock."""

import asyncio
import logging
import sqlite3
import time

from fastapi import HTTPException

from . import categories, database as db

RETENTION_SECONDS = 30 * 24 * 60 * 60


def now():
    return time.time()


def purge(conn):
    current = now()
    conn.execute("DELETE FROM trash WHERE deleted_at <= ?", (current - RETENTION_SECONDS,))
    return current


def cleanup(path):
    with db.transaction(path, write=True) as conn:
        purge(conn)
        first = conn.execute("SELECT MIN(deleted_at) FROM trash").fetchone()[0]
    # Newly deleted entries cannot expire sooner than a full retention period.
    # Recheck at least hourly to account for wall-clock changes.
    wake_at = now() + min(3600, RETENTION_SECONDS)
    if first is not None:
        wake_at = min(wake_at, first + RETENTION_SECONDS)
    return wake_at


async def cleanup_loop(path, wake_at):
    while True:
        await asyncio.sleep(max(0, wake_at - now()))
        try:
            wake_at = await asyncio.to_thread(cleanup, path)
        except sqlite3.Error:
            logging.getLogger(__name__).exception("Sortlist konnte den Papierkorb nicht bereinigen.")
            wake_at = now() + 30


def listing(conn):
    current = purge(conn)
    # Exclude binary images from the list, even for fairly large inventories.
    rows = conn.execute("""
        SELECT id, kind, name, quantity AS n, note, category, length_cm, connector_a,
               connector_b, parent_id AS parent, parent_label, code, deleted_at
        FROM trash ORDER BY deleted_at DESC, id DESC
    """)
    entries = []
    for row in rows:
        entry = dict(row)
        if entry["kind"] == "item":
            entry["parent"] = db.box_code(entry["parent"])
        entry["expires_at"] = entry["deleted_at"] + RETENTION_SECONDS
        entries.append(entry)
    return {"server_time": current, "entries": entries}


def archive(conn, kind, key):
    # The caller already checked the revision and the empty-container rules.
    if kind == "item":
        saved = conn.execute("""
            INSERT INTO trash (deleted_at, kind, original_id, name, rev, parent_id, parent_label,
                               quantity, note, favorite, missing, category, connector_a, connector_b,
                               length_cm, photo, thumb)
            SELECT ?, 'item', i.id, i.name, i.rev, i.box_id,
                   b.code || CASE WHEN b.name = '' THEN '' ELSE ' · ' || b.name END,
                   i.quantity, i.note, i.favorite, i.missing, i.category, i.connector_a, i.connector_b,
                   i.length_cm, p.photo, p.thumb
            FROM items i JOIN boxes b ON b.id=i.box_id
            LEFT JOIN item_photos p ON p.item_id=i.id WHERE i.id=?
        """, (now(), key))
        conn.execute("DELETE FROM items WHERE id=?", (key,))
    elif kind == "box":
        saved = conn.execute("""
            INSERT INTO trash (deleted_at, kind, original_id, name, rev, parent_id,
                               parent_label, prefix, code, photo, stack, position)
            SELECT ?, 'box', b.id, b.name, b.rev, b.place_id, p.name, p.prefix, b.code, b.photo, b.stack, b.position
            FROM boxes b JOIN places p ON p.id=b.place_id WHERE b.id=?
        """, (now(), key))
        conn.execute("DELETE FROM boxes WHERE id=?", (key,))
        key = db.box_code(key)
    elif kind == "place":
        saved = conn.execute("""
            INSERT INTO trash (deleted_at, kind, original_id, name, rev, prefix, name_key, color)
            SELECT ?, 'place', id, name, rev, prefix, name_key, color FROM places WHERE id=?
        """, (now(), key))
        conn.execute("DELETE FROM places WHERE id=?", (key,))
    else:
        raise ValueError(f"Unknown kind: {kind}")
    if saved.rowcount != 1:
        # A broken parent relation must roll back deletion, not lose the row.
        raise sqlite3.IntegrityError("Eintrag konnte nicht archiviert werden.")
    return {**db.result(conn, key), "trash_id": saved.lastrowid}


def restore(conn, row, box, loc):
    # IDs cannot be recycled, including after several delete/restore cycles.
    # Advance the revision so a form from before deletion cannot overwrite it.
    key, name, rev = row["original_id"], row["name"], row["rev"] + 1
    kind = row["kind"]
    if (box is not None and kind != "item") or (loc is not None and kind != "box"):
        raise HTTPException(422, "Das Ziel passt nicht zu diesem Eintrag.")
    if kind == "item":
        target = box if box is not None else row["parent_id"]
        if not conn.execute("SELECT 1 FROM boxes WHERE id=?", (target,)).fetchone():
            raise HTTPException(409, "Die Kiste fehlt. Stelle sie wieder her oder wähle eine andere.")
        conn.execute("""
            INSERT INTO items (id, name, rev, box_id, quantity, note, favorite, missing, category,
                               connector_a, connector_b, length_cm) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (key, name, rev, target, row["quantity"], row["note"], row["favorite"], row["missing"],
              categories.ensure(conn, row["category"] or ""), row["connector_a"], row["connector_b"], row["length_cm"]))
        if row["photo"] is not None:
            conn.execute("INSERT INTO item_photos(item_id, photo, thumb) VALUES (?,?,?)",
                         (key, row["photo"], row["thumb"]))
    elif kind == "box":
        target = loc if loc is not None else row["parent_id"]
        place = conn.execute("SELECT prefix FROM places WHERE id=?", (target,)).fetchone()
        if not place:
            raise HTTPException(409, "Der Lagerort fehlt. Stelle ihn wieder her oder wähle einen anderen.")
        code = row["code"]
        if (target != row["parent_id"] or place["prefix"] != row["prefix"] or
                conn.execute("SELECT 1 FROM boxes WHERE code=?", (code,)).fetchone()):
            code = db.allocate_code(conn, target)
        slot = None
        if target == row["parent_id"]:
            slot = db.stack_slot(conn, target, row["stack"], row["position"])
        conn.execute("""
            INSERT INTO boxes(id, name, rev, place_id, code, photo, stack, stack_key, position)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (key, name, rev, target, code, row["photo"], *(slot or db.NO_STACK)))
        key = db.box_code(key)
    else:
        if conn.execute("SELECT 1 FROM places WHERE name_key=?", (row["name_key"],)).fetchone():
            raise HTTPException(409, "Dieser Name ist vergeben. Benenne den vorhandenen Lagerort zuerst um.")
        conn.execute("INSERT INTO places(id, name, rev, name_key, color) VALUES (?,?,?,?,?)",
                     (key, name, rev, row["name_key"], row["color"]))
        if conn.execute("SELECT 1 FROM places WHERE prefix=?", (row["prefix"],)).fetchone():
            db.assign_prefix(conn, key, name)
        else:
            conn.execute("UPDATE places SET prefix=? WHERE id=?", (row["prefix"], key))
    return db.result(conn, key)
