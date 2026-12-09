"""Build immutable posting generations and activate them atomically."""
import json
import re
import unicodedata
from collections import Counter

from domain import loans, wire
from runtime.errors import BusinessError

TERMS=re.compile(r"[a-z0-9]+|[㐀-鿿]")

def tokens(text):
    normalized=unicodedata.normalize("NFKC",text).casefold()
    return Counter(TERMS.findall(normalized))

def active(conn):
    return conn.execute(
        "SELECT g.* FROM generation g JOIN active_gallery a ON a.id=g.id WHERE a.slot=1"
    ).fetchone()

def get(conn, identifier):
    row = conn.execute("SELECT * FROM generation WHERE id=?",(identifier,)).fetchone()
    if row is None:
        raise BusinessError("Unknown gallery generation",404,code="unknown_generation")
    return row

def rebuild_card(conn, identifier, item, source):
    key = item["accession"]
    conn.execute("DELETE FROM posting WHERE generation=? AND accession=?",(identifier,key))
    conn.execute("DELETE FROM card WHERE generation=? AND accession=?",(identifier,key))
    conn.execute(
        "INSERT INTO card VALUES (?,?,?,?,?,?)",
        (identifier,key,item["room"],item["title"],json.dumps(item["labels"],ensure_ascii=False),source),
    )
    weights=tokens(item["title"])
    for term,value in tokens(" ".join(item["labels"])).items():
        weights[term] += value
    conn.executemany("INSERT INTO posting VALUES (?,?,?,?)",
                     [(identifier,key,term,weight) for term,weight in sorted(weights.items())])

def build(conn,body,role):
    parent=active(conn)
    previous=parent["watermark"] if parent else 0
    finish=loans.number(body,"through",1)
    events,missing,quarantined=wire.sealable(conn,previous,finish)
    if missing or quarantined:
        return {"status":"awaiting_bulletins","missing":missing,"quarantined":quarantined,"through":finish}
    current = conn.execute("INSERT INTO generation(parent,watermark,note) VALUES (?,?,?)",
                           (parent["id"] if parent else None,finish,loans.text(body,"note"))).lastrowid
    if parent:
        conn.execute(
            "INSERT INTO card SELECT ?,accession,room,title,labels,source FROM card WHERE generation=?",
            (current,parent["id"]),
        )
        conn.execute(
            "INSERT INTO posting SELECT ?,accession,term,weight FROM posting WHERE generation=?",
            (current,parent["id"]),
        )
    for event in events:
        if event["state"]=="accepted":
            rebuild_card(conn,current,json.loads(event["content"]),event["sequence"])
    return overview(conn,{"generation":current},role)

def activate(conn,body,role):
    draft=get(conn,loans.number(body,"generation",1))
    now=active(conn)
    if draft["released_by"] or draft["parent"]!=(now["id"] if now else None):
        raise BusinessError("Active parent changed or generation already released",code="stale_generation")
    if not conn.execute("SELECT 1 FROM card WHERE generation=?",(draft["id"],)).fetchone():
        raise BusinessError("Cannot release an empty gallery",422,code="empty_gallery")
    conn.execute("UPDATE generation SET released_by=? WHERE id=?",(loans.text(body,"curator"),draft["id"]))
    pointer(conn,draft["id"])
    return overview(conn,{"generation":draft["id"]},role)

def pointer(conn,identifier):
    conn.execute(
        "INSERT INTO active_gallery VALUES (1,?) ON CONFLICT(slot) DO UPDATE SET id=excluded.id",
        (identifier,),
    )

def overview(conn,body,role):
    row=get(conn,loans.number(body,"generation",1))
    counts=conn.execute(
        """
        SELECT count(*) AS cards,
               (SELECT count(DISTINCT term) FROM posting WHERE generation=?) AS terms
        FROM card WHERE generation=?
        """,
        (row["id"],row["id"]),
    ).fetchone()
    current=active(conn)
    return {**dict(row),**dict(counts),"active":bool(current and current["id"]==row["id"])}


def changed_cards(conn, body, role):
    current = get(conn,loans.number(body,"generation",1))
    entries = conn.execute(
        """
        SELECT fresh.accession,fresh.title,fresh.room,fresh.source,prior.title AS previous_title
        FROM card fresh LEFT JOIN card prior ON prior.accession=fresh.accession AND prior.generation=?
        WHERE fresh.generation=? AND (prior.source IS NULL OR prior.source<>fresh.source)
        ORDER BY fresh.accession
        """,
        (current["parent"],current["id"]),
    )
    return {"generation":current["id"],"compared_to":current["parent"],
            "cards":[dict(row) for row in entries]}
