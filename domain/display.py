"""Search the current display with real-time eligibility fences."""
import json
from collections import Counter

from domain import generation, loans, withdrawal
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

def card(conn,body,role):
    draft,at=active_at(conn,body)
    accession=loans.text(body,"accession")
    row=conn.execute("SELECT * FROM card WHERE generation=? AND accession=?",
                     (draft["id"],accession)).fetchone()
    if row is None:
        raise BusinessError("Card is absent from this display",404,code="unknown_card")
    reason=withdrawal.serving_visibility(conn,row,at)
    if reason:
        raise BusinessError("Card is not publicly displayable",410,code=reason)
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


def related(conn, body, role):
    requested = card(conn,body,role)
    label_query = " ".join(requested["labels"]) or requested["title"]
    result = search(conn,{"query":label_query[:140],"at":body["at"],"limit":8},role)
    same_room = [hit for hit in result["hits"] if hit["room"]==requested["room"]
                 and hit["accession"]!=requested["accession"]]
    return {"accession":requested["accession"],"generation":result["generation"],"related":same_room}
