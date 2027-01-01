"""Division and roll enrollment, protected references, and reviewed appearance updates."""
import csv
from base64 import b64encode, b64decode
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from uuid import uuid4
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from core.protection import protect, unprotect


@dataclass(frozen=True)
class Student:
    roll: str
    name: str
    division: str
    student_id: str = field(default_factory=lambda: uuid4().hex, compare=False)

    @classmethod
    def create(cls, roll, name, division):
        fields = [str(v).strip() if v is not None else "" for v in (roll, name, division)]
        if any(not v or len(v) > 100 or not v.isprintable() for v in fields):
            raise ValueError("Enter a roll number, full name and division.")
        roll, name, division = fields
        if not roll[0].isalnum() or not division[0].isalnum():
            raise ValueError("Start the roll number and division with a letter or number.")
        return cls(roll.upper(), name, division.upper())

    @property
    def label(self):
        return f"{self.division} / {self.roll}   {self.name}"


def register_template(path):
    """Produce a blank register that keeps typed rolls such as 001 as text."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.comments import Comment

    book = Workbook()
    sheet = book.active
    sheet.title = "Students"
    sheet.append(["Roll", "Name", "Division"])
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 27
    for cell, width, hint in zip(sheet[1], (18, 38, 20), (
            "Keep leading zeros. Each roll must be unique within its division.",
            "Enter the full name used on attendance reports.",
            "Include the year or section when multiple groups use the same roll numbers.")):
        cell.fill = PatternFill("solid", fgColor="335EDC")
        cell.font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center", indent=1)
        cell.comment = Comment(hint, "ClassSense")
        col = sheet.column_dimensions[cell.column_letter]
        col.width = width
        col.number_format = "@"
    for row in sheet.iter_rows(min_row=2, max_row=201, max_col=3):
        for cell in row:
            cell.number_format = "@"
    book.save(path)


def excel_value(cell):
    value = cell.value
    if isinstance(value,int) and re.fullmatch("0{2,40}",cell.number_format or ""):
        return str(value).zfill(len(cell.number_format))
    return value


@dataclass(frozen=True)
class RegisterRow:
    number: int
    values: tuple
    student: Student | None
    status: str
    detail: str = ""


def _register_rows(path):
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        with closing(load_workbook(path, read_only=True, data_only=False)) as book:
            for number, row in enumerate(book.worksheets[0].iter_rows(), 1):
                yield number, [excel_value(c) for c in row], {
                    i for i,c in enumerate(row) if c.data_type in ("f","e")}
    else:
        with path.open(encoding="utf-8-sig", newline="") as file:
            for number, row in enumerate(csv.reader(file, strict=True), 1):
                yield number, row, set()


def review_register(path, existing=()):
    """Return the whole preview without touching the registry."""
    with closing(_register_rows(path)) as rows:
        first = next(rows, None)
        if first is None:
            raise ValueError("The register is empty.")
        aliases = {"rollno":"roll", "rollnumber":"roll", "fullname":"name", "div":"division"}
        columns = [re.sub("[^a-z]", "", str(v).lower()) for v in first[1]]
        columns = [aliases.get(key,key) for key in columns]
        fields = ("Roll", "Name", "Division")
        if any(columns.count(key.lower()) != 1 for key in fields):
            raise ValueError("Use one column each for Roll, Name and Division.")
        indices = [columns.index(key.lower()) for key in fields]
        known = {(s.division,s.roll):s for s in existing}
        seen = {}
        result = []
        for number, row, invalid in rows:
            if not any(value is not None and str(value).strip() for value in row):
                continue
            values = tuple(str(row[i]).strip() if i<len(row) and row[i] is not None else ""
                           for i in indices)
            try:
                bad = [field for field,i in zip(fields,indices) if i in invalid]
                if bad:
                    raise ValueError("Use plain values in " + ", ".join(bad) + ".")
                missing = [field for field,v in zip(fields,values) if not v]
                if missing:
                    raise ValueError("Missing " + ", ".join(missing) + ".")
                student = Student.create(*values)
                key = student.division,student.roll
                if key in seen:
                    raise ValueError(f"Same division and roll as row {seen[key]}.")
                seen[key] = number
                if key in known and known[key] != student:
                    raise ValueError(f"Already registered to {known[key].name}.")
                status = "Existing" if key in known else "New"
                result.append(RegisterRow(number,(student.roll,student.name,student.division),
                                          known.get(key,student),status))
            except ValueError as exc:
                result.append(RegisterRow(number,values,None,"Fix",str(exc)))
    if not result:
        raise ValueError("No student rows found.")
    return tuple(result)


def read_students(path):
    rows = review_register(path)
    errors = [f"Row {row.number}: {row.detail}" for row in rows if row.detail]
    if errors:
        raise ValueError("\n".join(errors))
    return [row.student for row in rows]


def unit(vector):
    vector = np.asarray(vector, dtype=np.float32)
    norm = np.linalg.norm(vector)
    if vector.shape != (512,) or not np.isfinite(norm) or norm <= 0:
        raise ValueError("Invalid face embedding.")
    return vector / norm


class DuplicateFace(ValueError):
    def __init__(self, key, reason):
        super().__init__(reason)
        self.key = key


def validate_sample(vector, previous, database, policy):
    vector = unit(vector)
    if previous:
        scores = np.asarray(previous) @ vector
        if scores.max() >= .9999:
            raise ValueError("Duplicate image. Try a different pose.")
        if scores.mean() < policy.match:
            raise ValueError("Identity differs from previous photos. Retake or reset.")
    probes = [*previous,vector] if len(previous)==4 else [vector]
    rankings, peak, owner = database.enrollment_matches(probes, include_owner=True)
    matches = rankings[-1]
    if matches and matches[0][1] >= policy.strong:
        raise DuplicateFace(matches[0][0],"Possible duplicate face. Check the student directory.")
    if peak >= .9999:
        raise DuplicateFace(owner,"This face photo is already enrolled. Check the directory.")
    if len(probes)==5:
        votes = {}
        for ranking in rankings:
            if not ranking:
                continue
            candidate,score = ranking[0]
            if score >= policy.match and (len(ranking)==1 or score-ranking[1][1] >= policy.margin):
                votes[candidate] = votes.get(candidate,0)+1
        if max(votes.values(),default=0) >= 3:
            raise DuplicateFace(max(votes,key=votes.get),"Several photos match one profile. Verify the directory before enrollment.")
    return vector


class Registry:
    encode = staticmethod(protect)
    decode = staticmethod(unprotect)

    def __init__(self, path):
        self.term = ""
        self.path = Path(path)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            columns = [row[1] for row in db.execute("PRAGMA table_info(students)")]
            if columns and columns[0] != "student_id":
                from core.upgrade import upgrade_register
                upgrade_register(db, self.path.parent, Student.create)
            db.execute("""CREATE TABLE IF NOT EXISTS students(
                student_id TEXT PRIMARY KEY, roll TEXT NOT NULL, name TEXT NOT NULL, division TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS originals(
                student_id TEXT REFERENCES students ON DELETE CASCADE,
                position INTEGER CHECK(position BETWEEN 1 AND 5),
                image BLOB NOT NULL, vector BLOB NOT NULL,
                PRIMARY KEY(student_id,position))""")
            db.execute("""CREATE TABLE IF NOT EXISTS adaptations(
                student_id TEXT REFERENCES students ON DELETE CASCADE,
                day TEXT, vector BLOB NOT NULL, PRIMARY KEY(student_id,day))""")
            db.execute("""CREATE TABLE IF NOT EXISTS removed(
                student_id TEXT PRIMARY KEY, expires TEXT NOT NULL, label TEXT NOT NULL, payload BLOB NOT NULL)""")
            db.execute("DELETE FROM removed WHERE expires<=?",(date.today().isoformat(),))
            db.execute("""CREATE TABLE IF NOT EXISTS photo_scores(
                student_id TEXT REFERENCES students ON DELETE CASCADE,
                position INTEGER CHECK(position BETWEEN 1 AND 5),score INTEGER CHECK(score BETWEEN 0 AND 100),
                tip TEXT NOT NULL,PRIMARY KEY(student_id,position))""")
            db.execute("CREATE TABLE IF NOT EXISTS review_rosters(subject TEXT PRIMARY KEY)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS by_roll ON students(division, roll)")
            # Older registers allowed NULLs. Guard writes without rebuilding the
            # parent table and risking cascading deletion of protected photos.
            nullable = {r[1] for r in db.execute("PRAGMA table_info(students)") if not r[3]}
            if nullable.intersection({"roll", "name", "division"}):
                for operation in ("INSERT", "UPDATE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS required_student_{operation}
                        BEFORE {operation} ON students
                        WHEN NEW.roll IS NULL OR NEW.name IS NULL OR NEW.division IS NULL
                        BEGIN SELECT RAISE(ABORT, 'Student fields are required'); END""")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute("PRAGMA user_version=1")
        from core.upgrade import finish_rosters
        finish_rosters(self)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db

    @property
    def roster_path(self):
        return self.path.parent / "lecture_rosters.json"

    @staticmethod
    def _read_rosters(path):
        try:
            groups = json.loads(path.read_text(encoding="utf8"))
            if not isinstance(groups, dict) or any(
                    not isinstance(keys, list) or not all(isinstance(k, str) for k in keys)
                    for keys in groups.values()):
                raise ValueError("Bad roster structure")
            return groups
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError("Cannot read lecture_rosters.json. Restore the roster file before editing the register.") from exc

    def flag_rosters(self, db, key=None, *, path=None):
        path = path or self.roster_path
        if path.exists():
            groups = self._read_rosters(path)
            db.executemany("INSERT OR IGNORE INTO review_rosters VALUES(?)",
                           [(subject,) for subject,keys in groups.items() if key is None or key in keys])

    def needs_review(self, subject):
        with self.connect() as db:
            return bool(db.execute("SELECT 1 FROM review_rosters WHERE subject=?", (subject,)).fetchone())

    def reviewed(self, subject):
        with self.connect() as db:
            db.execute("DELETE FROM review_rosters WHERE subject=?", (subject,))

    def edit(self, original, roll, name, division):
        new = Student.create(roll,name,division)
        key = original.student_id
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT roll,name,division FROM students WHERE student_id=?", (key,)).fetchone() != (
                    original.roll, original.name, original.division):
                raise ValueError("The profile changed. Reopen Students before editing.")
            if new.division != original.division or new.roll != original.roll:
                self.flag_rosters(db,key)
            try:
                db.execute("UPDATE students SET roll=?,name=?,division=? WHERE student_id=?",
                           (new.roll,new.name,new.division,key))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Another student already uses this division and roll.") from exc

    def students(self):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM students ORDER BY division, CAST(roll AS INTEGER), roll")
            return {key: Student(roll,name,division,key) for key,roll,name,division in rows}

    def student(self, student_id):
        with self.connect() as db:
            row = db.execute("SELECT roll,name,division,student_id FROM students WHERE student_id=?",
                             (student_id,)).fetchone()
            return Student(*row) if row else None

    @staticmethod
    def _ensure(db, student):
        row = db.execute("SELECT student_id,name FROM students WHERE division=? AND roll=?",
                         (student.division, student.roll)).fetchone()
        if row:
            if row[1] != student.name:
                raise ValueError(f"Division {student.division}, roll {student.roll} already belongs to {row[1]}.")
            return row[0], False
        db.execute("INSERT INTO students VALUES(?,?,?,?)",
                   (student.student_id, student.roll, student.name, student.division))
        return student.student_id, True

    def import_review(self, rows, *, source=None):
        """Verify existing identities and insert new profiles in one transaction."""
        if not rows or any(r.student is None or r.detail or r.status not in ("New","Existing") for r in rows):
            raise ValueError("Correct the register and review it again.")
        if source is not None:
            # Compare the parsed register, so spreadsheet formatting alone is harmless.
            # Keep the original IDs for the transaction's identity checks below.
            known = (r.student for r in rows if r.status == "Existing")
            if review_register(source, known) != tuple(rows):
                raise ValueError("The student data changed after preview. Recheck the file before importing.")
        existing = {}
        additions = []
        for row in rows:
            student = row.student
            values = (student.student_id, student.roll, student.name, student.division)
            if row.status == "New":
                additions.append(values)
            else:
                existing[student.student_id] = values
        changed = "The register changed. Review the file again."
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            keys = list(existing)
            for offset in range(0,len(keys),400):
                batch = keys[offset:offset+400]
                placeholders = ",".join("?" for _ in batch)
                current = db.execute(f"SELECT student_id,roll,name,division FROM students "
                                     f"WHERE student_id IN ({placeholders})",batch).fetchall()
                if len(current) != len(batch) or any(existing[row[0]] != row for row in current):
                    raise ValueError(changed)
            try:
                db.executemany("INSERT INTO students VALUES(?,?,?,?)",additions)
            except sqlite3.IntegrityError as exc:
                raise ValueError(changed) from exc
        return len(additions)

    def register(self, students):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return sum(self._ensure(db, student)[1] for student in students)

    def enroll(self, student, samples, *, expected_id=None, ratings=None):
        if len(samples) != 5:
            raise ValueError("Exactly five validated reference images are required.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            key, added = self._ensure(db, student)
            if expected_id is not None and (added or key != expected_id):
                raise ValueError("This registration changed. Reopen enrollment and select the student again.")
            if db.execute("SELECT 1 FROM originals WHERE student_id=?", (key,)).fetchone():
                raise ValueError("This student already has reference photographs.")
            for position, (image, vector) in enumerate(samples, 1):
                if not image:
                    raise ValueError("Missing reference image.")
                db.execute("INSERT INTO originals VALUES(?,?,?,?)",
                           (key, position, protect(image), protect(unit(vector).tobytes())))
            if ratings is not None:
                if len(ratings)!=5:
                    raise ValueError("Each photo needs its own quality rating.")
                db.executemany("INSERT INTO photo_scores VALUES(?,?,?,?)",
                               [(key,i,int(score),tip) for i,(score,tip) in enumerate(ratings,1)])
            return key

    def quality_summary(self):
        with self.connect() as db:
            rows = db.execute("""SELECT division,COUNT(DISTINCT student_id),COUNT(*),
                round(avg(score),1),min(score) FROM photo_scores JOIN students USING(student_id)
                GROUP BY division ORDER BY division""").fetchall()
            tips = db.execute("""SELECT tip,count(*) FROM photo_scores WHERE tip!='Clear photo'
                GROUP BY tip ORDER BY count(*) DESC,tip""").fetchall()
            total = db.execute("SELECT count(DISTINCT student_id) FROM originals").fetchone()[0]
            return rows,tips,total

    def preview_transfer(self, selected, division):
        """Read-only preview. Transfer still checks the database under a write lock."""
        destination = Student.create("1", "Example", division).division
        records = self.students()
        occupied = {s.roll for s in records.values() if s.division == destination}
        conflicts = set()
        moving = set()
        for student in selected:
            if records.get(student.student_id) != student:
                raise ValueError("The selection changed. Reopen Students.")
            if student.division == destination or student.student_id in moving:
                continue
            if student.roll in occupied:
                conflicts.add(student.roll)
            occupied.add(student.roll)
            moving.add(student.student_id)
        return destination, len(moving), sorted(conflicts)

    def transfer(self, selected, division):
        destination = Student.create("1","Example",division).division
        if not selected:
            raise ValueError("Select students to transfer.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            moved = set()
            for student in selected:
                key = student.student_id
                current = db.execute("SELECT roll,name,division FROM students WHERE student_id=?", (key,)).fetchone()
                if current != (student.roll,student.name,student.division):
                    raise ValueError("The selection changed. Reopen Students.")
                if student.division == destination:
                    continue
                try:
                    db.execute("UPDATE students SET division=? WHERE student_id=?", (destination,key))
                except sqlite3.IntegrityError as exc:
                    raise ValueError(f"Roll {student.roll} conflicts in {destination}. No students were moved.") from exc
                moved.add(key)
            if moved and self.roster_path.exists():
                groups = self._read_rosters(self.roster_path)
                db.executemany("INSERT OR IGNORE INTO review_rosters VALUES(?)",
                               [(subject,) for subject,keys in groups.items() if moved.intersection(keys)])
            return len(moved)

    def gallery(self, student_id=None):
        references, recent = {}, {}
        with self.connect() as db:
            for target, table in ((references, "originals"), (recent, "adaptations")):
                query = f"SELECT student_id,vector FROM {table}"
                if student_id is not None:
                    query += " WHERE student_id=?"
                if table == "originals":
                    query += " ORDER BY student_id, position"
                else:
                    query += " ORDER BY student_id, day"
                for key, blob in db.execute(query, () if student_id is None else (student_id,)):
                    target.setdefault(key, []).append(np.frombuffer(unprotect(blob), dtype=np.float32))
        return references, recent

    def reference(self, student_id, probe=None):
        with self.connect() as db:
            if probe is not None:
                rows = db.execute("SELECT image,vector FROM originals WHERE student_id=? ORDER BY position",
                                  (student_id,)).fetchall()
                if not rows:
                    return None
                vector = unit(probe)
                best = max(rows,key=lambda row: np.frombuffer(unprotect(row[1]),dtype=np.float32) @ vector)
                return unprotect(best[0])
            row = db.execute("SELECT image FROM originals WHERE student_id=? AND position=1", (student_id,)).fetchone()
            return unprotect(row[0]) if row else None

    def approve(self, student_id, vector, *, policy=None):
        from core.attendance import Policy
        from core.quality import supports_update
        sample = unit(vector)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            refs = [np.frombuffer(unprotect(blob), dtype=np.float32)
                    for blob, in db.execute("SELECT vector FROM originals WHERE student_id=?", (student_id,))]
            policy = policy or Policy()
            if len(refs) != 5 or not supports_update(refs, sample, policy):
                raise ValueError("At least three permanent photos must support this update.")
            # An enrollment may have changed since the suggestion was displayed.
            # Repeat the permanent-gallery check inside the write transaction.
            owner = float(np.sort(np.asarray(refs) @ sample)[-3:].mean())
            if not owner >= policy.strong:
                raise ValueError("Update needs a strong permanent match.")
            from itertools import groupby
            rows = db.execute("""SELECT student_id,vector FROM originals WHERE student_id<>?
                                 ORDER BY student_id""", (student_id,))
            for _, group in groupby(rows, key=lambda row: row[0]):
                scores = [float(np.frombuffer(unprotect(blob), dtype=np.float32) @ sample)
                          for _, blob in group]
                if not owner - np.mean(sorted(scores)[-3:]) >= policy.margin:
                    raise ValueError("Another enrollment is too close. Check both profiles.")
            db.execute("INSERT OR REPLACE INTO adaptations VALUES(?,?,?)",
                       (student_id, date.today().isoformat(), protect(sample.tobytes())))
            db.execute("""DELETE FROM adaptations WHERE student_id=? AND day NOT IN
                        (SELECT day FROM adaptations WHERE student_id=? ORDER BY day DESC LIMIT 20)""",
                       (student_id, student_id))

    def reset(self, student_id):
        with self.connect() as db:
            db.execute("DELETE FROM adaptations WHERE student_id=?", (student_id,))

    def recycle(self, student_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM students WHERE student_id=?",(student_id,)).fetchone()
            if not row:
                raise ValueError("Student no longer registered.")
            data = {"student":row,"ratings":db.execute(
                "SELECT * FROM photo_scores WHERE student_id=?",(student_id,)).fetchall()}
            for table in ("originals","adaptations"):
                rows = db.execute(f"SELECT * FROM {table} WHERE student_id=?", (student_id,))
                data[table] = [[entry[1],*[b64encode(blob).decode("ascii") for blob in entry[2:]]]
                               for entry in rows]
            self.flag_rosters(db,student_id)
            expires = (date.today()+timedelta(days=7)).isoformat()
            db.execute("INSERT OR REPLACE INTO removed VALUES(?,?,?,?)",
                       (student_id,expires,Student(row[1],row[2],row[3],row[0]).label,
                        protect(json.dumps(data).encode())))
            db.execute("DELETE FROM students WHERE student_id=?", (student_id,))

    def removed(self):
        with self.connect() as db:
            db.execute("DELETE FROM removed WHERE expires<=?", (date.today().isoformat(),))
            # A restored snapshot may contain this key. Keep the original expiry
            # so undo can make its recovery entry visible again without extending it.
            return db.execute("""SELECT student_id,label,expires FROM removed
                                WHERE NOT EXISTS (SELECT 1 FROM students s WHERE s.student_id=removed.student_id)
                                ORDER BY expires DESC,label""").fetchall()

    def recover_student(self,key):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM removed WHERE student_id=? AND expires>?",
                             (key,date.today().isoformat())).fetchone()
            if not row:
                raise ValueError("This student is no longer recoverable.")
            data = json.loads(unprotect(row[0]))
            if data["student"][0]!=key:
                raise ValueError("Invalid recovery record.")
            try:
                db.execute("INSERT INTO students VALUES(?,?,?,?)",data["student"])
            except sqlite3.IntegrityError as exc:
                raise ValueError("Roll already in use. Resolve the conflict before restoring.") from exc
            for table,marks in (("originals","?,?,?,?"),("adaptations","?,?,?")):
                for pos,*blobs in data[table]:
                    db.execute(f"INSERT INTO {table} VALUES({marks})",
                               (key,pos,*(b64decode(b,validate=True) for b in blobs)))
            db.executemany("INSERT INTO photo_scores VALUES(?,?,?,?)",data.get("ratings",[]))
            db.execute("DELETE FROM removed WHERE student_id=?", (key,))
            self.flag_rosters(db,key)

    def forget(self,key):
        with self.connect() as db:
            db.execute("DELETE FROM removed WHERE student_id=?", (key,))

    def remove(self, student_id):
        with self.connect() as db:
            db.execute("DELETE FROM students WHERE student_id=?", (student_id,))
