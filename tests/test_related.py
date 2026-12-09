"""同厅关联推荐与讲解单核对验证。"""
import time
from concurrent.futures import ThreadPoolExecutor

from domain import loans, wire, generation, withdrawal, display
from runtime import dispatch
from tests.setup_case import Scenario

HALL_A = [
    {"accession": "W-01", "room": "W1", "title": "青瓷盏", "labels": ["青瓷", "刻花"]},
    {"accession": "W-02", "room": "W1", "title": "青瓷瓶", "labels": ["青瓷", "刻花", "莲纹"]},
    {"accession": "W-03", "room": "W1", "title": "青瓷碗", "labels": ["青瓷", "莲纹"]},
    {"accession": "W-04", "room": "W1", "title": "白瓷杯", "labels": ["白瓷"]},
    {"accession": "W-05", "room": "W1", "title": "刻花石砚", "labels": ["刻花", "石砚"], "lender": "碑刻坊"},
    {"accession": "W-06", "room": "W1", "title": "青瓷碟", "labels": ["青瓷"]},
    {"accession": "E-01", "room": "E1", "title": "青瓷罐", "labels": ["青瓷"]},
    {"accession": "E-02", "room": "E1", "title": "彩绘陶俑", "labels": ["陶土", "彩绘"], "lender": "民俗馆"},
    {"accession": "E-05", "room": "E1", "title": "白瓷盘", "labels": ["白瓷", "刻花"]},
]
HALL_B = [
    {"accession": "E-03", "room": "E1", "title": "青瓷刻花壶", "labels": ["青瓷", "刻花", "莲纹", "白瓷"]},
    {"accession": "E-04", "room": "E1", "title": "刻花砖", "labels": ["刻花", "石砚"], "lender": "碑刻坊"},
]


def stage(conn, entries, note="stage"):
    top = conn.execute("SELECT max(sequence) AS top FROM bulletin").fetchone()["top"] or 0
    sequence = top + 1
    for entry in entries:
        if not conn.execute("SELECT 1 FROM loan WHERE accession=?", (entry["accession"],)).fetchone():
            loans.register(conn, {"accession": entry["accession"], "lender": entry.get("lender", "越窑坊"),
                                  "collection": entry.get("collection", "Celadon"),
                                  "from": 0, "until": 100000}, "admin")
        wire.ingest(conn, {"sequence": sequence, "received": 100 + sequence,
                           "proof": f"P-{sequence}", "accession": entry["accession"],
                           "room": entry["room"], "title": entry["title"],
                           "labels": entry["labels"]}, "operator")
        sequence += 1
    draft = generation.build(conn, {"through": sequence - 1, "note": note}, "operator")
    generation.activate(conn, {"generation": draft["id"], "curator": "test-desk"}, "admin")
    return draft["id"]


def picks(sheet):
    return [seat["accession"] for seat in sheet["seats"]]


