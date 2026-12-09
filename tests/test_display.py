"""在线展签检索验证。"""
from domain import loans, wire, generation, withdrawal, display
from tests.setup_case import Scenario


class DisplayTests(Scenario):
    def test_scores_term_coverage_before_weight(self):
        got=display.search(self.conn,{"query":"stone dragon pottery","at":32},"viewer")
        self.assertEqual([x["accession"] for x in got["hits"]],["L-18","L-21"])
        self.assertEqual(got["hits"][0]["covered"],2)
        self.assertGreater(got["hits"][0]["score"],got["hits"][1]["score"])

    def test_gallery_card_uses_current_generation(self):
        card=display.card(self.conn,{"accession":"L-21","at":30},"viewer")
        self.assertEqual(card["title"],"Harbor water jug")
        self.assertEqual(card["through"],2)
        self.assertEqual(card["bulletin"],2)

    def test_expired_loan_detail_denied_even_when_indexed(self):
        body={"accession":"L-18","at":100}
        self.assertEqual(self.rejects(display.card,body,410),"outside_loan_period")
        result=display.search(self.conn,{"query":"dragon","at":100},"viewer")
        self.assertEqual(result["suppressed_counts"],{"outside_loan_period":1})
        self.assertEqual(result["hits"],[])

    def test_only_visible_cards_in_room_coverage(self):
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        guide=display.guide(self.conn,{"room":"W1","at":32},"viewer")
        self.assertEqual([x["accession"] for x in guide["entries"]],["L-21"])
        report=display.coverage(self.conn,{"at":32},"viewer")
        self.assertEqual(report["wings"],{"West":1})

    def test_unindexable_request_has_explicit_state(self):
        value=display.search(self.conn,{"query":"✶✷","at":32},"viewer")
        self.assertEqual(value["state"],"unindexable_query")
        self.assertEqual(value["through"],2)
        self.assertEqual(value["hits"],[])

    def test_unknown_room_does_not_widen_query(self):
        query={"query":"dragon","at":25,"room":"WX"}
        self.assertEqual(self.rejects(display.search,query,404),"unknown_room")
        loans.put_room(self.conn,{"room":"WX","name":"Annex","wing":"South"},"admin")
        result=display.search(self.conn,query,"viewer")
        self.assertEqual(result["hits"],[])
        self.assertEqual(result["suppressed_counts"],{})


    def test_wing_guide_and_card_source_use_the_same_display(self):
        guide = display.guide_by_wing(self.conn,{"wing":"West","at":25},"viewer")
        self.assertEqual(guide["rooms"][0]["name"],"石艺厅")
        entries = guide["rooms"][0]["entries"]
        evidence = {entry["accession"]:display.direct_source(
            self.conn,{"accession":entry["accession"],"at":25},"operator"
        ) for entry in entries}
        self.assertEqual(set(evidence),{"L-18","L-21"})
        self.assertEqual(evidence["L-18"]["proof"],"C-331")
        self.assertEqual(evidence["L-21"]["curator_sequence"],2)
        self.assertEqual(evidence["L-21"]["generation"],guide["generation"])

    def test_related_does_not_search_from_a_withdrawn_card(self):
        body = {"accession":"L-18","at":21}
        related = display.related(self.conn,body,"viewer")
        self.assertEqual(related["accession"],"L-18")
        self.assertEqual(related["generation"],1)
        self.assertEqual(related["related"],[])
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        self.assertEqual(self.rejects(display.related,body,410),"recalled_by_lender")
        self.assertEqual(self.rejects(display.related,{"accession":"none","at":21},404),"unknown_card")

    def test_card_source_requires_public_accessibility(self):
        withdrawal.recall(self.conn,self.data["withdrawal"],"admin")
        actual = self.rejects(display.direct_source,{"accession":"L-18","at":32},410)
        self.assertEqual(actual,"recalled_by_lender")
