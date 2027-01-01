"""One display name per category, also for inventories predating the picker."""

import re
import unicodedata
from collections import Counter

# Only compare whole terms. A small edit distance alone would lump together
# different connectors, capacities or model numbers (e.g. USB-A and USB-C).
_GROUPS = (
    ("computerzubehoer", "pczubehoer", "computerzubehor", "pczubehor"),
    ("netzwerkkabel", "lankabel", "ethernetkabel", "patchkabel"),
    ("schraubendreher", "schraubenzieher"),
    ("steckdosenleiste", "steckdosenleisten", "steckerleiste", "mehrfachsteckdose"),
    ("smartphone", "smartphones", "handy", "handys"),
    ("elektronik", "elektronic", "electronic", "electronik", "electronics"),
    ("werkzeug", "werkzeuge"),
    ("netzteil", "netzteile"),
    ("ladegeraet", "ladegeraete"),
    ("tastatur", "tastaturen"),
    ("maus", "maeuse"),
    ("luefter", "lufter"),
    ("grafikkarte", "grafikkarten"),
    ("festplatte", "festplatten"),
    ("adapter", "adaptor"),
    ("akku", "akkus"),
    ("batterie", "batterien"),
    ("zubehoer", "zubehor"),
)
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


def _sound(word):
    # Limit phonetic matches to common spelling variants in words. Leave
    # short codes, versions and numbers alone.
    if len(word) < 5 or not word.isalpha():
        return word
    return re.sub("c(?=[aou])", "k", word.replace("ph", "f").replace("ck", "k"))


_ALIASES = {_sound(alias): _sound(group[0]) for group in _GROUPS for alias in group}


def _clean(name):
    # Older clients could store a NUL in a free-text field.
    return " ".join(name.replace("\0", " ").split())


def key(name):
    value = unicodedata.normalize("NFC", _clean(name).casefold()).translate(_UMLAUTS)
    # Keep separators between numbers, e.g. 2-5 and 25 are not equivalent.
    words = re.sub(r"[ _‐‑–-]+", " ", value)
    compact = re.sub(r"(?<!\d) | (?!\d)", "", words)
    token = _sound(compact or value)
    return _ALIASES.get(token, token)


def register(conn, name):
    """The caller holds the write lock, including during CSV previews."""
    name = _clean(name)
    if not name:
        return "", False
    token = key(name)
    found = conn.execute("SELECT name FROM categories WHERE name_key=?", (token,)).fetchone()
    if found:
        return found[0], False
    conn.execute("INSERT INTO categories(name_key,name) VALUES (?,?)", (token, name))
    return name, True


def ensure(conn, name):
    return register(conn, name)[0]


def seed(conn, names):
    # Prefer the spelling used by most items, then the first in inventory order.
    for name, _ in Counter(_clean(n) for n in names if n).most_common():
        ensure(conn, name)


def migrate(conn):
    conn.execute("""CREATE TABLE categories (
        name_key TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 45)
    )""")
    rows = conn.execute("SELECT id, category FROM items WHERE category != '' ORDER BY id").fetchall()
    if not rows:
        return
    seed(conn, (name for _, name in rows))
    names = dict(conn.execute("SELECT name_key, name FROM categories"))
    for ident, original in rows:
        token = key(original)
        name = names[token] if token else ""
        if name != original:
            conn.execute("UPDATE items SET category=?, rev=rev+1 WHERE id=?", (name, ident))
    conn.execute("UPDATE inventory SET version=version+1 WHERE id=1")
