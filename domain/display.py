"""Search the current display with real-time eligibility fences."""
import json
from collections import Counter

from domain import generation, loans, wire, withdrawal
from runtime.errors import BusinessError

def active_at(conn,body):
    at=loans.number(body,"at")
    draft=generation.active(conn)
    if draft is None:
        raise BusinessError("Gallery has no release",503,code="gallery_unavailable")
    return draft,at

def serialize(card):
    return {"accession":card["accession"],"title":card["title"],"room":card["room"],
            "labels":json.loads(card["labels"]),"bulletin":card["source"]}

def matched(conn,revision,terms,room):
    marks=", ".join("?" for _ in terms)
    sql=f"""
        SELECT c.*,p.term,p.weight
        FROM posting p JOIN card c ON c.generation=p.generation AND c.accession=p.accession
        WHERE p.generation=? AND p.term IN ({marks})
          AND (? IS NULL OR c.room=?)
        ORDER BY c.accession,p.term
    """
    scores=Counter()
    coverage=Counter()
    rows={}
    for row in conn.execute(sql,(revision,*terms,room,room)):
        key=row["accession"]
        rows[key]=row
        coverage[key]+=1
        scores[key]+=min(3,row["weight"])
    ordered=sorted(rows,key=lambda key:(-coverage[key],-scores[key],key))
    return [(rows[key],coverage[key],scores[key]) for key in ordered]

def search(conn,body,role):
    draft,at=active_at(conn,body)
    terms=generation.tokens(loans.text(body,"query",140))
    if not terms:
        return {"generation":draft["id"],"through":draft["watermark"],"state":"unindexable_query","hits":[]}
    room=loans.room(conn,loans.text(body,"room"))["code"] if body.get("room") is not None else None
    limit=min(30,loans.number(body,"limit",1)) if "limit" in body else 10
    matches=matched(conn,draft["id"],terms,room)
    errors=Counter()
    results=[]
    for row,coverage,score in matches:
        reason=withdrawal.serving_visibility(conn,row,at)
        if reason:
            errors[reason]+=1
        elif len(results)<limit:
            results.append({**serialize(row),"covered":coverage,"score":score})
    return {"generation":draft["id"],"through":draft["watermark"],"state":"searched",
            "hits":results,"suppressed_counts":dict(errors)}

def public_row(conn,draft,accession,at):
    row=conn.execute("SELECT * FROM card WHERE generation=? AND accession=?",
                     (draft["id"],accession)).fetchone()
    if row is None:
        raise BusinessError("Card is absent from this display",404,code="unknown_card")
    reason=withdrawal.serving_visibility(conn,row,at)
    if reason:
        raise BusinessError("Card is not publicly displayable",410,code=reason)
    return row

def card(conn,body,role):
    draft,at=active_at(conn,body)
    row=public_row(conn,draft,loans.text(body,"accession"),at)
    return {**serialize(row),"generation":draft["id"],"through":draft["watermark"]}

def guide(conn,body,role):
    draft,at=active_at(conn,body)
    room=loans.room(conn,loans.text(body,"room"))
    rows=conn.execute(
        "SELECT * FROM card WHERE generation=? AND room=? ORDER BY title,accession",
        (draft["id"],room["code"]),
    )
    items=[serialize(entry) for entry in rows if not withdrawal.serving_visibility(conn,entry,at)]
    return {"room":room["code"],"wing":room["wing"],"generation":draft["id"],"entries":items}

def coverage(conn,body,role):
    draft,at=active_at(conn,body)
    by_wing=Counter()
    rooms=[]
    for row in conn.execute("SELECT code,wing FROM room ORDER BY wing,code"):
        items=guide(conn,{"room":row["code"],"at":at},role)["entries"]
        by_wing[row["wing"]]+=len(items)
        rooms.append({"room":row["code"],"cards":len(items)})
    return {"generation":draft["id"],"wings":dict(by_wing),"rooms":rooms}


def guide_by_wing(conn, body, role):
    draft, at = active_at(conn, body)
    wing = loans.text(body, "wing")
    rooms = conn.execute(
        "SELECT code, name FROM room WHERE wing=? ORDER BY code",
        (wing,),
    ).fetchall()
    if not rooms:
        raise BusinessError("Exhibition wing unknown",404,code="unknown_wing")
    result = []
    for room in rooms:
        data = guide(conn,{"room":room["code"],"at":at},role)
        result.append({"name":room["name"],"room":room["code"],"entries":data["entries"]})
    return {"generation":draft["id"],"wing":wing,"rooms":result}


