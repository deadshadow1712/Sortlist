"""Positions relative to one box photo, independent of screen size and label."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    item: int = Field(ge=1, le=2**53-1)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class Positions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    markers: list[Point]


def initialize(conn, *, layer=False):
    # The test overlay keeps pins on disk but its boxes and items live in RAM.
    # A rebuild replaces the RAM rows, so validate the references after it.
    schema = "edits" if layer else "main"
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.box_markers (
        item_id INTEGER PRIMARY KEY,
        box_id INTEGER NOT NULL,
        x REAL NOT NULL CHECK(x BETWEEN 0 AND 1),
        y REAL NOT NULL CHECK(y BETWEEN 0 AND 1),
        source_photo TEXT
    )""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS {schema}.markers_box ON box_markers(box_id)")


def reconcile(conn, photos):
    # Discard moved or deleted items and obsolete source photos. The source
    # reference is generated from IDs and revisions, never a session URL.
    conn.execute("""DELETE FROM box_markers WHERE NOT EXISTS (
        SELECT 1 FROM items i WHERE i.id=box_markers.item_id AND i.box_id=box_markers.box_id
    )""")
    refs = conn.execute("SELECT DISTINCT box_id,source_photo FROM box_markers WHERE source_photo IS NOT NULL")
    stale = [(box,) for box, ref in refs if photos.get(("boxes", box)) != ref]
    conn.executemany("DELETE FROM box_markers WHERE box_id=?", stale)


def read(conn, box):
    return [dict(row) for row in conn.execute(
        "SELECT item_id AS item,x,y FROM box_markers WHERE box_id=? ORDER BY item_id", (box,))]


def replace(conn, box, points):
    source = None
    if points:
        has_photo = conn.execute("SELECT photo IS NOT NULL FROM boxes WHERE id=?", (box,)).fetchone()[0]
        if not has_photo:
            if hasattr(conn, "photos") and not conn.execute(
                    "SELECT 1 FROM hidden WHERE kind='boxes' AND id=?", (box,)).fetchone():
                source = conn.photos.get(("boxes", box))
            if not source:
                raise HTTPException(409, "Füge zuerst ein Foto der Kiste hinzu.")
        items = {p.item for p in points}
        if len(items) != len(points):
            raise HTTPException(422, "Pro Gegenstand ist nur eine Markierung möglich.")
        if not items.issubset(r[0] for r in conn.execute("SELECT id FROM items WHERE box_id=?", (box,))):
            raise HTTPException(409, "Markiere nur Gegenstände aus dieser Kiste.")
    conn.execute("DELETE FROM box_markers WHERE box_id=?", (box,))
    conn.executemany("INSERT INTO box_markers(item_id,box_id,x,y,source_photo) VALUES (?,?,?,?,?)",
                     ((p.item, box, p.x, p.y, source) for p in points))
