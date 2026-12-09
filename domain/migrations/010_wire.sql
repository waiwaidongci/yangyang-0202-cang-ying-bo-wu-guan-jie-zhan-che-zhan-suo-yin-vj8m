CREATE TABLE bulletin(
    sequence INTEGER PRIMARY KEY CHECK(sequence>0),
    received INTEGER NOT NULL CHECK(received>=0),
    digest TEXT NOT NULL,
    proof TEXT NOT NULL,
    content TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('accepted','quarantined','ignored')),
    problem TEXT,
    reviewer TEXT,
    resolution TEXT,
    CHECK(state<>'ignored' OR (reviewer IS NOT NULL AND resolution IS NOT NULL)),
    CHECK(state='accepted' OR problem IS NOT NULL)
);
CREATE INDEX bulletin_quarantine ON bulletin(state,sequence);
CREATE INDEX bulletin_proof ON bulletin(proof,sequence);
CREATE VIEW curator_backlog AS
    SELECT sequence,proof,received,problem FROM bulletin
    WHERE state='quarantined';
