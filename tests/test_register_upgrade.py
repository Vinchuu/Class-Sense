"""Exercise upgrades, roll reuse, and classroom size imports without live student data."""
import json
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Registry, Student, read_students, unit
from core.attendance import Capture, Detection, Lecture, Policy
from core.history import History
from core.protection import protect


class RegisterTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/"students.sqlite"
        self.samples = [(b"photo",np.ones(512))]*5

    def old(self, duplicate=False):
        with sqlite3.connect(self.path) as db:
            db.executescript("""
                CREATE TABLE students(prn TEXT PRIMARY KEY,roll TEXT,name TEXT,division TEXT);
                CREATE TABLE originals(prn TEXT REFERENCES students ON DELETE CASCADE,position INTEGER,
                    image BLOB,vector BLOB,PRIMARY KEY(prn,position));
                CREATE TABLE adaptations(prn TEXT REFERENCES students ON DELETE CASCADE,day TEXT,
                    vector BLOB,PRIMARY KEY(prn,day));
                INSERT INTO students VALUES('OLD001','01','One','a');
            """)
            db.execute("INSERT INTO students VALUES('OLD002','01','Two',?)", ("A" if duplicate else "B",))
            vector = protect(unit(np.ones(512)).tobytes())
            for i in range(1,6):
                db.execute("INSERT INTO originals VALUES('OLD001',?,?,?)",(i,protect(b"photo"),vector))
            db.execute("INSERT INTO adaptations VALUES('OLD001','2026-01-01',?)",(vector,))
        db.close()

    def test_upgrade(self):
        self.old()
        path = self.root/"lecture_rosters.json"
        path.write_text('{"Math":["OLD001","OLD002"]}')
        history = History(self.root/"reports")
        capture = Capture("09:00",[Detection((0,0,40,40),"OLD001",.8,"strong")],b"photo",1,1)
        labels = {"OLD001":"A / 01   One   [OLD001]"}
        lecture = Lecture("Math",("OLD001",),Policy(),"09:00",[capture],labels=labels)
        history.save("past",lecture,"10:00",datetime.now())
        history.checkpoint(lecture,[capture],[])
        registry = Registry(self.path)
        a,b = list(registry.students())
        self.assertEqual(json.loads(path.read_text()), {"Math":[a,b]})
        self.assertEqual(registry.reference(a),b"photo")
        self.assertEqual([len(t[a]) for t in registry.gallery()], [5,1])
        self.assertEqual(history.paired("past")[0][1],a)
        self.assertEqual(history.paired("past")[0][4], "A / 01   One")
        self.assertEqual(history.views("past")[0]["faces"][0][0],a)
        draft = history.recover(lecture.draft_id)
        self.assertEqual(draft.roster,(a,))
        self.assertEqual(draft.label(a),"A / 01   One")
        self.assertEqual(draft.captures[0].detections[0].student,a)
        self.assertEqual(list(Registry(self.path).students()),[a,b])
        with registry.connect() as db:
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertNotIn("prn"," ".join(r[0] or "" for r in db.execute("SELECT sql FROM sqlite_master")))

    def test_collision_keeps_old_database(self):
        self.old(duplicate=True)
        with self.assertRaisesRegex(ValueError,"duplicate"):
            Registry(self.path)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(prn) FROM originals").fetchone()[0],5)
        db.close()

    def test_roll_reuse(self):
        r = Registry(self.path)
        s = Student.create("01","First","a")
        r.register([s])
        self.assertEqual(r.enroll(Student.create("01","First","A"),self.samples),s.student_id)
        r.approve(s.student_id,np.ones(512))
        r.remove(s.student_id)
        new = r.enroll(Student.create("01","Second","A"),self.samples)
        self.assertNotEqual(new,s.student_id)
        self.assertFalse(r.gallery()[1])
        self.assertIsNone(r.reference(s.student_id))

    def test_excel_template(self):
        from core.registry import register_template
        from openpyxl import load_workbook
        path = self.root / "class.xlsx"
        register_template(path)
        book = load_workbook(path)
        self.assertEqual([c.value for c in book.active[1]],["Roll","Name","Division"])
        self.assertEqual(book.active["A2"].number_format, "@")
        for cell,value in zip(book.active[2],(1,"Sample","A")):
            cell.value = value
        book.active["A2"].number_format = "000"
        book.save(path)
        book.close()
        self.assertEqual(read_students(path),[Student.create("001","Sample","A")])

    def test_class_sizes(self):
        for size in (90,100,150,200):
            with self.subTest(size=size):
                path = self.root/f"{size}.sqlite"
                file = self.root/"register.csv"
                file.write_text("Roll,Name,Division\n"+"".join(
                    f"{i%100+1:03},Name {i},{'A' if i<100 else 'B'}\n" for i in range(size)))
                registry = Registry(path)
                self.assertEqual(registry.register(read_students(file)),size)
                self.assertEqual(registry.register(read_students(file)),0)
                self.assertEqual(len(Registry(path).students()),size)
                self.assertEqual(next(iter(registry.students().values())).roll,"001")