class RelatedTests(Scenario):
    def setUp(self):
        super().setUp()
        loans.put_room(self.conn, {"room": "E1", "name": "陶艺厅", "wing": "East"}, "admin")
        self.conn.commit()

    def test_three_seats_same_room_shared_labels_in_deterministic_order(self):
        generation_id = stage(self.conn, HALL_A)
        sheet = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        self.assertEqual(sheet["generation"], generation_id)
        self.assertEqual(sheet["room"], "W1")
        self.assertEqual(sheet["scope"], "room")
        self.assertIsNone(sheet["focus"])
        self.assertEqual(picks(sheet), ["W-02", "W-03", "W-05"])
        self.assertEqual(sheet["seats"][0]["shared"], ["刻花", "青瓷"])
        self.assertEqual(sheet["seats"][1]["shared"], ["青瓷"])
        self.assertEqual(sheet["seats"][2]["shared"], ["刻花"])
        self.assertNotIn("W-06", picks(sheet))
        self.assertTrue(all(seat["room"] == "W1" for seat in sheet["seats"]))

    def test_other_wing_additions_never_change_picks_or_order(self):
        stage(self.conn, HALL_A)
        before = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        later = stage(self.conn, HALL_B, note="east wing grows")
        after = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        self.assertEqual(after["generation"], later)
        self.assertEqual(picks(after), ["W-02", "W-03", "W-05"])
        self.assertEqual(after["seats"], before["seats"])

    def test_focus_keeps_same_hall_technique_and_gallery_scope_compares_material(self):
        stage(self.conn, HALL_A)
        stage(self.conn, HALL_B, note="east wing grows")
        technique = display.related(self.conn, {"accession": "W-01", "at": 500, "focus": "青瓷"}, "viewer")
        self.assertEqual(picks(technique), ["W-02", "W-03", "W-06"])
        carved = display.related(self.conn, {"accession": "W-01", "at": 500, "focus": " 刻花 "}, "viewer")
        self.assertEqual(picks(carved), ["W-02", "W-05"])
        across = display.related(self.conn,
                                 {"accession": "W-01", "at": 500, "focus": "青瓷", "scope": "gallery"},
                                 "viewer")
        self.assertEqual(picks(across), ["E-03", "W-02", "E-01"])
        material = display.related(self.conn,
                                   {"accession": "W-04", "at": 500, "focus": "白瓷", "scope": "gallery"},
                                   "viewer")
        self.assertEqual(picks(material), ["E-03", "E-05"])
        local = display.related(self.conn, {"accession": "W-04", "at": 500, "focus": "白瓷"}, "viewer")
        self.assertEqual(local["seats"], [])

    def test_focus_and_scope_are_validated(self):
        stage(self.conn, HALL_A)
        self.assertEqual(
            self.rejects(display.related, {"accession": "W-01", "at": 500, "focus": "莲纹"}, 422, "viewer"),
            "invalid_focus")
        self.assertEqual(
            self.rejects(display.related, {"accession": "W-01", "at": 500, "focus": ""}, 400, "viewer"),
            "invalid_field")
        self.assertEqual(
            self.rejects(display.related, {"accession": "W-01", "at": 500, "focus": 7}, 400, "viewer"),
            "invalid_field")
        self.assertEqual(
            self.rejects(display.related, {"accession": "W-01", "at": 500, "scope": "wing"}, 400, "viewer"),
            "invalid_field")

    def test_late_withdrawal_and_rollback_refill_available_seats(self):
        earlier = stage(self.conn, HALL_A)
        stage(self.conn, HALL_B, note="east wing grows")
        sheet = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        self.assertEqual(picks(sheet), ["W-02", "W-03", "W-05"])
        withdrawal.recall(self.conn, {"accession": "W-02", "notice": "R-88",
                                      "reason": "lender recall", "effective": 400}, "admin")
        withdrawal.rollback(self.conn, {"to": earlier, "active": sheet["generation"],
                                        "operator": "west-desk", "reason": "label font"}, "admin")
        again = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        self.assertEqual(again["generation"], earlier)
        self.assertEqual(picks(again), ["W-03", "W-05", "W-06"])

    def test_tour_sheet_verifies_original_picks_after_display_changes(self):
        earlier = stage(self.conn, HALL_A)
        stage(self.conn, HALL_B, note="east wing grows")
        sheet = display.related(self.conn, {"accession": "W-01", "at": 500}, "viewer")
        withdrawal.recall(self.conn, {"accession": "W-02", "notice": "R-88",
                                      "reason": "lender recall", "effective": 400}, "admin")
        withdrawal.rollback(self.conn, {"to": earlier, "active": sheet["generation"],
                                        "operator": "west-desk", "reason": "label font"}, "admin")
        body = {"accession": "W-01", "generation": sheet["generation"], "at": 500,
                "seats": ["W-02", "W-03", "W-05"]}
        verified = display.verify_sheet(self.conn, body, "viewer")
        self.assertTrue(verified["match"])
        self.assertEqual(verified["expected"], ["W-02", "W-03", "W-05"])
        replayed = display.verify_sheet(self.conn, {**body, "seats": sheet["seats"]}, "viewer")
        self.assertTrue(replayed["match"])
        shuffled = display.verify_sheet(self.conn, {**body, "seats": ["W-03", "W-02", "W-05"]}, "viewer")
        self.assertFalse(shuffled["match"])
        self.assertEqual(shuffled["received"], ["W-03", "W-02", "W-05"])

    def test_tour_sheet_verification_rejects_bad_references(self):
        stage(self.conn, HALL_A)
        body = {"accession": "W-01", "generation": 99, "at": 500, "seats": []}
        self.assertEqual(self.rejects(display.verify_sheet, body, 404, "viewer"), "unknown_generation")
        missing = {"accession": "W-01", "generation": 1, "at": 500, "seats": []}
        self.assertEqual(self.rejects(display.verify_sheet, missing, 404, "viewer"), "unknown_card")
        for seats in ("W-02", ["W-02", "W-03", "W-05", "W-06"], [7]):
            bad = {"accession": "W-01", "generation": 2, "at": 500, "seats": seats}
            self.assertEqual(self.rejects(display.verify_sheet, bad, 400, "viewer"), "invalid_field")

    def test_concurrent_withdrawal_and_rollback_then_related_refills(self):
        earlier = stage(self.conn, HALL_A)
        current = stage(self.conn, HALL_B, note="east wing grows")
        self.conn.commit()
        sheet = dispatch.invoke("related-cards", {"accession": "W-01", "at": 500}, "viewer", self.path)
        self.assertEqual(picks(sheet), ["W-02", "W-03", "W-05"])
        recall = {"accession": "W-02", "notice": "R-88", "reason": "lender recall", "effective": 400}
        revert = {"to": earlier, "active": current, "operator": "west-desk", "reason": "label font"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(dispatch.invoke, "withdraw-object", recall, "admin", self.path),
                     pool.submit(dispatch.invoke, "restore-previous-display", revert, "admin", self.path)]
            for task in tasks:
                task.result()
        again = dispatch.invoke("related-cards", {"accession": "W-01", "at": 500}, "viewer", self.path)
        self.assertEqual(again["generation"], earlier)
        self.assertEqual(picks(again), ["W-03", "W-05", "W-06"])
        verified = dispatch.invoke("verify-tour-sheet",
                                   {"accession": "W-01", "generation": sheet["generation"],
                                    "at": 500, "seats": sheet["seats"]},
                                   "viewer", self.path)
        self.assertTrue(verified["match"])

    def test_thousand_card_hall_queries_meet_latency_budget(self):
        entries = []
        for number in range(10):
            loans.put_room(self.conn, {"room": f"R{number}", "name": f"性能厅{number}",
                                       "wing": "Perf"}, "admin")
        for number in range(1000):
            entries.append({"accession": f"P-{number:04d}", "room": f"R{number // 100}",
                            "title": f"性能展品{number}",
                            "labels": ["青瓷", "刻花", "莲纹"] if number == 0 else ["青瓷", "刻花"]})
        stage(self.conn, entries, note="bulk")
        body = {"accession": "P-0000", "at": 500}
        sheet = display.related(self.conn, body, "viewer")
        self.assertEqual(len(sheet["seats"]), 3)
        for _ in range(5):
            display.related(self.conn, body, "viewer")
        durations = []
        for _ in range(100):
            start = time.perf_counter()
            display.related(self.conn, body, "viewer")
            durations.append(time.perf_counter() - start)
        within = sum(1 for value in durations if value < 0.020)
        self.assertGreaterEqual(within, 95)