def direct_source(conn, body, role):
    item = card(conn,body,role)
    source = wire_row(conn,item["bulletin"])
    return {"accession":item["accession"],"proof":source["proof"],
            "generation":item["generation"],"curator_sequence":source["sequence"]}


def wire_row(conn, sequence):
    return conn.execute(
        "SELECT sequence,proof FROM bulletin WHERE sequence=? AND state='accepted'",
        (sequence,),
    ).fetchone()


SEATS=3
SCOPES=("room","gallery")

def labels_of(row):
    return set(json.loads(row["labels"]))

def focus_label(body,base):
    raw=body.get("focus")
    if raw is None:
        return None
    if not isinstance(raw,str) or not raw.strip():
        raise BusinessError("Invalid field focus",400,code="invalid_field")
    label=wire.normalize_title(raw)
    if label not in base:
        raise BusinessError("Focus must be one of the card's own labels",422,code="invalid_focus")
    return label

def scope_of(body):
    scope=body.get("scope","room")
    if scope not in SCOPES:
        raise BusinessError("Invalid field scope",400,code="invalid_field")
    return scope

def candidates(conn,generation_id,row,scope):
    if scope=="gallery":
        return conn.execute(
            "SELECT * FROM card WHERE generation=? AND accession<>?",
            (generation_id,row["accession"]),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM card WHERE generation=? AND room=? AND accession<>?",
        (generation_id,row["room"],row["accession"]),
    ).fetchall()

def ranked(conn,generation_id,row,base,scope,focus=None):
    # Deterministic order: most shared labels first, ties by accession. The
    # candidate pool is fixed by hall scope, so other halls can never change
    # the picks or their order.
    scored=[]
    for entry in candidates(conn,generation_id,row,scope):
        shared=base&labels_of(entry)
        if not shared or (focus is not None and focus not in shared):
            continue
        scored.append((-len(shared),entry["accession"],entry))
    scored.sort(key=lambda item:item[:2])
    return [item[2] for item in scored]

def seat_entry(row,base):
    return {"accession":row["accession"],"title":row["title"],"room":row["room"],
            "labels":json.loads(row["labels"]),"shared":sorted(base&labels_of(row))}

def related(conn,body,role):
    draft,at=active_at(conn,body)
    row=public_row(conn,draft,loans.text(body,"accession"),at)
    base=labels_of(row)
    focus=focus_label(body,base)
    scope=scope_of(body)
    seats=[]
    for entry in ranked(conn,draft["id"],row,base,scope,focus):
        if len(seats)>=SEATS:
            break
        if withdrawal.serving_visibility(conn,entry,at):
            continue
        seats.append(seat_entry(entry,base))
    return {"accession":row["accession"],"room":row["room"],"generation":draft["id"],
            "through":draft["watermark"],"at":at,"focus":focus,"scope":scope,"seats":seats}

def sheet_seats(body):
    seats=body.get("seats")
    if not isinstance(seats,list) or len(seats)>SEATS:
        raise BusinessError("Invalid field seats",400,code="invalid_field")
    picked=[]
    for entry in seats:
        if isinstance(entry,str):
            picked.append(entry)
        elif isinstance(entry,dict) and isinstance(entry.get("accession"),str):
            picked.append(entry["accession"])
        else:
            raise BusinessError("Invalid field seats",400,code="invalid_field")
    return picked

def verify_sheet(conn,body,role):
    # A tour sheet is verified against the pinned generation, whose cards are
    # immutable. Later withdrawals, closures or rollbacks cannot rewrite what
    # was recommended, so the ranking is recomputed without serving fences.
    draft=generation.get(conn,loans.number(body,"generation",1))
    accession=loans.text(body,"accession")
    at=loans.number(body,"at")
    row=conn.execute("SELECT * FROM card WHERE generation=? AND accession=?",
                     (draft["id"],accession)).fetchone()
    if row is None:
        raise BusinessError("Card is absent from this display",404,code="unknown_card")
    base=labels_of(row)
    focus=focus_label(body,base)
    scope=scope_of(body)
    expected=[entry["accession"]
              for entry in ranked(conn,draft["id"],row,base,scope,focus)[:SEATS]]
    received=sheet_seats(body)
    return {"accession":accession,"generation":draft["id"],"at":at,
            "expected":expected,"received":received,"match":expected==received}
