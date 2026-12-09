CREATE TABLE withdrawal(
    accession TEXT PRIMARY KEY REFERENCES loan(accession),
    notice TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    effective INTEGER NOT NULL CHECK(effective>=0)
);
CREATE TABLE gallery_revert(
    id INTEGER PRIMARY KEY,
    previous INTEGER NOT NULL REFERENCES generation(id),
    next INTEGER NOT NULL REFERENCES generation(id),
    operator TEXT NOT NULL,
    reason TEXT NOT NULL,
    CHECK(previous<>next)
);
CREATE INDEX withdrawal_by_date ON withdrawal(effective,accession);
CREATE INDEX reverts_from ON gallery_revert(previous,id);
CREATE TRIGGER prevent_withdrawal_edit
BEFORE UPDATE ON withdrawal
BEGIN
    SELECT RAISE(ABORT,'Lender withdrawal is immutable');
END;
CREATE TRIGGER prevent_withdrawal_removal
BEFORE DELETE ON withdrawal
BEGIN
    SELECT RAISE(ABORT,'Lender withdrawal requires retention');
END;
