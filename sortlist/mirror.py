"""One-way test inventory. The source is supplied by the signed-in HA client.

The working tables live in RAM. Only ID mappings, test edits (including new
categories), test photos and the test trash are durable. No network access,
credentials or main DB handle.
"""
import asyncio
import json
import logging
import sqlite3
import threading
import unicodedata
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import categories, markers, trash
from . import database as db

Id = Annotated[int, Field(ge=1, le=2**53-1)]
TABLES = ("places", "boxes", "items")


class Record(BaseModel):
    # Never accept SQL columns or image URLs from the incoming JSON.
    model_config = ConfigDict(strict=True)
    name: str = Field(max_length=100)
    rev: Id


class Place(Record):
    id: Id
    name: str = Field(min_length=1, max_length=45)
    prefix: str = Field(pattern=r"^[A-Z]{1,16}$")
    color: Literal["", "blue", "teal", "green", "yellow", "orange", "red", "purple", "pink"] = ""


class Item(Record):
    id: Id
    name: str = Field(min_length=1, max_length=100)
    n: Annotated[int, Field(ge=0, le=99999)] | None
    note: str = Field(default="", max_length=200)
    category: str = Field(default="", max_length=45, pattern=r"^[^\x00]*$")
    connector_a: str = Field(default="", max_length=40)
    connector_b: str = Field(default="", max_length=40)
    length_cm: Annotated[int, Field(ge=1, le=999999)] | None = None
    favorite: bool = False
    missing: bool = False
    img: str | Literal[-1] = -1


class Box(Record):
    id: str = Field(pattern=r"^K(?:0[1-9]|[1-9][0-9]{1,4})$")
    code: str = Field(pattern=r"^[A-Z]{1,16}(?:0[1-9]|[1-9][0-9]{1,4})$")
    name: str = Field(max_length=55)
    loc: Id
    stack: str = Field(default="", max_length=45)
    position: Annotated[int, Field(ge=1, le=999)] | None = None
    img: str | Literal[-1] = -1
    items: list[Item]


class Source(BaseModel):
    version: Id
    places: list[Place] = Field(min_length=1)
    boxes: list[Box] = Field(max_length=99999)
    categories: list[Annotated[str, Field(max_length=45, pattern=r"^[^\x00]+$")]] = Field(default_factory=list)


def key(text):
    return unicodedata.normalize("NFC", text.casefold())


def invalid():
    raise HTTPException(422, "Der Hauptbestand ist unvollständig oder enthält doppelte Kennungen.")


class WorkingCopy(sqlite3.Connection):
    def hide_photo(self, kind, ident):
        self.execute("INSERT OR IGNORE INTO hidden VALUES (?,?)", (kind, ident))

    def add_source_photos(self, data):
        data["source_version"] = self.source_version
        hidden = set(map(tuple, self.execute("SELECT kind, id FROM hidden")))

        def mark(kind, ident, row):
            ref = self.photos.get((kind, ident))
            if ref and row["img"] == -1 and (kind, ident) not in hidden:
                row["source_photo"] = ref

        for box in data["boxes"]:
            mark("boxes", int(box["id"][1:]), box)
            for item in box["items"]:
                mark("items", item["id"], item)


