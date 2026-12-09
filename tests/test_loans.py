"""借展与馆室台账验证。"""
from domain import loans, wire, generation, withdrawal, display
from tests.setup_case import Scenario


class LoansTests(Scenario):
    def test_loan_period_is_half_open(self):
        r = loans.loan(self.conn,"L-18")
        self.assertEqual(r["lender"],"南寺碑刻馆")
        self.assertIsNone(loans.eligibility(self.conn,"L-18","W1",10))
        self.assertEqual(loans.eligibility(self.conn,"L-18","W1",100),"outside_loan_period")

    def test_reject_zero_day_contract(self):
        bad = {**self.data["loans"][0],"accession":"NEW","until":10}
        self.assertEqual(self.rejects(loans.register,bad,422),"invalid_loan_window")
        self.assertEqual(self.rejects(loans.catalogue,{"lender":"l","at":True},400),"invalid_field")

    def test_closure_affects_only_its_interval(self):
        loans.register_room_outage(self.conn,{"room":"W1","from":30,"until":45,"reason":"lamp replacement"},"operator")
        self.assertEqual(loans.eligibility(self.conn,"L-18","W1",31),"gallery_closed")
        self.assertIsNone(loans.eligibility(self.conn,"L-18","W1",45))
        schedule = loans.schedule(self.conn,{"room":"W1","at":44},"viewer")
        self.assertEqual(schedule["closures"][0]["reason"],"lamp replacement")

    def test_overlapping_closure_is_rejected(self):
        notice={"room":"W1","from":24,"until":30,"reason":"conservation"}
        loans.register_room_outage(self.conn,notice,"operator")
        self.assertEqual(self.rejects(loans.register_room_outage,{**notice,"from":27},409),"closure_overlap")
        loans.register_room_outage(self.conn,{**notice,"from":30,"until":33},"operator")
        self.assertEqual(len(loans.schedule(self.conn,{"room":"W1","at":20},"viewer")["closures"]),2)

    def test_eligibility_list_is_lender_scoped(self):
        catalogue=loans.catalogue(self.conn,{"lender":"南寺碑刻馆","at":31},"operator")
        self.assertEqual([v["accession"] for v in catalogue["eligible"]],["L-18"])
        late=loans.catalogue(self.conn,{"lender":"南寺碑刻馆","at":103},"operator")
        self.assertEqual(late["eligible"],[])

    def test_new_room_appears_with_wing(self):
        row=loans.put_room(self.conn,{"room":"E3","name":"Porcelain hall","wing":"East"},"admin")
        self.assertEqual(row["wing"],"East")
        self.assertEqual(loans.schedule(self.conn,{"room":"E3","at":30},"viewer")["closures"],[])
        self.assertEqual(self.rejects(loans.schedule,{"room":"E4","at":30},404),"unknown_room")


    def test_expiry_review_preserves_boundary_and_lender(self):
        report = loans.agreements_near_expiry(self.conn,{"at":100,"through":110},"operator")
        self.assertEqual(report["from"],100)
        self.assertEqual(report["until"],110)
        self.assertEqual(len(report["agreements"]),1)
        self.assertEqual(report["agreements"][0]["accession"],"L-18")
        self.assertEqual(report["agreements"][0]["lender"],"南寺碑刻馆")
