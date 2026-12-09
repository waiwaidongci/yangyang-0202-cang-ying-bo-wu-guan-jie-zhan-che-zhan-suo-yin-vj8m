"""独立撤展与回滚验证。"""
from domain import loans, wire, generation, withdrawal, display
from tests.setup_case import Scenario


class WithdrawalTests(Scenario):
    def test_recall_takes_effect_in_every_generation(self):
        before=withdrawal.visibility_report(self.conn,{"generation":1,"at":32},"operator")
        self.assertIn("L-18",before["visible"])
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        after=withdrawal.visibility_report(self.conn,{"generation":1,"at":32},"operator")
        self.assertEqual(after["suppressed"]["L-18"],"recalled_by_lender")
        self.assertIn("L-21",after["visible"])

    def test_rewind_does_not_revive_withdrawn_object(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        draft=generation.build(self.conn,{"through":3,"note":"new"},"operator")
        generation.activate(self.conn,{"generation":draft["id"],"curator":"west"},"admin")
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        entry=withdrawal.rollback(self.conn,{"to":1,"active":draft["id"],"reason":"label issue","operator":"west"},"admin")
        self.assertEqual(entry["through"],2)
        self.assertEqual(display.search(self.conn,self.data["query"],"viewer")["hits"],[])

    def test_recall_is_immutable_but_retries_idempotent(self):
        original=withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        self.assertEqual(withdrawal.recall(self.conn,self.data["withdrawal"],"admin"),original)
        self.assertEqual(self.rejects(withdrawal.recall,{**self.data["withdrawal"],"reason":"amended"},409),"fixed_notice")
        self.assertEqual(withdrawal.recall_history(self.conn,{"accession":"L-18"},"operator")["withdrawal"],original)

    def test_future_recall_does_not_hide_before_its_effective_time(self):
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        before=withdrawal.visibility_report(self.conn,{"generation":1,"at":30},"operator")
        self.assertIn("L-18",before["visible"])
        after=withdrawal.visibility_report(self.conn,{"generation":1,"at":31},"operator")
        self.assertNotIn("L-18",after["visible"])

    def test_early_or_wrong_rollback_cannot_replace_pointer(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        draft=generation.build(self.conn,{"through":3,"note":"new"},"operator")
        self.assertEqual(self.rejects(withdrawal.rollback,{"to":draft["id"],"active":1},422),
                         "invalid_revert_target")
        self.assertEqual(self.rejects(withdrawal.rollback,{"to":1,"active":draft["id"]},409),"active_changed")
        self.assertEqual(withdrawal.rollback_history(self.conn,{"limit":10},"operator"),[])

    def test_closure_and_recall_reasons_independent(self):
        loans.register_room_outage(self.conn,{"room":"W1","from":20,"until":30,"reason":"fixture repair"},"operator")
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        report=withdrawal.visibility_report(self.conn,{"generation":1,"at":24},"operator")
        self.assertEqual(set(report["suppressed"].values()),{"gallery_closed"})
        later=withdrawal.visibility_report(self.conn,{"generation":1,"at":31},"operator")
        self.assertEqual(later["suppressed"],{"L-18":"recalled_by_lender"})


    def test_public_access_cannot_read_recalled_card_by_backdating(self):
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        audit = withdrawal.recall_impact(self.conn,{"accession":"L-18"},"operator")
        self.assertTrue(audit["is_publicly_suppressed"])
        self.assertEqual(audit["indexed_in"][0]["source"],1)
        historic = withdrawal.visibility_report(self.conn,{"generation":1,"at":20},"operator")
        self.assertIn("L-18",historic["visible"])
        error = self.rejects(display.card,{"accession":"L-18","at":20},410)
        self.assertEqual(error,"recalled_by_lender")
        report = display.search(self.conn,{"query":"dragon","at":20},"viewer")
        self.assertEqual(report["hits"],[])
