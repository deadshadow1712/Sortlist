"""Local snapshots of one application's persistent data. Never copy the RAM mirror."""

import asyncio
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from . import database as db
from . import mirror as overlay

DAY = 86400
KEEP = {"auto": 7, "manual": 3, "before": 1}
ID = re.compile(r"([0-9]{16,20})-(auto|manual|before)")
REGULAR = ("places", "boxes", "items", "item_photos", "categories", "box_markers")
EDITS = ("changes", "item_photos", "hidden", "category_names", "box_markers")
log = logging.getLogger(__name__)


@contextmanager
def _read(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        yield conn


def _check(conn):
    if conn.execute("PRAGMA quick_check").fetchone() != ("ok",) or conn.execute("PRAGMA foreign_key_check").fetchone():
        raise HTTPException(409, "Die Sicherung ist beschädigt.")


def _copy(live, saved, tables, schema):
    # Only import data from known tables. Keep the current schema, triggers and
    # AUTOINCREMENT watermarks so later QR codes never recycle an abandoned ID.
    for table in reversed(tables):
        live.execute(f"DELETE FROM {schema}.{table}")
    for table in tables:
        # Earlier 0.7.0 snapshots have the same inventory schema but no pins.
        if table == "box_markers" and not saved.execute("PRAGMA table_info(box_markers)").fetchone():
            continue
        columns = [r[1] for r in live.execute(f"PRAGMA {schema}.table_info({table})")]
        names = ",".join(columns)
        values = ",".join("?" for _ in columns)
        live.executemany(f"INSERT INTO {schema}.{table} ({names}) VALUES ({values})",
                         saved.execute(f"SELECT {names} FROM {table}"))


def _restore_inventory(live, saved):
    # A previous restore may already have raised revisions above the inventory
    # version. Invalidate every form opened before this restore.
    ceiling = max(db.version(live), db.version(saved))
    for table in ("items", "boxes", "places", "trash"):
        for conn in (live, saved):
            ceiling = max(ceiling, conn.execute(f"SELECT coalesce(max(rev),0) FROM {table}").fetchone()[0])
    live.executemany("INSERT OR IGNORE INTO number_series VALUES (?,?)",
                     saved.execute("SELECT prefix,last FROM number_series"))
    _copy(live, saved, REGULAR, "main")
    for table in ("places", "boxes", "items"):
        live.execute(f"UPDATE {table} SET rev=?", (ceiling + 1,))
    live.execute("UPDATE inventory SET version=?", (ceiling + 1,))


def _check_links(live, saved):
    # Never roll back source identities, sequence numbers or the source data.
    # An explicit reconnect to an older source can invalidate old mappings.
    current = set(map(tuple, live.execute("SELECT kind,source,id FROM links")))
    if not current.issuperset(saved.execute("SELECT kind,source,id FROM links")):
        raise HTTPException(409, "Diese Sicherung gehört zu einem früheren Hauptbestand.")


def _restore_edits(live, saved, mirror):
    _copy(live, saved, EDITS, "edits")
    base, photos = overlay.flatten(live, mirror.source)
    rows = overlay.combine(live, base)
    overlay.merge_categories(live, mirror.source, base, rows)
    rev = db.version(live) + 1
    overlay.fill(live, rows, rev, photos)
    live.execute("UPDATE inventory SET version=?", (rev,))
    overlay.persist(live, base)


class Backups:
    def __init__(self, path: Path, mirror=None):
        self.path = path
        self.folder = path.with_name(path.name + ".backups")
        self.mirror = mirror
        self.lock = threading.Lock()
        self.warning = None

    @contextmanager
    def _guard(self):
        with self.lock:
            try:
                yield
            except (OSError, sqlite3.Error) as exc:
                log.exception("Sortlist konnte eine Sicherung nicht verarbeiten.")
                raise HTTPException(503, "Sicherung fehlgeschlagen. Prüfe den freien Speicher und die Datei.") from exc

    def _entries(self):
        entries = []
        for path in self.folder.glob("*.sqlite3"):
            match = ID.fullmatch(path.stem)
            if match and not path.is_symlink() and path.is_file():
                entries.append(dict(id=path.stem, kind=match[2], size=path.stat().st_size,
                                    created=int(match[1]) / 1e9))
        return sorted(entries, key=lambda row: row["id"], reverse=True)

    def _prune(self):
        limits = KEEP.copy()
        for row in self._entries():
            kind = row["kind"]
            if limits[kind] <= 0 or row["created"] < time.time() - 14 * DAY:
                (self.folder / (row["id"] + ".sqlite3")).unlink()
            limits[kind] -= 1

    def _snapshot(self, kind):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = self.folder / f"{time.time_ns()}-{kind}.sqlite3"
        # Write and check the entire snapshot before exposing it or rotating
        # any older files. Use the SQLite backup API, including unflushed pages.
        with tempfile.TemporaryDirectory(dir=self.folder) as temp:
            path = Path(temp) / "snapshot"
            with closing(sqlite3.connect(path)) as dest:
                with _read(self.path) as source:
                    source.backup(dest, pages=128)
                dest.execute("PRAGMA secure_delete=ON")
                dest.execute("DELETE FROM trash")
                dest.commit()
                dest.execute("VACUUM")
                _check(dest)
            os.chmod(path, 0o600)
            os.replace(path, target)
        return target

    def _require_source(self):
        if self.mirror and self.mirror.source is None:
            raise HTTPException(428, "Bitte lade den Hauptbestand erneut.")

    def _rotate(self):
        # The snapshot or restore has already succeeded. Never report a
        # committed change as failed just because a previous file is locked.
        try:
            self._prune()
        except OSError:
            log.exception("Sortlist konnte alte Sicherungen nicht entfernen.")
            self.warning = "Alte Sicherungen konnten nicht entfernt werden."

    def listing(self, *, create=False):
        with self._guard():
            self._require_source()
            if create:
                self._snapshot("manual")
                self._rotate()
            return dict(entries=self._entries(), warning=self.warning)

    def scheduled(self):
        with self._guard():
            self._prune()
            latest = next((r for r in self._entries() if r["kind"] == "auto"), None)
            if latest is None or time.time() - latest["created"] >= DAY:
                # A fresh install is ten empty templates. Wait for the first
                # change instead of consuming its first backup with defaults.
                with _read(self.path) as source:
                    ready = (source.execute("SELECT 1 FROM state WHERE name='version'").fetchone()
                             if self.mirror else db.version(source) > 1)
                if ready:
                    self._snapshot("auto")
                    self._prune()
            self.warning = None

    def _find(self, ident):
        self._require_source()
        if not ID.fullmatch(ident):
            raise HTTPException(404, "Sicherung nicht gefunden.")
        path = self.folder / (ident + ".sqlite3")
        if not path.is_file() or path.is_symlink():
            raise HTTPException(404, "Sicherung nicht mehr vorhanden.")
        return path

    def download(self, ident):
        with self._guard():
            file = self._find(ident).open("rb")
        # Keep the open descriptor even if a newer backup rotates this path.
        def chunks():
            with file:
                while data := file.read(128 * 1024):
                    yield data
        label = "Testaenderungen" if self.mirror else "Inventar"
        return StreamingResponse(chunks(), media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="Sortlist-{label}-{ident}.sqlite3"',
            "Content-Length": str(os.fstat(file.fileno()).st_size),
        })

    def restore(self, ident, revision):
        with self._guard(), _read(self._find(ident)) as saved:
            _check(saved)
            transaction = (self.mirror.transaction(write=True) if self.mirror
                           else db.transaction(self.path, write=True))
            with ExitStack() as rollback:
                with transaction as live:
                    if revision != f'"{db.version(live)}"':
                        raise HTTPException(412, "Der Bestand hat sich geändert. Bitte neu laden.")
                    schema = "edits" if self.mirror else "main"
                    if saved.execute("PRAGMA user_version").fetchone()[0] != live.execute(
                            f"PRAGMA {schema}.user_version").fetchone()[0]:
                        raise HTTPException(409, "Diese Sicherung passt nicht zur Datenbankversion.")
                    if self.mirror:
                        _check_links(live, saved)
                    # BEGIN IMMEDIATE blocks writers but permits a separate reader
                    # for this safety copy. A full disk aborts before any deletion.
                    safety = self._snapshot("before")
                    rollback.callback(safety.unlink, missing_ok=True)
                    if self.mirror:
                        _restore_edits(live, saved, self.mirror)
                    else:
                        _restore_inventory(live, saved)
                    # The bin stays current, except for entries now active again.
                    for kind, table in (("place", "places"), ("box", "boxes"), ("item", "items")):
                        live.execute(f"DELETE FROM trash WHERE kind=? AND original_id IN (SELECT id FROM {table})",
                                     (kind,))
                    result = db.snapshot(live)
                rollback.pop_all()
            self._rotate()
            return {"inventory": result}


async def schedule(stores):
    while True:
        for store in stores:
            try:
                await asyncio.to_thread(store.scheduled)
            except HTTPException as exc:
                store.warning = exc.detail
        await asyncio.sleep(300)
