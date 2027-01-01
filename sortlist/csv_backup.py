"""Portable Sortlist CSV v1. Keep this contract independent of app and DB versions."""

import csv
import io
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict

from fastapi import HTTPException

from . import categories, database as db

MAX_CSV = 8 * 1024 * 1024
HEADER = ("Version", "Lagerort", "Kistennummer", "Kistenname", "Name", "Menge", "Notiz",
          "Kategorie", "Favorit", "Vermisst", "AnschlussA", "AnschlussB", "LaengeCm", "Kuerzel")
ITEM_COLUMNS = "box_id, name, quantity, note, category, favorite, missing, connector_a, connector_b, length_cm"


def _protect(value):
    # Escape an existing leading apostrophe as well so decoding stays reversible.
    return (value.startswith(("'", "\t", "\r", "\n")) or
            value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")))


def _encode(value):
    if isinstance(value, str):
        if "\0" in value:
            raise HTTPException(422, "Ein Text enthält ein ungültiges Nullzeichen.")
        if _protect(value):
            return "'" + value
    return value


def export_csv(conn) -> bytes:
    return _write(conn.execute("""
        SELECT p.name, b.code, b.name, i.name, i.quantity, i.note, i.category,
               i.favorite, i.missing, i.connector_a, i.connector_b, i.length_cm, p.prefix
        FROM places p LEFT JOIN boxes b ON b.place_id = p.id LEFT JOIN items i ON i.box_id = b.id
        ORDER BY p.id, b.id, i.id
    """))


def export_source(source) -> bytes:
    """Export the unmodified read-only source, independent of test edits."""
    def rows():
        by_location = defaultdict(list)
        for box in source.boxes:
            by_location[box.loc].append(box)
        for place in source.places:
            boxes = by_location.pop(place.id, ())
            if not boxes:
                yield (place.name, *("",) * 11, place.prefix)
            for box in boxes:
                if not box.items:
                    yield (place.name, box.code, box.name, *("",) * 9, place.prefix)
                for item in box.items:
                    yield (place.name, box.code, box.name, item.name, item.n, item.note, item.category,
                           int(item.favorite), int(item.missing), item.connector_a, item.connector_b,
                           item.length_cm, place.prefix)
        if by_location:
            raise HTTPException(422, "Eine Kiste hat keinen zugehörigen Lagerort.")

    return _write(rows())


def _write(rows):
    output = io.BytesIO()
    with io.TextIOWrapper(output, encoding="utf-8-sig", newline="", write_through=True) as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(HEADER)
        found = False
        for row in rows:
            found = True
            writer.writerow(["1", *map(_encode, row)])
            if output.tell() > MAX_CSV:
                raise HTTPException(413, "Die CSV ist größer als 8 MiB. Bitte sichere die gesamte App.")
        if not found:
            raise HTTPException(422, "Es gibt keine Lagerorte zum Sichern.")
        return output.getvalue()


def _rows(data):
    if len(data) > MAX_CSV:
        raise HTTPException(413, "Die CSV darf höchstens 8 MiB groß sein.")
    try:
        stream = io.StringIO(data.decode("utf-8-sig"), newline="")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Bitte wähle eine CSV in UTF-8.") from exc
    reader = csv.reader(stream, delimiter=";", strict=True)
    try:
        if next(reader, None) != list(HEADER):
            raise HTTPException(422, "Die Kopfzeile entspricht nicht Sortlist CSV v1.")
        found = False
        for row in reader:
            if len(row) != len(HEADER) or row[0] != "1":
                raise HTTPException(422, f"Zeile {reader.line_num} hat eine falsche Version oder Spaltenzahl.")
            found = True
            yield reader.line_num, row[1:]
        if not found:
            raise HTTPException(422, "Die Datei enthält keine Bestandsdaten.")
    except csv.Error as exc:
        raise HTTPException(422, f"CSV-Fehler in Zeile {reader.line_num}.") from exc


def _parse(line, values):
    def text(value, limit, required=False):
        if value.startswith("'") and _protect(value[1:]):
            value = value[1:]
        if "\0" in value or len(value) > limit or (required and not value.strip()):
            raise HTTPException(422, f"Ein Text in Zeile {line} ist leer, ungültig oder zu lang.")
        return value

    def number(value, lower, upper):
        if not value:
            return None
        if not re.fullmatch(r"[0-9]{1,6}", value) or not lower <= int(value) <= upper:
            raise HTTPException(422, f"Ungültige Menge oder Kabellänge in Zeile {line}.")
        return int(value)

    place, code, box, name, amount, note, category, favorite, missing, a, b, length, prefix = values
    place = text(place, 45, True)
    if not re.fullmatch(r"[A-Z]{1,16}", prefix):
        raise HTTPException(422, f"Ungültiges Lagerortkürzel in Zeile {line}.")
    if code:
        if len(code) > 18 or not re.fullmatch(prefix + r"(?:0[1-9]|[1-9][0-9]{1,4})", code):
            raise HTTPException(422, f"Ungültige Kistennummer in Zeile {line}.")
    elif box or name:
        raise HTTPException(422, f"In Zeile {line} fehlt die Kistennummer.")
    item = None
    if name:
        if favorite not in ("0", "1") or missing not in ("0", "1"):
            raise HTTPException(422, f"Favorit und Vermisst benötigen 0 oder 1 in Zeile {line}.")
        item = (text(name, 100, True), number(amount, 0, 99999), text(note, 200), text(category, 45),
                int(favorite), int(missing), text(a, 40), text(b, 40), number(length, 1, 999999))
    elif any(values[4:-1]):
        raise HTTPException(422, f"Der Gegenstandsname in Zeile {line} fehlt.")
    return place, prefix, code, text(box, 55), item


def _untouched(conn):
    # The ten blank installation templates are not part of a restored inventory.
    if db.version(conn) != 1 or conn.execute("SELECT 1 FROM items LIMIT 1").fetchone():
        return False
    if conn.execute("SELECT 1 FROM trash LIMIT 1").fetchone():
        return False
    places = conn.execute("SELECT id, name, prefix, color, rev FROM places")
    if list(map(tuple, places)) != [(1, "Keller", "K", "", 1)]:
        return False
    boxes = conn.execute("SELECT id, code, name, stack, photo IS NULL, rev FROM boxes ORDER BY id")
    return list(map(tuple, boxes)) == [(i, f"K{i:02d}", "", "", 1, 1) for i in range(1, 11)]


def _apply(conn, data):
    starter = _untouched(conn) and data != export_csv(conn)
    if starter:
        conn.execute("DELETE FROM boxes")
        conn.execute("DELETE FROM places")
    result = {"places": 0, "boxes": 0, "items": 0, "skipped": 0, "starter": starter}
    places = {key: (pid, prefix) for key, pid, prefix in conn.execute("SELECT name_key,id,prefix FROM places")}
    boxes = {code: (bid, pid, name) for code, bid, pid, name in conn.execute("SELECT code,id,place_id,name FROM boxes")}
    # Match each existing occurrence at most once. Two equal rows can be intentional.
    existing = Counter(map(tuple, conn.execute(f"SELECT {ITEM_COLUMNS} FROM items")))
    for line, values in _rows(data):
        place, prefix, code, box, item = _parse(line, values)
        key = unicodedata.normalize("NFC", place.casefold())
        if key not in places:
            conn.execute("INSERT OR IGNORE INTO number_series(prefix,last) VALUES (?,0)", (prefix,))
            try:
                new = conn.execute("INSERT INTO places(name,name_key,prefix) VALUES (?,?,?)", (place, key, prefix))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, f"Zeile {line} verwendet ein bereits vergebenes Lagerortkürzel.") from exc
            places[key] = (new.lastrowid, prefix)
            result["places"] += 1
        pid, assigned = places[key]
        if assigned != prefix:
            raise HTTPException(409, f"Das Kürzel in Zeile {line} passt nicht zum vorhandenen Lagerort.")
        if not code:
            continue
        if code not in boxes:
            try:
                new = conn.execute("INSERT INTO boxes(place_id,code,name) VALUES (?,?,?)", (pid, code, box))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, f"Keine freien Kisten-IDs mehr für Zeile {line}.") from exc
            boxes[code] = (new.lastrowid, pid, box)
            result["boxes"] += 1
        bid, location, title = boxes[code]
        if (location, title) != (pid, box):
            raise HTTPException(409, f"Die Kiste {code} in Zeile {line} hat einen anderen Ort oder Namen.")
        if item is not None:
            # Compare with the saved name before matching existing occurrences.
            row = (bid, *item[:3], categories.ensure(conn, item[3]), *item[4:])
            if existing[row]:
                existing[row] -= 1
                result["skipped"] += 1
            else:
                conn.execute(f"INSERT INTO items({ITEM_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?)", row)
                result["items"] += 1
    return result


def import_csv(conn, data: bytes, *, preview: bool) -> dict:
    """Use one caller-owned write transaction. Preview executes the same checks."""
    conn.execute("SAVEPOINT csv_import")
    try:
        result = _apply(conn, data)
    except Exception:
        conn.execute("ROLLBACK TO csv_import")
        raise
    else:
        if preview:
            conn.execute("ROLLBACK TO csv_import")
        return result
    finally:
        conn.execute("RELEASE csv_import")
