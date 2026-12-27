import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Student
from core.roster import RosterSelection


class RosterTests(unittest.TestCase):
    def setUp(self):
        records = {"a":Student.create("01","Sam Lee","A"),
                   "b":Student.create("01","Sam Lee","B"),
                   "c":Student.create("02","Pending","B")}
        self.model = RosterSelection(records,["b","a","old_id"],{},["a","b","gone"])

    def test_undo_filtered_replacement_and_redo(self):
        model = self.model
        self.assertEqual(model.replace(model.visible("=01 @B")), {"a"})
        self.assertEqual(model.selected(), ["b"])
        model.undo()
        self.assertEqual(model.selected(), ["a", "b"])
        model.replace(["a", "b", "gone", "c"])
        model.undo(redo=True)
        self.assertEqual(model.selected(), ["b"])
        self.assertEqual(model.changes(), (0, 1))

    def test_new_edit_discards_redo_and_history_is_bounded(self):
        model = self.model
        model.replace([])
        model.undo()
        model.replace(["old_id"])
        self.assertFalse(model.undo(redo=True))
        self.assertEqual(model.selected(), ["old_id"])
        for i in range(150):
            model.replace(["a" if i % 2 else "b"])
        self.assertEqual(len(model.undo_stack), 100)
        for _ in range(100):
            model.undo()
        self.assertFalse(model.undo())
        self.assertEqual(model.selected(), ["a"])

    def test_search_keeps_hidden_picks(self):
        view = self.model.visible("Lee 01 SAM","B")
        self.assertEqual(view,["b"])
        self.assertIn("1 selected outside view",self.model.summary(view,"B"))
        self.model.chosen.difference_update(view)
        self.assertEqual(self.model.visible(only_selected=True),["a"])
        self.assertEqual(self.model.selected(),["a"])

    def test_pending_and_removed(self):
        self.assertEqual(self.model.unavailable,{"gone"})
        self.assertEqual(self.model.pending["B"],1)
        self.assertEqual(self.model.visible("Pending"),[])
        self.assertEqual(self.model.visible("old id"),["old_id"])
        self.assertEqual(self.model.visible("old id","A"),[])
        self.assertEqual(self.model.selected(),["a","b"])

    def test_exact_roll_respects_leading_zeroes_and_division(self):
        self.assertEqual(self.model.visible("=01 Lee"), ["a", "b"])
        self.assertEqual(self.model.visible("=01", "B"), ["b"])
        self.assertEqual(self.model.visible("=1"), [])
        self.assertEqual(self.model.visible("="), [])

    def test_import_both_formats_and_reopen(self):
        from tempfile import TemporaryDirectory
        from core.registry import Registry, review_register
        from openpyxl import Workbook
        with TemporaryDirectory() as folder:
            for size in (90, 100, 150, 200):
                values = [(f"{i//2+1:03}", f"Student {i}", "AB"[i%2]) for i in range(size)]
                for suffix in ("xlsx", "csv"):
                    path = Path(folder)/f"class-{size}.{suffix}"
                    rows = [("Roll", "Name", "Division"), *values]
                    if suffix == "xlsx":
                        book = Workbook()
                        for row in rows:
                            book.active.append(row)
                        book.save(path)
                        book.close()
                    else:
                        path.write_text("\n".join(",".join(row) for row in rows))
                    database = Path(str(path)+".sqlite")
                    registry = Registry(database)
                    self.assertEqual(registry.import_review(review_register(path)), size)
                    reopened = Registry(database)
                    records = reopened.students()
                    self.assertEqual(reopened.import_review(review_register(path, records.values())), 0)
                    self.assertCountEqual([(s.roll,s.name,s.division) for s in reopened.students().values()], values)
                    model = RosterSelection(records, list(records)[::2], {}, [])
                    self.assertEqual(sum(model.pending.values()), size//2)

    def test_exact_saved_review_search_never_uses_the_name_as_a_roll(self):
        from core.roster import review_match, review_query
        label = "SE-B / 001   Student 1001"
        self.assertTrue(review_match(label, review_query("@se-b =001 student")))
        for query in ("=1", "=1001", "@B", "@SE-A =001", "=", "=001 =002"):
            self.assertFalse(review_match(label, review_query(query)))
        self.assertFalse(review_match("Legacy 001", review_query("=001")))
        self.assertTrue(review_match("Legacy 001", review_query("001 legacy")))

    def test_combined_roster_search_and_unsaved_changes(self):
        self.assertEqual(self.model.visible("@B =01 lee"), ["b"])
        self.assertEqual(self.model.visible("@B =01", "A"), [])
        self.assertEqual(self.model.visible("@A =1"), [])
        self.assertEqual(self.model.changes(), (0,0))
        self.model.chosen.remove("a")
        self.model.chosen.add("old_id")
        self.assertEqual(self.model.changes(), (1,1))
        self.assertEqual(self.model.unavailable, {"gone"})
