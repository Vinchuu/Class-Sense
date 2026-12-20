"""One-time upgrade of the original four-column student register."""
import json
from uuid import uuid4


def upgrade_register(db, directory, create):
    """Run inside the register transaction. Abort on ambiguity or unreadable evidence."""
    records = {}
    seen = set()
    for old, roll, name, division in db.execute("SELECT * FROM students"):
        student = create(roll, name, division)
        pair = student.division, student.roll
        if pair in seen:
            raise ValueError(f"Resolve duplicate division {pair[0]}, roll {pair[1]} before upgrading.")
        seen.add(pair)
        records[old] = student

    keys = {old:s.student_id for old,s in records.items()}
    for table in ("students", "originals", "adaptations"):
        column = db.execute(f"PRAGMA table_info({table})").fetchone()[1]
        if column != "prn":
            raise ValueError("Unrecognised register format.")
        db.execute(f"ALTER TABLE {table} RENAME COLUMN prn TO student_id")
    db.execute("PRAGMA defer_foreign_keys=ON")
    for old, student in records.items():
        db.execute("UPDATE students SET student_id=?,roll=?,division=? WHERE student_id=?",
                   (student.student_id,student.roll,student.division,old))
        for table in ("originals", "adaptations"):
            db.execute(f"UPDATE {table} SET student_id=? WHERE student_id=?", (student.student_id,old))

    history = directory / "lectures.sqlite"
    if history.exists():
        db.execute("ATTACH DATABASE ? AS archive", (str(history),))
        upgrade_history(db, keys)

    roster = directory / "lecture_rosters.json"
    if roster.exists():
        groups = json.loads(roster.read_text(encoding="utf8"))
        if not isinstance(groups, dict) or any(not isinstance(group,list) for group in groups.values()):
            raise ValueError("Invalid lecture roster. Restore a valid copy before upgrading.")
        for group in groups.values():
            group[:] = [keys.get(key,key) for key in group]
        db.execute("CREATE TABLE pending_rosters(content TEXT)")
        db.execute("INSERT INTO pending_rosters VALUES(?)", (json.dumps(groups,indent=2),))


def finish_rosters(registry):
    """Retry an interrupted JSON replacement on startup without retaining old keys."""
    with registry.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pending_rosters'").fetchone():
            return
        path = registry.path.parent / "lecture_rosters.json"
        tmp = path.with_suffix(".upgrade")
        tmp.write_text(db.execute("SELECT content FROM pending_rosters").fetchone()[0], encoding="utf8")
        tmp.replace(path)
        db.execute("DROP TABLE pending_rosters")


def upgrade_history(db, keys):
    from core.history import decode, protected_json

    def clean(key, label):
        suffix = f"   [{key}]"
        if label.endswith(suffix):
            # Deleted profiles may still appear in historical observations.
            if key not in keys:
                keys[key] = uuid4().hex
            return label[:-len(suffix)]
        return label

    rows = db.execute("SELECT rowid,student,label FROM archive.observations").fetchall()
    for rowid, key, label in rows:
        label = clean(key,label)
        db.execute("UPDATE archive.observations SET student=?,label=? WHERE rowid=?",
                   (keys.get(key,key),label,rowid))
    for rowid, blob in db.execute("SELECT rowid,header FROM archive.drafts").fetchall():
        data = json.loads(decode(blob))
        labels = {k:clean(k,v) for k,v in data["labels"].items()}
        data["labels"] = {keys.get(k,k):v for k,v in labels.items()}
        data["roster"] = [keys.get(k,k) for k in data["roster"]]
        db.execute("UPDATE archive.drafts SET header=? WHERE rowid=?", (protected_json(data),rowid))
    db.executemany("UPDATE archive.baseline SET student=? WHERE student=?", [(v,k) for k,v in keys.items()])
    for table, column, index in (("camera_views","faces",0), ("draft_views","details",1)):
        rows = db.execute(f"SELECT rowid,{column} FROM archive.{table} WHERE {column} IS NOT NULL")
        for rowid, blob in rows.fetchall():
            data = json.loads(decode(blob))
            for face in (data if index == 0 else data[1]):
                face[index] = keys.get(face[index],face[index])
            db.execute(f"UPDATE archive.{table} SET {column}=? WHERE rowid=?", (protected_json(data),rowid))
