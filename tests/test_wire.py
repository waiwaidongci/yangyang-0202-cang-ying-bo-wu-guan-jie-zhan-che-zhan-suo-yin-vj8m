"""变更流水与隔离验证。"""
from domain import loans, wire, generation, withdrawal, display
from tests.setup_case import Scenario


class WireTests(Scenario):
    def test_identical_bulletin_replay_has_same_fingerprint(self):
        first=wire.ingest(self.conn,self.data["revise"],"operator")
        other=wire.ingest(self.conn,self.data["revise"],"operator")
        self.assertEqual(first,other)
        self.assertEqual(first["state"],"accepted")
        self.assertEqual(self.conn.execute("SELECT count(*) FROM bulletin").fetchone()[0],3)

    def test_conflicting_duplicate_is_rejected(self):
        wire.ingest(self.conn,self.data["revise"],"operator")
        new={**self.data["revise"],"title":"forged title"}
        self.assertEqual(self.rejects(wire.ingest,new,409),"sequence_reused")
        self.assertIn("Dragon ridge",wire.row(self.conn,3)["content"])

    def test_unknown_accession_quarantines_original_notice(self):
        record=wire.ingest(self.conn,self.data["dirty"],"operator")
        self.assertEqual(record["state"],"quarantined")
        self.assertEqual(record["problem"],"unknown_loan")
        self.assertEqual(record["proof"],"C-334")
        self.assertEqual(record["content"],"null")

    def test_quarantine_can_be_resolved_by_its_own_proof(self):
        wire.ingest(self.conn,self.data["dirty"],"operator")
        request={"sequence":4,"proof":"C-334","reviewer":"mira","resolution":"bad import"}
        self.assertEqual(self.rejects(wire.pardon,{**request,"proof":"wrong"},409),"proof_mismatch")
        other=wire.pardon(self.conn,request,"admin")
        self.assertEqual(other["state"],"ignored")
        self.assertEqual(other["resolution"],"bad import")

    def test_watermark_peek_distinguishes_missing_from_quarantine(self):
        wire.ingest(self.conn,self.data["dirty"],"operator")
        report=wire.backlog(self.conn,{"start":2,"finish":4},"operator")
        self.assertEqual(report["missing"],[3])
        self.assertEqual(report["quarantined"],[4])
        self.assertEqual(report["ignored"],[])

    def test_normalizes_title_and_filters_invalid_labels(self):
        valid={**self.data["revise"],"title":"  Ｒｉｄｇｅ  Dragon　"}
        content,reason=wire.decode(self.conn,valid)
        self.assertIsNone(reason)
        self.assertEqual(content["title"],"Ridge Dragon")
        self.assertEqual(wire.decode(self.conn,{**valid,"labels":[10]})[1],"malformed_label_data")


    def test_quarantine_can_be_paged_without_losing_sequences(self):
        item = wire.ingest(self.conn,self.data["dirty"],"operator")
        wire.ingest(self.conn,{**self.data["dirty"],"sequence":5,"proof":"C-335"},"operator")
        page = wire.quarantine_inbox(self.conn,{"after":2,"limit":1},"operator")
        self.assertEqual(page["next_after"],4)
        self.assertEqual(page["notices"][0]["proof"],"C-334")
        second = wire.quarantine_inbox(self.conn,{"after":page["next_after"],"limit":1},"operator")
        self.assertIsNone(second["next_after"])
        self.assertEqual(second["notices"][0]["sequence"],5)
        trace = wire.proof_trail(self.conn,{"proof":"C-334"},"operator")
        self.assertEqual(trace["trail"][0]["digest"],item["digest"])
