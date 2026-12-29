-- Base schema used by Sortlist 0.2.0. database.initialize() applies later
-- migrations in the same transaction on both new and existing inventories.
CREATE TABLE inventory (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    version INTEGER NOT NULL
);
CREATE TABLE places (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 45),
    name_key TEXT NOT NULL UNIQUE,
    rev INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE boxes (
    id INTEGER PRIMARY KEY AUTOINCREMENT CHECK(id BETWEEN 1 AND 99999),
    name TEXT NOT NULL CHECK(length(name) <= 55),
    place_id INTEGER NOT NULL REFERENCES places(id) ON DELETE RESTRICT,
    photo BLOB,
    rev INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX boxes_place ON boxes(place_id);
CREATE TABLE items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES boxes(id) ON DELETE RESTRICT,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
    quantity INTEGER CHECK(quantity IS NULL OR quantity BETWEEN 0 AND 99999),
    note TEXT NOT NULL CHECK(length(note) <= 200),
    rev INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX items_box ON items(box_id);

INSERT INTO inventory (id, version) VALUES (1, 1);
INSERT INTO places (id, name, name_key) VALUES (1, 'Keller', 'keller');
INSERT INTO boxes (id, name, place_id) VALUES
    (1, '', 1), (2, '', 1), (3, '', 1), (4, '', 1), (5, '', 1),
    (6, '', 1), (7, '', 1), (8, '', 1), (9, '', 1), (10, '', 1);
PRAGMA user_version = 1;