def working_copy(path):
    c = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False, factory=WorkingCopy)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    c.execute("PRAGMA temp_store = MEMORY")
    db.initialize_schema(c)
    c.execute("ATTACH DATABASE ? AS edits", (str(path),))
    c.execute("PRAGMA secure_delete = ON")
    # These two durable tables only contain local data. The items table is
    # transient, so delete local photos on actual edits, never during a reload.
    trash_sql = c.execute("SELECT sql FROM sqlite_master WHERE name='trash'").fetchone()[0]
    c.execute(trash_sql.replace("CREATE TABLE trash", "CREATE TABLE IF NOT EXISTS edits.trash"))
    c.executescript("""
        DROP TABLE main.trash;
        DROP TABLE main.item_photos;
        CREATE TABLE IF NOT EXISTS edits.item_photos(
            id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER UNIQUE NOT NULL, photo BLOB, thumb BLOB);
        CREATE TABLE IF NOT EXISTS edits.links(
            kind TEXT, source INTEGER, id INTEGER, PRIMARY KEY(kind,source), UNIQUE(kind,id));
        CREATE TABLE IF NOT EXISTS edits.changes(
            kind TEXT, id INTEGER, data TEXT, photo BLOB, PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS edits.hidden(kind TEXT, id INTEGER, PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS edits.state(name TEXT PRIMARY KEY, value INTEGER);
        CREATE TABLE IF NOT EXISTS edits.category_names(name TEXT PRIMARY KEY);
        CREATE TEMP TABLE touched(kind TEXT, id INTEGER, PRIMARY KEY(kind,id));
        CREATE TEMP TRIGGER track_category AFTER INSERT ON main.categories
            BEGIN INSERT OR IGNORE INTO touched VALUES ('categories', NEW.rowid); END;
        DELETE FROM boxes;
        DELETE FROM places;
        DELETE FROM main.sqlite_sequence;
        INSERT INTO main.sqlite_sequence(name,seq) VALUES ('places',0),('boxes',0),('items',0);
    """)
    for table in TABLES:
        for event, ref in [("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")]:
            c.execute(f"""CREATE TEMP TRIGGER track_{event}_{table} AFTER {event} ON {table}
                          BEGIN INSERT OR IGNORE INTO touched VALUES ('{table}', {ref}.id); END""")
    markers.initialize(c, layer=True)
    c.source_version, c.photos = None, {}
    return c


def flatten(c, source):
    """Allocate stable local identities independently of labels or test inserts."""
    mapping = {(k, src): i for k, src, i in c.execute("SELECT kind,source,id FROM links")}
    counters = dict(c.execute("SELECT name,seq FROM main.sqlite_sequence"))
    rows = {k: {} for k in TABLES}
    photos = {}

    def add(kind, obj, **fields):
        source_id = int(obj.id[1:]) if kind == "boxes" else obj.id
        ident = mapping.get((kind, source_id))
        if ident is None:
            counters[kind] += 1
            ident = counters[kind]
            if kind == "boxes" and ident > 99999:
                raise HTTPException(409, "Im Test sind keine freien Kisten-IDs mehr verfügbar.")
            mapping[kind, source_id] = ident
            c.execute("INSERT INTO links VALUES (?,?,?)", (kind, source_id, ident))
        if ident in rows[kind]:
            invalid()
        rows[kind][ident] = dict(name=obj.name, **fields)
        if getattr(obj, "img", -1) != -1:
            # Construct the path from the validated ID, not from input URLs.
            photos[kind, ident] = f"{kind}/{obj.id}/photo?v={obj.rev}"
        return ident

    places = {p.id: add("places", p, prefix=p.prefix, color=p.color) for p in source.places}
    prefixes = {p.id: p.prefix for p in source.places}
    codes = set()
    for b in source.boxes:
        if (b.loc not in places or b.code in codes or b.code.rstrip("0123456789") != prefixes[b.loc]
                or bool(b.stack) != (b.position is not None)):
            invalid()
        codes.add(b.code)
        box = add("boxes", b, place_id=places[b.loc], code=b.code, stack=b.stack, position=b.position)
        for i in b.items:
            add("items", i, box_id=box, quantity=i.n, note=i.note, favorite=int(i.favorite),
                missing=int(i.missing), category=i.category, connector_a=i.connector_a,
                connector_b=i.connector_b, length_cm=i.length_cm)
    return rows, photos


def combine(c, base):
    rows = {kind: {k: v.copy() for k, v in table.items()} for kind, table in base.items()}
    for kind, ident, data in c.execute("SELECT kind,id,data FROM changes"):
        if data is None:
            rows[kind].pop(ident, None)
        else:
            change = json.loads(data)
            if ident in rows[kind]:
                rows[kind][ident].update(change["fields"])
            else:
                # A test-edited object survives removal of its source.
                rows[kind][ident] = change["row"]
    # A new item in a locally hidden box must still appear. Recover the
    # container, or give orphaned test additions a clearly visible home.
    for item in rows["items"].values():
        bid = item["box_id"]
        if bid not in rows["boxes"]:
            rows["boxes"][bid] = base["boxes"].get(bid, dict(
                name="Ehemalige Kiste (Test)", place_id=next(iter(base["places"])),
                code="", stack="", position=None)).copy()
    for box in rows["boxes"].values():
        pid = box["place_id"]
        if pid not in rows["places"]:
            rows["places"][pid] = base["places"].get(pid, dict(
                name=f"Ehemaliger Ort {pid} (Test)", prefix="T", color="")).copy()
    if not rows["places"]:
        rows["places"].update(base["places"])
    return rows


