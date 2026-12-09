"""Suppress recalled accession numbers across every generation."""
from domain import loans, generation
from runtime.errors import BusinessError

def find(conn,accession):
    return conn.execute("SELECT * FROM withdrawal WHERE accession=?",(accession,)).fetchone()

def recall(conn,body,role):
    accession=loans.loan(conn,loans.text(body,"accession"))["accession"]
    notice=loans.text(body,"notice")
    reason=loans.text(body,"reason")
    effective=loans.number(body,"effective")
    prior=find(conn,accession)
    if prior:
        if (prior["notice"],prior["reason"],prior["effective"])!=(notice,reason,effective):
            raise BusinessError("A withdrawal already has a signed notice",code="fixed_notice")
        return dict(prior)
    conn.execute(
        "INSERT INTO withdrawal(accession,notice,reason,effective) VALUES (?,?,?,?)",
        (accession,notice,reason,effective),
    )
    return dict(find(conn,accession))

def visible(conn,card,at):
    reason=loans.eligibility(conn,card["accession"],card["room"],at)
    if reason:
        return reason
    revocation=find(conn,card["accession"])
    if revocation and revocation["effective"]<=at:
        return "recalled_by_lender"
    return None

def rollback(conn,body,role):
    target=generation.get(conn,loans.number(body,"to",1))
    current=generation.active(conn)
    observed=loans.number(body,"active",1)
    if not current or observed!=current["id"]:
        raise BusinessError("Current display differs from rollback request",code="active_changed")
    if target["id"]==observed or not target["released_by"]:
        raise BusinessError("Rollback requires a previous published generation",422,code="invalid_revert_target")
    ancestor=current
    while ancestor["parent"] is not None and ancestor["id"]!=target["id"]:
        ancestor=generation.get(conn,ancestor["parent"])
    if ancestor["id"]!=target["id"]:
        raise BusinessError("Rollback cannot cross a divergent release branch",code="not_ancestor")
    record=conn.execute(
        """
        INSERT INTO gallery_revert(previous,next,operator,reason)
        VALUES (?,?,?,?)
        """,
        (observed,target["id"],loans.text(body,"operator"),loans.text(body,"reason")),
    ).lastrowid
    generation.pointer(conn,target["id"])
    return {"from":observed,"current":target["id"],"journal":record,"through":target["watermark"]}

def visibility_report(conn,body,role):
    target=generation.get(conn,loans.number(body,"generation",1))
    at=loans.number(body,"at")
    rows=conn.execute(
        "SELECT accession,room FROM card WHERE generation=? ORDER BY accession",
        (target["id"],),
    )
    failures={}
    valid=[]
    for item in rows:
        reason=visible(conn,item,at)
        if reason:
            failures[item["accession"]]=reason
        else:
            valid.append(item["accession"])
    return {"generation":target["id"],"visible":valid,"suppressed":failures}

def rollback_history(conn,body,role):
    limit=min(50,loans.number(body,"limit",1))
    rows=conn.execute(
        "SELECT id,previous,next,operator,reason FROM gallery_revert ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    return [dict(row) for row in rows]

def recall_history(conn,body,role):
    accession=loans.loan(conn,loans.text(body,"accession"))["accession"]
    record=find(conn,accession)
    return {"accession":accession,"withdrawal":dict(record) if record else None}


def serving_visibility(conn, card, at):
    # Public lookups may ask for an earlier display day. An accepted recall
    # still applies, even if older rights allowed the card at that time.
    if find(conn,card["accession"]):
        return "recalled_by_lender"
    return loans.eligibility(conn,card["accession"],card["room"],at)


def recall_impact(conn, body, role):
    accession = loans.loan(conn,loans.text(body,"accession"))["accession"]
    notice = find(conn,accession)
    cards = conn.execute(
        """
        SELECT c.generation,c.room,c.source,g.released_by
        FROM card c JOIN generation g ON g.id=c.generation
        WHERE c.accession=?
        ORDER BY c.generation
        """,
        (accession,),
    )
    return {"accession":accession,"is_publicly_suppressed":notice is not None,
            "indexed_in":[dict(row) for row in cards]}
