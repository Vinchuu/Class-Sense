"""Register operations use disposable Windows databases and synthetic vectors."""
import json
from pathlib import Path
import sys
from datetime import datetime
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Student,validate_sample,unit
from core.terms import Terms, MAIN
from core.register_backup import save_backup,restore_backup,snapshots,prune
from core.history import History
from core.attendance import Capture,Lecture,Policy
from core.diagnostics import check_register
from core.database import FaceDatabase
from face_recognition_module import FaceRecognitionModule


class RegisterLife(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.terms = Terms(self.root)
        self.r = self.terms.active()
        self.s = Student.create("01","Example","A")
        self.pic = cv2.imencode(".jpg",np.zeros((90,90,3),np.uint8))[1].tobytes()
        self.vector = unit(np.ones(512))
        self.key = self.r.enroll(self.s,[(self.pic,self.vector)]*5)
        self.r.approve(self.key,self.vector)
        self.r.roster_path.write_text(json.dumps({"Math":[self.key],"Other":["outside"]}))

    def test_transfer_preview_counts_only_moves(self):
        self.r.register([Student.create("1", "Other", "B")])
        selection = list(self.r.students().values())
        self.assertEqual(self.r.preview_transfer(selection, " b "), ("B", 1, []))
        self.assertEqual(self.r.preview_transfer([self.r.student(self.key)], "A"), ("A", 0, []))
        self.assertFalse(self.r.needs_review("Math"))
        self.assertEqual(self.r.student(self.key).division, "A")

    def test_preview_detects_existing_and_incoming_roll_collisions(self):
        self.r.register([Student.create("01", "Other", "B"), Student.create("02", "Third", "A"),
                         Student.create("02", "Fourth", "C")])
        selection = [s for s in self.r.students().values() if s.division != "C"]
        self.assertEqual(self.r.preview_transfer(selection, "C"), ("C", 3, ["01", "02"]))
        self.assertFalse(self.r.needs_review("Math"))
        self.r.transfer([self.r.student(self.key)], "D")
        with self.assertRaisesRegex(ValueError, "selection changed"):
            self.r.preview_transfer(selection, "C")

    def test_bulk_transfer_is_atomic(self):
        second = Student.create("02","Two","A")
        self.r.register([second,Student.create("02","Three","B")])
        with self.assertRaises(ValueError):
            self.r.transfer([self.s,second],"B")
        self.assertEqual(self.r.student(self.key),self.s)
        self.assertFalse(self.r.needs_review("Math"))
        self.assertEqual(self.r.transfer([self.s,second],"C"),2)
        self.assertTrue(self.r.needs_review("Math"))
        self.assertFalse(self.r.needs_review("Other"))
        self.assertEqual(self.r.reference(self.key),self.pic)
        with self.assertRaises(ValueError):
            self.r.transfer([self.s,second],"D")

    def test_quality_lifecycle(self):
        student = Student.create("02","Another","A")
        key = self.r.enroll(student,[(self.pic,self.vector)]*5,
                            ratings=[(90,"Clear photo")]*4+[(70,"Move closer")])
        expected = ([("A",1,5,86.0,70)],[("Move closer",1)],2)
        self.assertEqual(self.r.quality_summary(),expected)
        backup = save_backup(self.r)
        self.r.recycle(key)
        self.assertEqual(self.r.quality_summary(),([],[],1))
        self.r.recover_student(key)
        self.assertEqual(self.r.quality_summary(),expected)
        self.r.remove(key)
        restore_backup(self.r,backup)
        self.assertEqual(self.r.quality_summary(),expected)
        name = self.terms.create(2026,1,self.r)
        self.assertEqual(self.terms.open(name).quality_summary(),expected)

    def test_review_uses_closest_reference(self):
        vectors = np.eye(5,512,dtype=np.float32)
        photos = [cv2.imencode(".jpg",np.full((60,60,3),20*i,np.uint8))[1].tobytes() for i in range(5)]
        key = self.r.enroll(Student.create("02","Two","A"),list(zip(photos,vectors)))
        self.assertEqual(self.r.reference(key,vectors[3]),photos[3])
        self.assertEqual(self.r.reference(key),photos[0])

    def test_offline_lock_and_journal(self):
        import msvcrt
        from core.offline_restore import recover
        backup = save_backup(self.r)
        with (self.root/"classsense.lock").open("a+b") as lock:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            with self.assertRaisesRegex(ValueError,"Close ClassSense"):
                recover(self.root,MAIN,backup)
        Path(str(self.r.path)+"-wal").touch()
        with self.assertRaisesRegex(ValueError,"pending transaction"):
            recover(self.root,MAIN,backup)
        self.assertFalse(list(self.root.glob("previous-*")))

    def test_verify_backup_without_writing(self):
        from core.register_backup import verify_backup
        backup = save_backup(self.r)
        self.r.remove(self.key)
        before = self.r.path.read_bytes()
        self.assertEqual(verify_backup(self.r,backup),(1,1,5))
        self.assertEqual(snapshots(self.r),[backup])
        backup.write_bytes(backup.read_bytes()[:-8])
        with self.assertRaises(ValueError):
            verify_backup(self.r,backup)
        self.assertEqual(self.r.path.read_bytes(),before)

    def test_missing_semester_recovery(self):
        from core.offline_restore import recover
        name = self.terms.create(2026,1,self.r)
        term = self.terms.open(name)
        backup = save_backup(term)
        term.path.unlink()
        self.assertNotIn(name,self.terms.names())
        self.assertIn(name,self.terms.names(recovery=True))
        with self.assertRaises(ValueError):
            self.terms.open(name)
        self.assertFalse(term.path.exists())
        self.assertIsNone(recover(self.root,name,backup))
        self.assertEqual(self.terms.open(name).reference(self.key),self.pic)

    def test_offline_recovery(self):
        from core.offline_restore import recover
        backup = save_backup(self.r)
        good = backup.read_bytes()
        self.r.path.write_bytes(b"damaged database")
        backup.write_bytes(b"bad backup")
        with self.assertRaises(ValueError):
            recover(self.root,MAIN,backup)
        self.assertEqual(self.r.path.read_bytes(),b"damaged database")
        backup.write_bytes(good)
        saved = recover(self.root,MAIN,backup)
        self.assertEqual(saved.read_bytes(),b"damaged database")
        reopened = self.terms.active()
        self.assertEqual(reopened.reference(self.key),self.pic)
        self.assertTrue(reopened.needs_review("Math"))

    def test_transfer_preserves_photos_and_blocks_roster(self):
        self.r.edit(self.s,"02","Renamed","b")
        self.assertEqual(self.r.student(self.key).label,"B / 02   Renamed")
        self.assertTrue(self.r.needs_review("Math"))
        self.assertFalse(self.r.needs_review("Other"))
        self.r.reviewed("Math")
        self.assertFalse(self.r.needs_review("Math"))
        self.assertEqual(self.r.reference(self.key),self.pic)
        self.assertIn(self.key,self.r.gallery()[1])
        with self.assertRaises(ValueError):
            self.r.edit(self.s,"03","Stale","C")

    def test_duplicate_transfer_rolls_back(self):
        self.r.register([Student.create("02","Other","B")])
        with self.assertRaises(ValueError):
            self.r.edit(self.s,"02","Name","B")
        self.assertEqual(self.r.student(self.key),self.s)
        self.assertFalse(self.r.needs_review("Math"))

    def test_deletion_collision_and_recovery(self):
        self.r.recycle(self.key)
        self.assertFalse(self.r.students())
        self.assertFalse(self.r.gallery()[0])
        other = Student.create("01","Different","A")
        self.r.register([other])
        with self.assertRaises(ValueError):
            self.r.recover_student(self.key)
        self.assertEqual(len(self.r.removed()),1)
        self.r.remove(other.student_id)
        self.r.recover_student(self.key)
        self.assertEqual(self.r.reference(self.key),self.pic)
        self.assertEqual([len(t[self.key]) for t in self.r.gallery()],[5,1])
        self.assertFalse(self.r.removed())

    def test_expired_and_purged(self):
        self.r.recycle(self.key)
        with self.r.connect() as db:
            db.execute("UPDATE removed SET expires='2001-01-01'")
        with self.assertRaises(ValueError):
            self.r.recover_student(self.key)
        self.assertFalse(self.r.removed())

    def test_snapshot_restore_and_undo(self):
        backup = save_backup(self.r,True)
        self.assertIsNone(save_backup(self.r,True))
        self.assertNotIn(self.key.encode(),backup.read_bytes())
        self.r.edit(self.s,"02","New","B")
        safety = restore_backup(self.r,backup)
        self.assertTrue(self.r.needs_review("Math"))
        self.assertEqual(self.r.student(self.key),self.s)
        self.assertEqual(self.r.reference(self.key),self.pic)
        restore_backup(self.r,safety)
        self.assertEqual(self.r.student(self.key).name,"New")

    def test_undo_restores_recovery_entry_and_original_expiry(self):
        before = save_backup(self.r)
        self.r.recycle(self.key)
        removed = self.r.removed()
        messages = []
        safety = restore_backup(self.r,before,progress=messages.append)
        self.assertFalse(self.r.removed())
        self.assertTrue(safety.stem.endswith("_safety"))
        self.assertTrue(any("5 of 5" in text for text in messages))
        restore_backup(self.r,safety)
        self.assertEqual(self.r.removed(),removed)
        self.r.recover_student(self.key)
        self.assertEqual(self.r.reference(self.key),self.pic)

    def test_bad_snapshot_and_retention(self):
        path = save_backup(self.r)
        path.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            restore_backup(self.r,path)
        self.assertEqual(self.r.reference(self.key),self.pic)
        old = path.rename(path.with_name("2001-01-01_test.csreg"))
        prune(self.r)
        self.assertFalse(old.exists())

    def test_multiblock_restore_rejects_truncation_and_wrong_term(self):
        from core.register_backup import read_snapshot,write_snapshot
        source = self.root/"payload"
        source.write_bytes(b"classroom" * 250000)
        snapshot = self.root/"test.csreg"
        write_snapshot(source,snapshot,"2026-27 S1")
        target = self.root/"output"
        read_snapshot(snapshot,target,"2026-27 S1")
        self.assertEqual(target.read_bytes(),source.read_bytes())
        with self.assertRaises(ValueError):
            read_snapshot(snapshot,self.root/"other","2026-27 S2")
        snapshot.write_bytes(snapshot.read_bytes()[:-8])
        with self.assertRaises(ValueError):
            read_snapshot(snapshot,self.root/"partial","2026-27 S1")

    def test_permanent_removal_and_retention_limit(self):
        self.r.recycle(self.key)
        self.r.forget(self.key)
        with self.assertRaises(ValueError):
            self.r.recover_student(self.key)
        for _ in range(8):
            save_backup(self.r)
        self.assertEqual(len(snapshots(self.r)),7)

    def test_reuse_single_reference(self):
        db = FaceDatabase(self.root/"legacy.pkl")
        db.data={"a":list(np.eye(5,512,dtype=np.float32))}
        with self.assertRaisesRegex(ValueError,"already enrolled"):
            validate_sample(db.data["a"][0],[],db,Policy())

    def test_duplicate_in_last_chunk_returns_first_owner_without_rescanning(self):
        from core.registry import DuplicateFace
        db = FaceDatabase(self.root/"legacy.pkl")
        a, b = np.eye(2,512,dtype=np.float32)
        db.data = {str(i): [a]*5 for i in range(514)}
        db.data["256"] = [a,a,a,a,b]
        db.data["513"] = [b,a,a,a,a]
        with patch.object(db, "best_match", side_effect=AssertionError("Repeated gallery scan")):
            with self.assertRaises(DuplicateFace) as caught:
                validate_sample(b, [], db, Policy())
        self.assertEqual(caught.exception.key, "256")

    def test_chunked_enrollment_preserves_shortlist_and_last_probe_peak(self):
        db = FaceDatabase(self.root/"legacy.pkl")
        rng = np.random.default_rng(18)
        data = rng.standard_normal((523,5,512),dtype=np.float32)
        data /= np.linalg.norm(data,axis=2,keepdims=True)
        db.data = {str(i):list(row) for i,row in enumerate(data)}
        db.data["legacy"] = [data[0,0]]
        for probes in (data[1,:1],data[1]):
            actual, peak, owner = db.enrollment_matches(probes,include_owner=True)
            self.assertEqual(actual, db.candidates(probes))
            self.assertAlmostEqual(peak,1.,places=5)
            self.assertEqual(owner, "1")

    def test_repeated_gallery_match(self):
        db = FaceDatabase(self.root/"legacy.pkl")
        eye = np.eye(7,512,dtype=np.float32)
        db.data={"a":[eye[0]]*5}
        probes = [unit(.56*eye[0]+.72*eye[1]+.41*eye[i]) for i in range(2,7)]
        with self.assertRaisesRegex(ValueError,"Several photos"):
            validate_sample(probes[-1],probes[:-1],db,Policy())

    def test_bad_vector_in_snapshot_keeps_active_register(self):
        from core.protection import protect
        with self.r.connect() as db:
            db.execute("UPDATE originals SET vector=? WHERE position=1",(protect(bytes(2048)),))
        broken = save_backup(self.r)
        with self.r.connect() as db:
            db.execute("UPDATE originals SET vector=? WHERE position=1",(protect(self.vector.tobytes()),))
        with self.assertRaises(ValueError):
            restore_backup(self.r,broken)
        self.assertTrue(all(np.isclose(np.linalg.norm(v),1) for v in self.r.gallery()[0][self.key]))

    def test_one_pass_enrollment_matches_separate_queries(self):
        db = FaceDatabase(self.root/"legacy.pkl")
        rng = np.random.default_rng(11)
        db.data = {name:[unit(rng.normal(size=512)) for _ in range(size)]
                   for name,size in [("first",5),("second",1),("third",4)]}
        probes = [unit(rng.normal(size=512)) for _ in range(5)]
        rankings,peak = db.enrollment_matches(probes)
        self.assertEqual(rankings,db.candidates(probes))
        self.assertAlmostEqual(peak,db.best_match(probes[-1],top_k=1)[0][1],places=5)

    def test_quality(self):
        score,hint = FaceRecognitionModule.photo_quality(180,150,130,1,0)
        weak,tip = FaceRecognitionModule.photo_quality(80,22,130,.9,14)
        self.assertEqual(score,100)
        self.assertLess(weak,score)
        self.assertIn("focus",tip)

    def test_term_boundaries(self):
        empty = self.terms.create(2026,1)
        self.terms.activate(empty)
        self.assertFalse(self.terms.active().students())
        self.assertFalse(self.terms.active().roster_path.exists())
        copy = self.terms.create(2026,2,self.r)
        target = self.terms.open(copy)
        self.assertEqual(target.reference(self.key),self.pic)
        self.assertFalse(target.gallery()[1])
        target.edit(self.s,"03","New","C")
        self.terms.activate(MAIN)
        self.assertEqual(self.terms.active().student(self.key),self.s)
        with self.assertRaises(ValueError):
            self.terms.create(2026,1)
        with self.assertRaises(ValueError):
            self.terms.activate("../unsafe")

    def test_history_separate_month_and_recovery(self):
        history = History(self.root/"reports")
        for i in range(2):
            lecture = Lecture("Math",(self.key,),Policy(),"09:00",term=f"2026-27 S{i+1}")
            view = Capture("09:00",[],self.pic,1,1)
            history.checkpoint(lecture,[view],[])
            recovered = history.recover(lecture.draft_id)
            self.assertEqual(recovered.term,lecture.term)
            history.save(str(i),recovered,"10:00",datetime.now())
        self.assertEqual(len(history.month(lecture.day[:7])),2)
        self.assertEqual(len(history.find_lectures("2026-27 S2")),1)

    def test_health(self):
        total,ready,checks = check_register(self.r,History(self.root/"reports"))
        self.assertEqual((total,ready),(1,1))
        self.assertEqual(sum(checks.values()),1)
        with self.r.connect() as db:
            db.execute("UPDATE originals SET image=?,vector=? WHERE position=1",(b"bad",b"bad"))
        _,_,checks = check_register(self.r)
        self.assertEqual(checks["Unreadable photos"],1)
        self.assertEqual(checks["Invalid embeddings"],1)