def merge_categories(c, source, base, rows):
    """Keep the incoming catalog in RAM, including names from pre-0.7 items."""
    c.execute("DELETE FROM categories")
    categories.seed(c, source.categories)
    # Break ties by the original item ID, just like the database upgrade.
    # Local IDs depend on box order and can be different from the source IDs.
    assigned = ((item.id, item.category) for box in source.boxes for item in box.items if item.category)
    categories.seed(c, (name for _, name in sorted(assigned)))
    categories.seed(c, (r[0] for r in c.execute("SELECT name FROM edits.category_names")))
    c.execute("DELETE FROM touched WHERE kind='categories'")
    # Newly discovered names here belong to legacy test changes only.
    categories.seed(c, (i["category"] for i in rows["items"].values()))
    names = dict(c.execute("SELECT name_key, name FROM categories"))
    # Compare against a normalized base so a quantity edit never pins a spelling.
    for data in (base, rows):
        for item in data["items"].values():
            token = categories.key(item["category"])
            item["category"] = names[token] if token else ""


def fill(c, rows, rev, photos):
    # A test-only place can be in the bin across a restart, so its prefix
    # may not be present in the new in-memory number series yet.
    c.execute("INSERT OR IGNORE INTO number_series SELECT prefix,0 FROM trash WHERE kind='place'")
    for table in reversed(TABLES):
        c.execute(f"DELETE FROM {table}")
    used_names, prefixes, used_codes = set(), {}, set()
    for pid, row in rows["places"].items():
        name, prefix = row["name"], row["prefix"]
        n = 1
        while key(name) in used_names:
            suffix = f" (Test {n})"
            name = row["name"][:45-len(suffix)] + suffix
            n += 1
        used_names.add(key(name))
        c.execute("INSERT OR IGNORE INTO number_series VALUES (?,0)", (prefix,))
        c.execute("INSERT INTO places(id,rev,name,name_key,prefix,color) VALUES (?,?,?,?,?,?)",
                  (pid, rev, name, key(name), prefix if prefix not in prefixes.values() else None, row["color"]))
        prefixes[pid] = prefix if prefix not in prefixes.values() else db.assign_prefix(c, pid, name)

    for bid, row in rows["boxes"].items():
        pid, code = row["place_id"], row["code"]
        if code in used_codes or code.rstrip("0123456789") != prefixes[pid]:
            code = next(db.free_codes(prefixes[pid], used_codes))
        used_codes.add(code)
        slot = db.stack_slot(c, pid, row["stack"], row["position"]) or db.NO_STACK
        c.execute("""INSERT INTO boxes(id,rev,place_id,code,name,stack,stack_key,position,photo)
                     VALUES (?,?,?,?,?,?,?,?,(SELECT photo FROM changes WHERE kind='boxes' AND id=?))""",
                  (bid, rev, pid, code, row["name"], *slot, bid))

    c.executemany("""INSERT INTO items(id,rev,box_id,name,quantity,note,favorite,missing,category,
                     connector_a,connector_b,length_cm) VALUES (:id,:rev,:box_id,:name,:quantity,
                     :note,:favorite,:missing,:category,:connector_a,:connector_b,:length_cm)""",
                  (dict(row, id=ident, rev=rev) for ident, row in rows["items"].items()))
    markers.reconcile(c, photos)
    c.execute("DELETE FROM touched WHERE kind!='categories'")


