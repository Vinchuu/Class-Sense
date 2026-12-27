from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from openpyxl import Workbook

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Registry, Student, review_register, read_students


class RegisterReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"list.csv"
        self.registry = Registry(self.path.with_suffix(".sqlite"))
        self.original = Student.create("01","First","A")
        self.registry.register([self.original])

    def review(self, body):
        self.path.write_text("Roll,Name,Division\n"+body, encoding="utf8")
        return review_register(self.path,self.registry.students().values())

    def test_changed_source_requires_new_preview(self):
        rows = self.review("01,First,A\n02,Second,A\n")
        self.review("01,First,A\n02,Edited,A\n")
        with self.assertRaisesRegex(ValueError, "changed after preview"):
            self.registry.import_review(rows, source=self.path)
        self.assertEqual(list(self.registry.students()), [self.original.student_id])

    def test_workbook_changes_and_equivalent_values(self):
        path = self.path.with_suffix(".xlsx")
        book = Workbook()
        book.active.append(["Roll", "Name", "Division"])
        book.active.append(["01", "First", "A"])
        book.active.append(["02", "Second", "B"])
        book.save(path)
        rows = review_register(path, self.registry.students().values())
        book.active["C3"] = "C"
        book.save(path)
        with self.assertRaisesRegex(ValueError, "changed after preview"):
            self.registry.import_review(rows, source=path)
        book.active["C3"] = " b "
        book.save(path)
        book.close()
        self.assertEqual(self.registry.import_review(rows, source=path), 1)
        self.assertIn(self.original.student_id, self.registry.students())

    def test_all_errors_and_no_partial_write(self):
        rows = self.review("01,First,A\n01,Second,B\n\n01,Duplicate,b\n02,,A\n03,Third\n")
        self.assertEqual([r.status for r in rows], ["Existing","New","Fix","Fix","Fix"])
        self.assertEqual([r.number for r in rows], [2,3,5,6,7])
        self.assertIn("row 3",rows[2].detail)
        with self.assertRaises(ValueError):
            self.registry.import_review(rows)
        self.assertEqual(list(self.registry.students()),[self.original.student_id])

    def test_conflict(self):
        rows = self.review("01,Other,a\n")
        self.assertEqual(rows[0].status,"Fix")
        self.assertIn("First",rows[0].detail)

    def test_snapshot_and_repeat(self):
        rows = self.review("01,First,A\n01,Second,B\n")
        self.path.write_text("different file")
        self.assertEqual(self.registry.import_review(rows),1)
        self.assertEqual(self.registry.import_review(self.review("01,First,A\n01,Second,B\n")),0)
        self.assertEqual(self.registry.student(self.original.student_id),self.original)

    def test_change_after_preview_rolls_back(self):
        rows = self.review("02,Second,A\n01,First,A\n")
        self.registry.remove(self.original.student_id)
        with self.assertRaisesRegex(ValueError,"changed"):
            self.registry.import_review(rows)
        self.assertFalse(self.registry.students())

    def test_replaced_identity_blocks_import_and_enrollment(self):
        rows = self.review("02,Second,A\n01,First,A\n")
        self.registry.remove(self.original.student_id)
        replacement = Student.create("01","First","A")
        self.registry.register([replacement])
        with self.assertRaisesRegex(ValueError,"changed"):
            self.registry.import_review(rows)
        with self.assertRaisesRegex(ValueError,"changed"):
            self.registry.enroll(self.original, [(b"image",None)]*5,expected_id=self.original.student_id)
        self.assertEqual(list(self.registry.students()),[replacement.student_id])
        self.assertIsNone(self.registry.reference(replacement.student_id))

    def test_insert_race_rolls_back_entire_batch(self):
        rows = self.review("02,Second,A\n03,Third,A\n")
        self.registry.register([Student.create("03","Third","A")])
        with self.assertRaisesRegex(ValueError,"changed"):
            self.registry.import_review(rows)
        self.assertEqual([s.roll for s in self.registry.students().values()],["01","03"])

    def test_large_mixed_review_preserves_keys(self):
        body = "".join(f"{i},Student {i},B\n" for i in range(1000))
        self.assertEqual(self.registry.import_review(self.review(body)),1000)
        original = set(self.registry.students())
        rows = self.review(body+"1000,Another,B\n")
        self.assertEqual(self.registry.import_review(rows),1)
        self.assertTrue(original < set(self.registry.students()))

    def test_uncalculated_formulas_are_visible_errors(self):
        book = Workbook()
        book.active.append(["Roll","Name","Division"])
        book.active.append(["=1+1","First","A"])
        book.active.append(["02","=A1","B"])
        path = self.path.with_suffix(".xlsx")
        book.save(path)
        book.close()
        self.assertEqual([r.status for r in review_register(path)],["Fix","Fix"])
        with self.assertRaisesRegex(ValueError,"Row 3"):
            read_students(path)
