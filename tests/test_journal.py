import tempfile
import unittest
from pathlib import Path

from taslab.journal import GENESIS, Journal, JournalBusy, JournalCorrupt, read


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "journal.jsonl"

    def write(self, count=3):
        with Journal(self.path) as journal:
            for n in range(count):
                journal.append("note", {"n": n})
            return journal.head

    def test_records_survive_reopening_and_the_chain_continues(self):
        head = self.write()
        with Journal(self.path) as journal:
            self.assertEqual([r["body"]["n"] for r in journal.records], [0, 1, 2])
            self.assertEqual(journal.head, head)
            self.assertEqual(journal.records[0]["prev"], GENESIS)
            journal.append("note", {"n": 3})
        records, new_head, torn = read(self.path)
        self.assertEqual((len(records), torn), (4, 0))
        self.assertNotEqual(new_head, head)

    def test_a_torn_last_line_is_discarded_on_open_but_reported_by_read(self):
        head = self.write()
        size = self.path.stat().st_size
        with self.path.open("ab") as file:
            file.write(b'{"seq":3,"kind":"note","pre')
        self.assertEqual(read(self.path)[2], 27)
        self.assertEqual(self.path.stat().st_size, size + 27)       # read() changed nothing
        with Journal(self.path) as journal:
            self.assertEqual((len(journal.records), journal.head), (3, head))
            journal.append("note", {"n": 3})
        self.assertEqual(len(read(self.path)[0]), 4)

    def test_any_edit_to_a_complete_record_is_detected(self):
        self.write()
        original = self.path.read_bytes()
        lines = original.split(b"\n")
        tampered = [
            original.replace(b'"n":1', b'"n":7'),                         # changed body
            b"\n".join(lines[:1] + lines[2:]),                            # dropped record
            b"\n".join([lines[1], lines[0]] + lines[2:]),                 # reordered
            original.replace(b'"seq":2}', b'"seq": 2}'),                  # non-canonical bytes
            lines[0] + b"\nnot json\n" + b"\n".join(lines[1:]),
        ]
        for data in tampered:
            self.assertNotEqual(data, original)
            self.path.write_bytes(data)
            with self.subTest(data=data[:40]):
                with self.assertRaises(JournalCorrupt):
                    read(self.path)
                with self.assertRaises(JournalCorrupt):
                    Journal(self.path)

    def test_malformed_records_are_corrupt_even_when_the_chain_is_right(self):
        import hashlib
        import json
        for label, record in {
            "boolean seq": {"body": {}, "kind": "note", "prev": GENESIS, "seq": False},
            "float seq": {"body": {}, "kind": "note", "prev": GENESIS, "seq": 0.0},
            "extra key": {"body": {}, "extra": 1, "kind": "note", "prev": GENESIS, "seq": 0},
            "no kind": {"body": {}, "prev": GENESIS, "seq": 0},
            "no body": {"kind": "note", "prev": GENESIS, "seq": 0},
            "list body": {"body": [], "kind": "note", "prev": GENESIS, "seq": 0},
            "number kind": {"body": {}, "kind": 3, "prev": GENESIS, "seq": 0},
        }.items():
            self.path.write_bytes(json.dumps(record, sort_keys=True, separators=(",", ":")).encode() + b"\n")
            with self.subTest(record=label), self.assertRaises(JournalCorrupt):
                read(self.path)
        for label, data in {"lone newline": b"\n", "blank line": b"\n\n", "deep": b"[" * 100000 + b"\n",
                            "nan": b'{"body":NaN,"kind":"x","prev":"' + GENESIS.encode() + b'","seq":0}\n'}.items():
            self.path.write_bytes(data)
            with self.subTest(data=label), self.assertRaises(JournalCorrupt):
                read(self.path)

    def test_an_empty_file_is_an_empty_journal(self):
        self.path.write_bytes(b"")
        self.assertEqual(read(self.path), ([], GENESIS, 0))

    def test_only_one_writer_at_a_time(self):
        with Journal(self.path) as first:
            first.append("note", {"n": 0})
            with self.assertRaises(JournalBusy):
                Journal(self.path)
            self.assertEqual(len(read(self.path)[0]), 1)          # readers are not blocked
        with Journal(self.path) as again:
            self.assertEqual(len(again.records), 1)

    def test_truncating_whole_records_leaves_a_valid_shorter_journal(self):
        self.write(5)
        lines = self.path.read_bytes().split(b"\n")
        self.path.write_bytes(b"\n".join(lines[:2]) + b"\n")
        self.assertEqual(len(read(self.path)[0]), 2)


if __name__ == "__main__":
    unittest.main()
