"""增量倒排发布验证。"""
from domain import loans, wire, generation, withdrawal, display
from tests.setup_case import Scenario


class GenerationTests(Scenario):
    def test_increment_replaces_only_changed_postings(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        made=generation.build(self.conn,{"through":3,"note":"new label"},"operator")
        self.assertEqual(made["cards"],2)
        self.assertFalse(made["active"])
        rows=self.conn.execute("SELECT accession,title,source FROM card WHERE generation=? ORDER BY accession",(made["id"],))
        self.assertEqual([tuple(row) for row in rows],[("L-18","Dragon ridge rubbing",3),("L-21","Harbor water jug",2)])

    def test_publication_rejects_competing_draft_from_old_parent(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        drafts=[generation.build(self.conn,{"through":3,"note":note},"operator") for note in ("one","two")]
        generation.activate(self.conn,{"generation":drafts[0]["id"],"curator":"west"},"admin")
        self.assertEqual(self.rejects(generation.activate,{"generation":drafts[1]["id"],"curator":"west"},409),
                         "stale_generation")
        self.assertEqual(generation.active(self.conn)["id"],drafts[0]["id"])

    def test_gap_prevents_creating_generation(self):
        wire.ingest(self.conn,self.data["dirty"],"operator")
        report=generation.build(self.conn,{"through":4,"note":"bad import"},"operator")
        self.assertEqual(report["status"],"awaiting_bulletins")
        self.assertEqual(report["missing"],[3])
        self.assertEqual(report["quarantined"],[4])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM generation").fetchone()[0],1)

    def test_ignored_event_advances_without_index_mutation(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        wire.ingest(self.conn,self.data["dirty"],"operator")
        wire.pardon(self.conn,{"sequence":4,"proof":"C-334","reviewer":"gab","resolution":"bad identifier"},"admin")
        draft=generation.build(self.conn,{"through":4,"note":"continue"},"operator")
        self.assertEqual(draft["watermark"],4)
        self.assertEqual(draft["cards"],2)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM card WHERE source=4").fetchone()[0],0)

    def test_normalization_retains_han_and_ascii(self):
        result=generation.tokens(" 瓷青 瓷青 ＳＯＮＧ-42")
        self.assertEqual(result["瓷"],2)
        self.assertEqual(result["青"],2)
        self.assertEqual((result["song"],result["42"]),(1,1))

    def test_prepared_generation_does_not_leak_into_search(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        draft=generation.build(self.conn,{"through":3,"note":"new"},"operator")
        result=display.search(self.conn,{"query":"ridge","at":32},"viewer")
        self.assertFalse(draft["active"])
        self.assertEqual(result["hits"],[])
        self.assertEqual(result["through"],2)


    def test_differences_include_pristine_label_as_prior_title(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        prepared = generation.build(self.conn,{"through":3,"note":"correct title"},"operator")
        report = generation.changed_cards(self.conn,{"generation":prepared["id"]},"operator")
        self.assertEqual(report["compared_to"],1)
        self.assertEqual(len(report["cards"]),1)
        edited = report["cards"][0]
        self.assertEqual(edited["title"],"Dragon ridge rubbing")
        self.assertEqual(edited["previous_title"],"Stone dragon rubbing")
        self.assertEqual(edited["source"],3)
