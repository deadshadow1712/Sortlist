"""HTTP API and same-origin web UI. The Supervisor authenticates ingress sessions."""

import asyncio
import base64
import binascii
import hashlib
import io
import re
import sqlite3
import unicodedata
from contextlib import asynccontextmanager, suppress
from functools import partial
from itertools import islice
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from . import database as db
from . import markers
from . import backups, categories, csv_backup, trash
from .mirror import Mirror, Source

WWW = Path(__file__).with_name("www")
SUPERVISOR = "172.30.32.2"
MAX_BODY = 1024 * 1024
MAX_ID = 2**53 - 1
JPEG_PREFIX = "data:image/jpeg;base64,"
ITEM_DETAILS = ("favorite", "missing", "category", "connector_a", "connector_b", "length_cm")


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Category(Form):
    name: str = Field(min_length=1, max_length=45, pattern=r"^[^\x00]+$")


class Place(Form):
    name: str = Field(min_length=1, max_length=45)
    color: Literal["", "blue", "teal", "green", "yellow", "orange", "red", "purple", "pink"] = ""


class PhotoForm(Form):
    img: str | Annotated[int, Field(ge=-1, le=-1)] | None = None


BoxName = Annotated[str, Field(max_length=55)]
LabelCode = Annotated[str, Field(pattern=r"^[A-Z]+(?:0[1-9]|[1-9][0-9]{1,4})$", max_length=18)]


class Box(PhotoForm):
    name: BoxName
    loc: int = Field(ge=1, le=MAX_ID)
    stack: str = Field(default="", max_length=45)
    position: Annotated[int, Field(ge=1, le=999)] | None = None


class NewBox(Box):
    code: LabelCode | None = None


class BoxBatch(Form):
    loc: int = Field(ge=1, le=MAX_ID)
    next_code: LabelCode
    codes: list[LabelCode] | None = Field(default=None, min_length=2, max_length=100)
    names: list[BoxName] = Field(min_length=2, max_length=100)


Quantity = Annotated[int, Field(ge=0, le=99999)] | None


class Item(PhotoForm):
    box: str
    name: str = Field(min_length=1, max_length=100)
    n: Quantity
    note: str = Field(default="", max_length=200)
    favorite: bool = False
    missing: bool = False
    category: str = Field(default="", max_length=45, pattern=r"^[^\x00]*$")
    connector_a: str = Field(default="", max_length=40)
    connector_b: str = Field(default="", max_length=40)
    length_cm: Annotated[int, Field(ge=1, le=999999)] | None = None


class NewItem(Item):
    n: Quantity = 1


class MoveEntry(Form):
    id: int = Field(ge=1, le=MAX_ID)
    rev: int = Field(ge=1, le=MAX_ID)


class MoveItems(Form):
    source: str
    target: str
    items: list[MoveEntry] = Field(min_length=1, max_length=1000)


class Favorite(Form):
    favorite: bool


class Adjustment(Form):
    delta: int = Field(ge=-1, le=1)


class ConfirmRestore(Form):
    confirm: bool


class Restore(Form):
    box: str | None = None
    loc: Annotated[int, Field(ge=1, le=MAX_ID)] | None = None


def number(code):
    if not re.fullmatch(r"K(?:0[1-9]|[1-9][0-9]{1,4})", code):
        raise HTTPException(422, "Ungültige Kistennummer.")
    return int(code[1:])


def jpeg_bytes(pixels, quality):
    output = io.BytesIO()
    pixels.save(output, "JPEG", quality=quality)
    return output.getvalue()


