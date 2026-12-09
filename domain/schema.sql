CREATE TABLE room(
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    wing TEXT NOT NULL,
    UNIQUE(name,wing)
);
CREATE TABLE loan(
    accession TEXT PRIMARY KEY,
    lender TEXT NOT NULL,
    collection TEXT NOT NULL,
    incoming INTEGER NOT NULL CHECK(incoming>=0),
    expires INTEGER NOT NULL CHECK(expires>incoming)
);
CREATE TABLE room_outage(
    room TEXT NOT NULL REFERENCES room(code),
    start INTEGER NOT NULL CHECK(start>=0),
    finish INTEGER NOT NULL CHECK(finish>start),
    reason TEXT NOT NULL,
    PRIMARY KEY(room,start)
);
CREATE INDEX loan_by_lender_period ON loan(lender,incoming,expires);
CREATE INDEX room_outage_end ON room_outage(room,finish);
CREATE VIEW loan_summary AS
    SELECT collection,lender,count(*) AS objects,min(incoming) AS first,max(expires) AS last
    FROM loan GROUP BY collection,lender;