def persist(c, base):
    for kind, ident in c.execute("SELECT kind,id FROM touched"):
        if kind == "categories":
            c.execute("INSERT OR IGNORE INTO edits.category_names SELECT name FROM categories WHERE rowid=?",
                      (ident,))
            continue
        row = c.execute(f"SELECT * FROM {kind} WHERE id=?", (ident,)).fetchone()
        data = photo = None
        if row:
            values = {k: row[k] for k in row.keys() if k not in
                      ("id", "rev", "name_key", "stack_key", "photo")}
            original = base[kind].get(ident, {})
            diff = {k: v for k, v in values.items() if k not in original or original[k] != v}
            # Paired fields must be applied together, including explicit clears.
            for pair in (("stack", "position"), ("place_id", "code"), ("name", "prefix")):
                if pair[1] in values and diff.keys() & set(pair):
                    diff.update({k: values[k] for k in pair})
            if kind == "boxes":
                photo = row["photo"]
            if not diff and not c.execute("SELECT 1 FROM hidden WHERE kind=? AND id=?",
                                           (kind, ident)).fetchone():
                # Undoing the last difference gives control back to the source.
                c.execute("DELETE FROM changes WHERE kind=? AND id=?", (kind, ident))
                continue
            data = json.dumps({"row": values, "fields": diff})
        elif kind == "items":
            c.execute("DELETE FROM item_photos WHERE item_id=?", (ident,))
        if not row and not c.execute("SELECT 1 FROM links WHERE kind=? AND id=?", (kind, ident)).fetchone():
            c.execute("DELETE FROM changes WHERE kind=? AND id=?", (kind, ident))
            continue
        c.execute("INSERT OR REPLACE INTO changes VALUES (?,?,?,?)", (kind, ident, data, photo))
    c.execute("DELETE FROM touched")
    c.execute("INSERT OR REPLACE INTO state SELECT name,seq FROM main.sqlite_sequence")
    c.execute("INSERT OR REPLACE INTO state VALUES ('version',?)", (db.version(c),))


class Mirror:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.c = working_copy(path)
        self.source = None
        self.base = None
        state = dict(self.c.execute("SELECT name,value FROM state"))
        self.c.execute("UPDATE inventory SET version=?", (state.get("version", 1),))
        for kind in TABLES:
            self.c.execute("UPDATE main.sqlite_sequence SET seq=? WHERE name=?", (state.get(kind, 0), kind))
        self.cleanup()

    @contextmanager
    def transaction(self, *, write=False, internal=False):
        with self.lock:
            c = self.c
            if self.source is None and not internal:
                raise HTTPException(428, "Bitte lade den Hauptbestand erneut.")
            with c:
                c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                previous = db.version(c) if write and not internal else None
                yield c
                # A marker-only edit changes the inventory version without
                # touching any of the rows in the in-memory source.
                if previous is not None and (db.version(c) != previous or c.execute("SELECT 1 FROM touched").fetchone()):
                    persist(c, self.base)

    def sync(self, source, reset=None):
        with self.lock:
            saved = self.c.execute("SELECT value FROM state WHERE name='source'").fetchone()
            older = saved and source.version < saved[0]
            if reset is None:
                if older:
                    raise HTTPException(409, "Der Hauptbestand ist älter als der letzte Abruf. "
                                        "Wurde eine Sicherung wiederhergestellt?",
                                        headers={"X-Sortlist-Reconnect": str(db.version(self.c))})
                if self.source and source.version == self.source.version:
                    return db.snapshot(self.c)
            elif source is not self.source and not older:
                raise HTTPException(409, "Die Haupt-App ist wieder aktuell. Bitte neu laden.")
            with self.transaction(write=True, internal=True) as c:
                if reset is not None:
                    if reset != f'"{db.version(c)}"':
                        raise HTTPException(412, "Der Testbestand hat sich geändert. Bitte neu laden.")
                    if older:
                        # Keep sequence high-water marks so old test labels cannot
                        # open an unrelated box in a restored inventory.
                        c.execute("DELETE FROM links")
                    for table in ("changes", "item_photos", "hidden", "trash", "category_names", "box_markers"):
                        c.execute(f"DELETE FROM {table}")
                base, photos = flatten(c, source)
                rev = db.version(c) + 1
                rows = combine(c, base)
                merge_categories(c, source, base, rows)
                fill(c, rows, rev, photos)
                c.execute("UPDATE inventory SET version=?", (rev,))
                c.execute("INSERT OR REPLACE INTO state VALUES ('source',?)", (source.version,))
                persist(c, base)
            self.base, self.source = base, source
            c.source_version, c.photos = source.version, photos
            return db.snapshot(c)

    def reset(self, revision):
        with self.lock:
            if self.source is None:
                raise HTTPException(428, "Bitte lade den Hauptbestand erneut.")
            return {"inventory": self.sync(self.source, revision)}

    def cleanup(self):
        with self.transaction(write=True, internal=True) as c:
            trash.purge(c)

    async def cleanup_loop(self):
        while True:
            await asyncio.sleep(3600)
            try:
                await asyncio.to_thread(self.cleanup)
            except sqlite3.Error:
                logging.getLogger(__name__).exception("Sortlist konnte den Test-Papierkorb nicht bereinigen.")

    def close(self):
        with self.lock:
            self.c.close()
