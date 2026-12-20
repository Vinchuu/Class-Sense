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
