CREATE TABLE generation(
    id INTEGER PRIMARY KEY,
    parent INTEGER REFERENCES generation(id),
    watermark INTEGER NOT NULL CHECK(watermark>0),
    note TEXT NOT NULL,
    released_by TEXT,
    CHECK(parent IS NULL OR parent<id)
);
CREATE TABLE active_gallery(
    slot INTEGER PRIMARY KEY CHECK(slot=1),
    id INTEGER NOT NULL UNIQUE REFERENCES generation(id)
);
CREATE TABLE card(
    generation INTEGER NOT NULL REFERENCES generation(id),
    accession TEXT NOT NULL REFERENCES loan(accession),
    room TEXT NOT NULL REFERENCES room(code),
    title TEXT NOT NULL,
    labels TEXT NOT NULL,
    source INTEGER NOT NULL REFERENCES bulletin(sequence),
    PRIMARY KEY(generation,accession)
);
CREATE TABLE posting(
    generation INTEGER NOT NULL,
    accession TEXT NOT NULL,
    term TEXT NOT NULL,
    weight INTEGER NOT NULL CHECK(weight>0),
    PRIMARY KEY(generation,accession,term),
    FOREIGN KEY(generation,accession) REFERENCES card(generation,accession)
);
CREATE INDEX posting_search ON posting(generation,term,accession);
CREATE INDEX gallery_card_room ON card(generation,room,accession);
