"""Model incoming loans, their display rights and the exhibition rooms."""
from runtime.errors import BusinessError

def text(body, key, limit=100):
    candidate = body.get(key)
    if not isinstance(candidate, str) or not candidate.strip() or len(candidate.strip()) > limit:
        raise BusinessError(f"Invalid field {key}", 400, code="invalid_field")
    return candidate.strip()

def number(body, key, floor=0):
    candidate = body.get(key)
    if type(candidate) is not int or candidate < floor:
        raise BusinessError(f"Invalid field {key}", 400, code="invalid_field")
    return candidate

def loan(conn, accession):
    row = conn.execute("SELECT * FROM loan WHERE accession=?", (accession,)).fetchone()
    if row is None:
        raise BusinessError("Unknown accession", 404, code="unknown_loan")
    return row

def room(conn, identifier):
    row = conn.execute("SELECT * FROM room WHERE code=?", (identifier,)).fetchone()
    if row is None:
        raise BusinessError("Unknown gallery room", 404, code="unknown_room")
    return row

def put_room(conn, body, role):
    key = text(body, "room")
    name = text(body, "name")
    wing = text(body, "wing")
    conn.execute("INSERT INTO room(code,name,wing) VALUES (?,?,?)", (key,name,wing))
    return dict(room(conn,key))

def register(conn, body, role):
    accession = text(body, "accession")
    lender = text(body, "lender")
    collection = text(body, "collection")
    incoming = number(body, "from")
    expires = number(body, "until")
    if expires <= incoming:
        raise BusinessError("Borrowing period is empty", 422, code="invalid_loan_window")
    conn.execute(
        """
        INSERT INTO loan(accession,lender,collection,incoming,expires)
        VALUES (?,?,?,?,?)
        """,
        (accession,lender,collection,incoming,expires),
    )
    return dict(loan(conn,accession))

def register_room_outage(conn, body, role):
    room_id = room(conn, text(body, "room"))["code"]
    start = number(body, "from")
    until = number(body, "until")
    reason = text(body, "reason")
    if start >= until:
        raise BusinessError("Room closure interval is empty", 422, code="invalid_room_window")
    if conn.execute(
        "SELECT 1 FROM room_outage WHERE room=? AND start<? AND finish>?", (room_id,until,start)
    ).fetchone():
        raise BusinessError("Room closure overlaps a registered notice", code="closure_overlap")
    conn.execute("INSERT INTO room_outage VALUES (?,?,?,?)", (room_id,start,until,reason))
    return {"room":room_id, "from":start, "until":until, "reason":reason}

def eligibility(conn, accession, room_id, at):
    agreement = loan(conn, accession)
    if not agreement["incoming"] <= at < agreement["expires"]:
        return "outside_loan_period"
    if conn.execute(
        "SELECT 1 FROM room_outage WHERE room=? AND start<=? AND finish>?", (room_id,at,at)
    ).fetchone():
        return "gallery_closed"
    return None

def schedule(conn, body, role):
    row = room(conn, text(body, "room"))
    at = number(body, "at")
    intervals = conn.execute(
        """
        SELECT start,finish,reason FROM room_outage WHERE room=? AND finish>?
        ORDER BY start
        """,
        (row["code"],at),
    )
    return {"room":dict(row),"closures":[dict(entry) for entry in intervals]}

def catalogue(conn, body, role):
    lender = text(body, "lender")
    at = number(body, "at")
    eligible = conn.execute(
        """
        SELECT accession,collection,incoming,expires FROM loan
        WHERE lender=? AND incoming<=? AND expires>? ORDER BY accession
        """,
        (lender,at,at),
    )
    return {"lender":lender,"eligible":[dict(row) for row in eligible]}


def agreements_near_expiry(conn, body, role):
    start = number(body, "at")
    end = number(body, "through", start + 1)
    if end - start > 365:
        raise BusinessError("Expiry review may span at most one year", 422, code="review_range")
    rows = conn.execute(
        """
        SELECT accession,lender,collection,expires
        FROM loan
        WHERE expires>=? AND expires<?
        ORDER BY expires,accession
        """,
        (start,end),
    )
    return {"from":start,"until":end,"agreements":[dict(row) for row in rows]}