def photo_bytes(value, *, thumbnail=False):
    if value is None or value == -1:
        return None, None
    if not value.startswith(JPEG_PREFIX):
        raise HTTPException(422, "Bitte wähle ein JPEG-Foto.")
    try:
        raw = base64.b64decode(value[len(JPEG_PREFIX):], validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
            if max(image.size) > 1024:
                raise HTTPException(422, "Das Foto darf höchstens 1024 Pixel pro Seite haben.")
            # Apply orientation before stripping EXIF, location and comments.
            pixels = ImageOps.exif_transpose(image).convert("RGB")
            pixels.info.clear()
            photo = jpeg_bytes(pixels, 88)
            if not thumbnail:
                return photo, None
            pixels.thumbnail((160, 160), Image.Resampling.LANCZOS)
            return photo, jpeg_bytes(pixels, 80)
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError) as error:
        raise HTTPException(422, "Das Foto konnte nicht gelesen werden.") from error


def save_item_photo(conn, item_id, photo, thumb):
    if photo is None:
        conn.execute("DELETE FROM item_photos WHERE item_id=?", (item_id,))
    else:
        conn.execute("INSERT OR REPLACE INTO item_photos(item_id, photo, thumb) VALUES (?,?,?)",
                     (item_id, photo, thumb))


def require_revision(if_match: Annotated[str | None, Header(description='Version des Eintrags, z. B. "1"')] = None):
    if if_match is None:
        raise HTTPException(428, "Die Version des Eintrags fehlt.")
    return if_match


Revision = Annotated[str, Depends(require_revision)]


