"""载入现场样例并在独立数据库重放业务。"""
import json
from pathlib import Path

from domain import loans, wire, generation, withdrawal, display
from runtime import dispatch
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "museum-lending.json"

def samples():
    return json.loads(DATA.read_text(encoding="utf-8"))


def seed(conn):
    if generation.active(conn):
        return {"curator_book":"West wing","initial_through":2}
    data=samples()
    loans.put_room(conn,data["room"],"admin")
    for record in data["loans"]:
        loans.register(conn,record,"admin")
    for bulletin in data["events"]:
        wire.ingest(conn,bulletin,"operator")
    draft=generation.build(conn,{"through":2,"note":"Spring entry"},"operator")
    generation.activate(conn,{"generation":draft["id"],"curator":"west-desk"},"admin")
    return {"curator_book":"West wing","initial_through":2}

def demo(conn):
    data=samples()
    previous=display.search(conn,data["query"],"viewer")
    wire.ingest(conn,data["revise"],"operator")
    wire.ingest(conn,data["dirty"],"operator")
    waiting=generation.build(conn,{"through":4,"note":"New display"},"operator")
    draft=generation.build(conn,{"through":3,"note":"Correct dragon title"},"operator")
    published=generation.activate(conn,{"generation":draft["id"],"curator":"west-desk"},"admin")
    withdrawal.recall(conn,data["withdrawal"],"admin")
    reverted=withdrawal.rollback(conn,{"to":previous["generation"],"active":published["id"],
                                     "reason":"wrong label font","operator":"west-desk"},"admin")
    after=display.search(conn,data["query"],"viewer")
    return {"initial":previous,"quarantine":waiting,"published":published,"revert":reverted,"after_recall":after}
