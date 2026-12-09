"""Accept signed-off accession edits in their curator's sequence."""
import json
import unicodedata
from hashlib import sha256

from domain import loans
from runtime.errors import BusinessError

def signature(payload):
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()

def normalize_title(raw):
    if not isinstance(raw, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", raw).split())

def row(conn, sequence):
    return conn.execute("SELECT * FROM bulletin WHERE sequence=?", (sequence,)).fetchone()

def decode(conn, body):
    accession, room = body.get("accession"), body.get("room")
    if not isinstance(accession,str) or not accession.strip():
        return None, "missing_accession"
    if not isinstance(room,str) or not room.strip():
        return None, "missing_room"
    title, labels = normalize_title(body.get("title")), body.get("labels")
    if not title or len(title)>120 or not isinstance(labels,list) or len(labels)>12:
        return None, "malformed_label_data"
    if any(not isinstance(label,str) or not label.strip() or len(label)>48 for label in labels):
        return None, "malformed_label_data"
    try:
        loan = loans.loan(conn,accession)
        gallery = loans.room(conn,room)
    except BusinessError as error:
        return None,error.code
    return {"accession":loan["accession"],"room":gallery["code"],"title":title,
            "labels":sorted({normalize_title(label) for label in labels})},None

def ingest(conn, body, role):
    sequence = loans.number(body,"sequence",1)
    received = loans.number(body,"received")
    digest = signature(body)
    prior = row(conn,sequence)
    if prior:
        if prior["digest"] != digest:
            raise BusinessError("Different content at same curator sequence", code="sequence_reused")
        return dict(prior)
    content, problem = decode(conn,body)
    conn.execute(
        """
        INSERT INTO bulletin(sequence,received,digest,proof,content,state,problem)
        VALUES (?,?,?,?,?,?,?)
        """,
        (sequence,received,digest,loans.text(body,"proof"),json.dumps(content,ensure_ascii=False),
         "quarantined" if problem else "accepted",problem),
    )
    return dict(row(conn,sequence))

def pardon(conn, body, role):
    prior = row(conn,loans.number(body,"sequence",1))
    if not prior:
        raise BusinessError("No curator bulletin at this sequence",404,code="unknown_notice")
    if prior["state"]!="quarantined":
        raise BusinessError("Only quarantined bulletins may be marked ignored",code="not_quarantined")
    if prior["proof"]!=loans.text(body,"proof"):
        raise BusinessError("Approval must identify the original bulletin",code="proof_mismatch")
    conn.execute(
        """
        UPDATE bulletin SET state='ignored',reviewer=?,resolution=? WHERE sequence=?
        """,
        (loans.text(body,"reviewer"), loans.text(body,"resolution"), prior["sequence"]),
    )
    return dict(row(conn,prior["sequence"]))

def sealable(conn, start, finish):
    if finish<start or finish-start>1000:
        raise BusinessError("Invalid incremental window",422,code="invalid_watermark")
    events = conn.execute("SELECT * FROM bulletin WHERE sequence>? AND sequence<=? ORDER BY sequence",
                          (start,finish)).fetchall()
    by_sequence={event["sequence"]:event for event in events}
    missing = [potential for potential in range(start+1,finish+1) if potential not in by_sequence]
    quarantined = [event["sequence"] for event in events if event["state"]=="quarantined"]
    return events,missing,quarantined

def backlog(conn,body,role):
    start,finish = loans.number(body,"start"),loans.number(body,"finish")
    records,missing,quarantined=sealable(conn,start,finish)
    accepted = [row["sequence"] for row in records if row["state"]=="accepted"]
    ignored = [row["sequence"] for row in records if row["state"]=="ignored"]
    return {"accepted":accepted,"ignored":ignored,"missing":missing,"quarantined":quarantined}


def proof_trail(conn, body, role):
    fragment = loans.text(body, "proof")
    rows = conn.execute(
        """
        SELECT sequence,received,state,proof,digest,problem,reviewer,resolution
        FROM bulletin
        WHERE proof=? ORDER BY sequence
        """,
        (fragment,),
    )
    trail = [dict(row) for row in rows]
    if not trail:
        raise BusinessError("No bulletin uses this evidence reference", 404, code="proof_unknown")
    return {"proof":fragment,"trail":trail}


def quarantine_inbox(conn, body, role):
    after = loans.number(body, "after")
    limit = min(100, loans.number(body, "limit", 1))
    queue = conn.execute(
        "SELECT * FROM curator_backlog WHERE sequence>? ORDER BY sequence LIMIT ?",
        (after,limit + 1),
    ).fetchall()
    next_after = queue[limit - 1]["sequence"] if len(queue) > limit else None
    return {"notices":[dict(row) for row in queue[:limit]],"next_after":next_after}