def ensure_record(conn, table, key, expected=None):
    """Table names come only from the fixed routes below."""
    if not 1 <= key <= MAX_ID:
        raise HTTPException(404, "Eintrag nicht gefunden.")
    row = conn.execute(f"SELECT rev FROM {table} WHERE id = ?", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Dieser Eintrag ist nicht mehr vorhanden.")
    if expected is not None and expected != f'"{row["rev"]}"':
        raise HTTPException(412, "Der Eintrag wurde inzwischen geändert.")


def place_key(conn, name, exclude_id=None):
    key = unicodedata.normalize("NFC", name.casefold())
    row = conn.execute("SELECT id FROM places WHERE name_key = ?", (key,)).fetchone()
    if row and row["id"] != exclude_id:
        raise HTTPException(409, "Dieser Lagerort existiert bereits.")
    return key


def checked_slot(conn, box, exclude=0):
    if bool(box.stack) != (box.position is not None):
        raise HTTPException(422, "Gib den Stapel und die Position zusammen an.")
    slot = db.stack_slot(conn, box.loc, box.stack, box.position, exclude)
    if slot is None:
        raise HTTPException(409, "Diese Position im Stapel ist bereits belegt. Wähle eine andere.")
    return slot


def insert_boxes(conn, loc, names, *, requested=None, next_code=None, preview=None, photo=None, slot=db.NO_STACK):
    ensure_record(conn, "places", loc)
    last = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='boxes'").fetchone()[0]
    if last + len(names) > 99999:
        raise HTTPException(409, "Für diese Anzahl sind nicht mehr genug Kistennummern frei.")
    prefix, used = db.place_codes(conn, loc)
    if requested is not None:
        if requested.rstrip("0123456789") != prefix:
            raise HTTPException(409, "Das Kürzel passt nicht zum Lagerort. Bitte lade den Bestand neu.")
        if requested in used:
            raise HTTPException(409, f"{requested} ist bereits vergeben. Wähle eine andere Nummer.")
        codes = [requested]
    else:
        codes = list(islice(db.free_codes(prefix, used), len(names)))
        # A later gap may change even if the first number is still free.
        if (next_code is not None and codes[0] != next_code) or (preview is not None and codes != preview):
            raise HTTPException(409, "Die freien Kistennummern haben sich geändert. Bitte lade den Bestand neu.")
    ids = []
    for name, code in zip(names, codes, strict=True):
        cursor = conn.execute("INSERT INTO boxes(name,place_id,photo,code,stack,stack_key,position) "
                              "VALUES (?,?,?,?,?,?,?)", (name, loc, photo, code, *slot))
        ids.append(db.box_code(cursor.lastrowid))
    return ids


def browser_headers():
    # The test build rewrites the module versions. Only the shipped import map
    # may run inline, with the exact whitespace the browser sees.
    html = (WWW / "index.html").read_text(encoding="utf-8")
    imports, = re.findall(r'<script type="importmap">(.*?)</script>', html, re.DOTALL)
    digest = base64.b64encode(hashlib.sha256(imports.encode()).digest()).decode()
    return {
        "Content-Security-Policy": (
            "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'; "
            f"script-src 'self' 'sha256-{digest}'; style-src 'self'; font-src 'self'; "
            "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; worker-src 'none'"
        ),
        "Cross-Origin-Resource-Policy": "same-origin",
        "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    }


def create_app(db_path: Path, *, ingress: bool = True, test_mode: bool | None = None):
    # The marker is generated only for ha-test. Neither a URL parameter nor
    # a request header can turn the production server into a test channel.
    if test_mode is None:
        test_mode = (WWW / "test-channel").is_file()
    db.initialize(db_path)
    mirror = Mirror(db_path.with_name("test-changes.sqlite3")) if test_mode else None
    stores = [backups.Backups(db_path)]
    if mirror:
        stores.append(backups.Backups(db_path.with_name("test-changes.sqlite3"), mirror))
    return build_app(db_path, ingress, mirror, stores)


def build_app(db_path, ingress, mirror, stores, *, layer=False):
    store = stores[1 if layer else 0]
    transaction = mirror.transaction if layer else partial(db.transaction, db_path)
    headers = browser_headers()
    next_cleanup = trash.cleanup(db_path) if not layer else None

    @asynccontextmanager
    async def lifespan(app):
        tasks = [asyncio.create_task(trash.cleanup_loop(db_path, next_cleanup))]
        tasks.append(asyncio.create_task(backups.schedule(stores)))
        if mirror:
            tasks.append(asyncio.create_task(mirror.cleanup_loop()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if mirror:
                mirror.close()

    app = FastAPI(title="Sortlist", version="0.7.0", docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json", redirect_slashes=False, lifespan=lifespan)

    def api_path(request):
        path = request.scope["path"].removeprefix(request.scope.get("root_path", ""))
        return path.removeprefix("/mirror") if path.startswith("/mirror/api/") else path

    def reject_request(request: Request) -> Response | None:
        # Uvicorn runs with proxy_headers=False. Do not trust forwarded IP headers.
        allowed = {SUPERVISOR} if ingress else {"127.0.0.1", "::1"}
        if not request.client or request.client.host not in allowed:
            return Response(status_code=403)
        if not ingress and request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            return Response(status_code=403)
        # A sibling site is not the HA origin. Older clients may omit Fetch
        # Metadata, so keep the JSON checks and do not enable CORS.
        site = request.headers.get("sec-fetch-site")
        if api_path(request).startswith("/api/") and site in {"same-site", "cross-site"}:
            return Response(status_code=403)
        if request.method in {"POST", "PUT", "DELETE"}:
            mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
            path = api_path(request)
            csv = path in ("/api/csv/preview", "/api/csv/import")
            large = csv or (mirror and path in ("/api/source", "/api/reconnect"))
            expected = "text/csv" if csv else "application/json"
            if request.method != "DELETE" and mime != expected:
                return JSONResponse({"detail": "CSV erwartet." if csv else "JSON erwartet."}, status_code=415)
            # Do not let an unbounded payload reach the JSON parser.
            size = request.headers.get("content-length", "")
            if not size and request.method != "DELETE":
                return JSONResponse({"detail": "Größenangabe fehlt."}, status_code=411)
            if size and (len(size) > 10 or not size.isascii() or not size.isdigit()
                         or int(size) > (csv_backup.MAX_CSV if large else MAX_BODY)):
                return JSONResponse({"detail": "Die Datei ist zu groß." if large else "Das Foto ist zu groß."}, status_code=413)
        return None

    @app.middleware("http")
    async def guard(request: Request, call_next):
        response = reject_request(request)
        if response is None:
            response = await call_next(request)
        response.headers.update(headers)
        private = api_path(request).startswith("/api/") or response.status_code >= 400
        response.headers["Cache-Control"] = "no-store" if private else "no-cache"
        return response

    @app.exception_handler(RequestValidationError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": "Bitte prüfe die Eingaben und die Stückzahl."}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def db_error(request, exc):
        return JSONResponse({"detail": "Datenbank nicht verfügbar. Bitte erneut laden."}, status_code=503)

    if layer:
        @app.post("/api/source")
        def source(data: Source):
            return mirror.sync(data)

        @app.post("/api/reconnect")
        def reconnect(data: Source, revision: Revision):
            return mirror.sync(data, reset=revision)

        @app.get("/api/csv/source")
        def csv_source():
            with transaction():
                return Response(csv_backup.export_source(mirror.source), media_type="text/csv",
                                headers={"Content-Disposition": 'attachment; filename="Sortlist-Hauptbestand.csv"'})

        @app.post("/api/reset")
        def reset(revision: Revision):
            return mirror.reset(revision)

    @app.get("/api/backups")
    def list_backups():
        return store.listing()

    @app.post("/api/backups")
    def manual_backup():
        return store.listing(create=True)

    @app.get("/api/backups/{ident}")
    def download_backup(ident: str):
        return store.download(ident)

    @app.post("/api/backups/{ident}/restore")
    def restore_backup(ident: str, confirmation: ConfirmRestore, revision: Revision):
        if not confirmation.confirm:
            raise HTTPException(422, "Bitte bestätige die Wiederherstellung.")
        return store.restore(ident, revision)

    @app.get("/api/export.{format}")
    def export_inventory(format: Literal["pdf", "xlsx"]):
        from . import reports
        with transaction() as conn:
            data = db.snapshot(conn)
        if format == "pdf":
            content = reports.pdf(data, test=mirror is not None)
            mime = "application/pdf"
        else:
            content = reports.xlsx(data, test=mirror is not None)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return Response(content, media_type=mime,
                        headers={"Content-Disposition": f'attachment; filename="Sortlist-Inventar.{format}"'})

    @app.get("/api/csv")
    def csv_download():
        with transaction() as conn:
            data = csv_backup.export_csv(conn)
        return Response(data, media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="Sortlist.csv"'})

    def csv_read(raw, revision=None):
        with transaction(write=True) as conn:
            preview = revision is None
            if not preview and revision != f'"{db.version(conn)}"':
                raise HTTPException(412, "Der Bestand hat sich geändert. Bitte prüfe die Datei erneut.")
            result = csv_backup.import_csv(conn, raw, preview=preview)
            if not preview:
                changed = any(result[k] for k in ("places", "boxes", "items"))
                result["inventory"] = db.changed_snapshot(conn) if changed else db.snapshot(conn)
            return dict(result, version=db.version(conn))

    @app.post("/api/csv/preview")
    async def csv_preview(request: Request):
        return await asyncio.to_thread(csv_read, await request.body())

    @app.post("/api/csv/import")
    async def csv_import(request: Request, revision: Revision):
        return await asyncio.to_thread(csv_read, await request.body(), revision)

    @app.get("/api/inventory")
    def inventory(response: Response, if_none_match: Annotated[str | None, Header()] = None):
        with transaction() as conn:
            etag = f'"{db.version(conn)}"'
            if if_none_match == etag:
                return Response(status_code=304, headers={"ETag": etag})
            response.headers["ETag"] = etag
            return db.snapshot(conn)

    @app.get("/api/boxes/{code}/markers")
    def box_markers(code: str):
        key = number(code)
        with transaction() as conn:
            ensure_record(conn, "boxes", key)
            return {"version": db.version(conn), "markers": markers.read(conn, key)}

    @app.put("/api/boxes/{code}/markers")
    def replace_markers(code: str, data: markers.Positions, revision: Revision):
        key = number(code)
        with transaction(write=True) as conn:
            ensure_record(conn, "boxes", key)
            if revision != f'"{db.version(conn)}"':
                raise HTTPException(412, "Der Bestand hat sich geändert. Bitte öffne die Draufsicht erneut.")
            markers.replace(conn, key, data.markers)
            return db.result(conn, code)

    @app.get("/api/boxes/{code}/photo")
    def photo(code: str):
        with transaction() as conn:
            row = conn.execute("SELECT photo FROM boxes WHERE id = ?", (number(code),)).fetchone()
            if not row or row["photo"] is None:
                raise HTTPException(404, "Kein Foto vorhanden.")
            return Response(row["photo"], media_type="image/jpeg")

    @app.get("/api/items/{item_id}/photo")
    def item_photo(item_id: int, thumbnail: bool = False):
        if not 1 <= item_id <= MAX_ID:
            raise HTTPException(404, "Eintrag nicht gefunden.")
        query = ("SELECT thumb FROM item_photos WHERE item_id=?" if thumbnail
                 else "SELECT photo FROM item_photos WHERE item_id=?")
        with transaction() as conn:
            row = conn.execute(query, (item_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Kein Foto vorhanden.")
            return Response(row[0], media_type="image/jpeg")

    @app.post("/api/places")
    def add_place(place: Place):
        with transaction(write=True) as conn:
            key = place_key(conn, place.name)
            cursor = conn.execute("INSERT INTO places(name,name_key,color) VALUES (?,?,?)",
                                  (place.name, key, place.color))
            db.assign_prefix(conn, cursor.lastrowid, place.name)
            return db.result(conn, cursor.lastrowid)

    @app.put("/api/places/{place_id}")
    def edit_place(place_id: int, place: Place, revision: Revision):
        with transaction(write=True) as conn:
            ensure_record(conn, "places", place_id, revision)
            key = place_key(conn, place.name, place_id)
            old_name, prefix, color = conn.execute("SELECT name,prefix,color FROM places WHERE id=?",
                                                   (place_id,)).fetchone()
            if db.initials(place.name) != db.initials(old_name):
                new_prefix = db.assign_prefix(conn, place_id, place.name)
                if new_prefix != prefix:
                    db.renumber(conn, place_id)
                    conn.execute("UPDATE boxes SET rev=rev+1 WHERE place_id=?", (place_id,))
            if "color" in place.model_fields_set:
                color = place.color
            conn.execute("UPDATE places SET name=?, name_key=?, color=?, rev=rev+1 WHERE id=?",
                         (place.name, key, color, place_id))
            return db.result(conn, place_id)

    @app.delete("/api/places/{place_id}")
    def delete_place(place_id: int, revision: Revision):
        with transaction(write=True) as conn:
            ensure_record(conn, "places", place_id, revision)
            if conn.execute("SELECT count(*) FROM places").fetchone()[0] == 1:
                raise HTTPException(409, "Ein Lagerort muss erhalten bleiben.")
            if conn.execute("SELECT 1 FROM boxes WHERE place_id=?", (place_id,)).fetchone():
                raise HTTPException(409, "An diesem Ort stehen noch Kisten.")
            return trash.archive(conn, "place", place_id)

    @app.post("/api/boxes")
    def add_box(box: NewBox):
        photo, _ = photo_bytes(box.img)
        with transaction(write=True) as conn:
            box_id, = insert_boxes(conn, box.loc, [box.name], requested=box.code, photo=photo,
                                   slot=checked_slot(conn, box))
            return db.result(conn, box_id)

    @app.post("/api/boxes/batch")
    def add_boxes(batch: BoxBatch):
        with transaction(write=True) as conn:
            ids = insert_boxes(conn, batch.loc, batch.names, next_code=batch.next_code, preview=batch.codes)
            return {"ids": ids, "inventory": db.changed_snapshot(conn)}

    @app.put("/api/boxes/{code}")
    def edit_box(code: str, box: Box, revision: Revision):
        key = number(code)
        photo, _ = photo_bytes(box.img)
        with transaction(write=True) as conn:
            ensure_record(conn, "boxes", key, revision)
            ensure_record(conn, "places", box.loc)
            old_place, *slot = conn.execute("SELECT place_id,stack,stack_key,position FROM boxes WHERE id=?",
                                            (key,)).fetchone()
            if old_place != box.loc:
                conn.execute("UPDATE boxes SET code=? WHERE id=?", (db.allocate_code(conn, box.loc), key))
            # A stack belongs to its place. Only keep omitted slots at the same place.
            if old_place != box.loc or {"stack", "position"} & box.model_fields_set:
                slot = checked_slot(conn, box, key)
            conn.execute("UPDATE boxes SET name=?, place_id=?, stack=?, stack_key=?, position=?, rev=rev+1 "
                         "WHERE id=?", (box.name, box.loc, *slot, key))
            if box.img is not None:
                if layer:
                    conn.hide_photo("boxes", key)
                conn.execute("DELETE FROM box_markers WHERE box_id=?", (key,))
                conn.execute("UPDATE boxes SET photo=? WHERE id=?", (photo, key))
            return db.result(conn, code)

    @app.delete("/api/boxes/{code}")
    def delete_box(code: str, revision: Revision):
        key = number(code)
        with transaction(write=True) as conn:
            ensure_record(conn, "boxes", key, revision)
            if conn.execute("SELECT 1 FROM items WHERE box_id=?", (key,)).fetchone():
                raise HTTPException(409, "Die Kiste enthält noch Gegenstände.")
            return trash.archive(conn, "box", key)

    @app.post("/api/categories")
    def add_category(category: Category):
        with transaction(write=True) as conn:
            name, created = categories.register(conn, category.name)
            if created:
                return db.result(conn, name)
            return {"id": name, "inventory": db.snapshot(conn)}

    @app.post("/api/items")
    def add_item(item: NewItem):
        key = number(item.box)
        photo, thumb = photo_bytes(item.img, thumbnail=True)
        with transaction(write=True) as conn:
            ensure_record(conn, "boxes", key)
            cursor = conn.execute(
                "INSERT INTO items(box_id, name, quantity, note, favorite, missing, category, "
                "connector_a, connector_b, length_cm) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (key, item.name, item.n, item.note, item.favorite, item.missing, categories.ensure(conn, item.category),
                 item.connector_a, item.connector_b, item.length_cm),
            )
            if photo is not None:
                save_item_photo(conn, cursor.lastrowid, photo, thumb)
            return db.result(conn, cursor.lastrowid)

    @app.post("/api/items/move")
    def move_items(move: MoveItems):
        source, target = number(move.source), number(move.target)
        if source == target:
            raise HTTPException(422, "Wähle eine andere Zielkiste.")
        if len({item.id for item in move.items}) != len(move.items):
            raise HTTPException(422, "Ein Gegenstand wurde mehrfach ausgewählt.")
        with transaction(write=True) as conn:
            ensure_record(conn, "boxes", source)
            ensure_record(conn, "boxes", target)
            # A stale or moved entry aborts the whole transaction, including earlier rows.
            moved = conn.executemany("UPDATE items SET box_id=?, rev=rev+1 WHERE id=? AND box_id=? AND rev=?",
                                     ((target, item.id, source, item.rev) for item in move.items))
            if moved.rowcount != len(move.items):
                raise HTTPException(412, "Die Auswahl hat sich geändert. Es wurde nichts umgepackt.")
            conn.executemany("DELETE FROM box_markers WHERE item_id=?", ((i.id,) for i in move.items))
            return db.result(conn, move.target)

    @app.put("/api/items/{item_id}")
    def edit_item(item_id: int, item: Item, revision: Revision):
        key = number(item.box)
        photo, thumb = photo_bytes(item.img, thumbnail=True)
        with transaction(write=True) as conn:
            ensure_record(conn, "items", item_id, revision)
            ensure_record(conn, "boxes", key)
            # Older clients omit these fields. An explicit null clears the length.
            fields = [name for name in ITEM_DETAILS if name in item.model_fields_set]
            if "category" in fields:
                item.category = categories.ensure(conn, item.category)
            extra = "".join(f", {name}=?" for name in fields)
            conn.execute(
                f"UPDATE items SET box_id=?, name=?, quantity=?, note=?, rev=rev+1{extra} WHERE id=?",
                (key, item.name, item.n, item.note, *(getattr(item, name) for name in fields), item_id),
            )
            conn.execute("DELETE FROM box_markers WHERE item_id=? AND box_id<>?", (item_id, key))
            if item.img is not None:
                if layer:
                    conn.hide_photo("items", item_id)
                save_item_photo(conn, item_id, photo, thumb)
            return db.result(conn, item_id)

    @app.put("/api/items/{item_id}/favorite")
    def set_favorite(item_id: int, change: Favorite, revision: Revision):
        with transaction(write=True) as conn:
            ensure_record(conn, "items", item_id, revision)
            conn.execute("UPDATE items SET favorite=?, rev=rev+1 WHERE id=?", (change.favorite, item_id))
            return db.result(conn, item_id)

    @app.delete("/api/items/{item_id}")
    def delete_item(item_id: int, revision: Revision):
        with transaction(write=True) as conn:
            ensure_record(conn, "items", item_id, revision)
            conn.execute("DELETE FROM box_markers WHERE item_id=?", (item_id,))
            return trash.archive(conn, "item", item_id)

    @app.get("/api/trash")
    def list_trash():
        with transaction(write=True) as conn:
            return trash.listing(conn)

    @app.post("/api/trash/{trash_id}/restore")
    def restore_entry(trash_id: int, target: Restore):
        box = number(target.box) if target.box is not None else None
        with transaction(write=True) as conn:
            trash.purge(conn)
            if 1 <= trash_id <= MAX_ID:
                # Rollback also restores the archived row if the target is invalid.
                row = conn.execute("DELETE FROM trash WHERE id=? RETURNING *", (trash_id,)).fetchone()
                if row:
                    if layer and row["kind"] in ("box", "place"):
                        table = "boxes" if row["kind"] == "box" else "places"
                        if conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (row["original_id"],)).fetchone():
                            raise HTTPException(409, "Durch neue Inhalte ist dieser Eintrag bereits wieder sichtbar.")
                    return trash.restore(conn, row, box, target.loc)
        # Commit expiry cleanup even if the requested entry just expired.
        raise HTTPException(404, "Dieser Eintrag ist nicht mehr im Papierkorb.")

    @app.delete("/api/trash/{trash_id}")
    def delete_permanently(trash_id: int):
        with transaction(write=True) as conn:
            trash.purge(conn)
            if 1 <= trash_id <= MAX_ID and conn.execute("DELETE FROM trash WHERE id=?", (trash_id,)).rowcount:
                return {"id": trash_id, "inventory": db.snapshot(conn)}
        raise HTTPException(404, "Dieser Eintrag ist nicht mehr im Papierkorb.")

    @app.post("/api/items/{item_id}/adjust")
    def adjust_item(item_id: int, change: Adjustment):
        if not change.delta:
            raise HTTPException(422, "Nur +1 oder −1 ist möglich.")
        with transaction(write=True) as conn:
            ensure_record(conn, "items", item_id)
            cursor = conn.execute(
                "UPDATE items SET quantity=quantity+?, rev=rev+1 "
                "WHERE id=? AND quantity+? BETWEEN 0 AND 99999",
                (change.delta, item_id, change.delta),
            )
            if cursor.rowcount == 0:
                raise HTTPException(409, "Stückzahl fehlt oder liegt bereits an der Grenze.")
            return db.result(conn, item_id)

    if mirror and not layer:
        app.mount("/mirror", build_app(db_path, ingress, mirror, stores, layer=True))
    if not layer:
        app.mount("/", StaticFiles(directory=WWW, html=True), name="ui")
    return app
