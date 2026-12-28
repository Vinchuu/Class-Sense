"""Windows account protected, term-local register snapshots. Lecture evidence stays separate."""
from contextlib import closing, contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4
import struct
from datetime import date, datetime, timedelta
import sqlite3
from threading import RLock

import numpy as np
import cv2
from core.protection import protect, unprotect, PREFIX

_lock = RLock()
MAGIC = b"ClassSense register v1\n"
BLOCK = 2 * 1024 * 1024


def write_snapshot(source, target, term):
    # Windows protects each bounded block. Bind order, term, size and snapshot ID
    # inside the protected bytes to reject missing or mixed blocks on restore.
    header = MAGIC + term.encode() + b"\n" + uuid4().bytes
    size = source.stat().st_size
    with source.open("rb") as src, target.open("xb") as dst:
        for offset in range(0,size,BLOCK):
            chunk = src.read(BLOCK)
            data = protect(header + struct.pack(">QQ",size,offset) + chunk)
            dst.write(struct.pack(">I",len(data)))
            dst.write(data)


def read_snapshot(source, target, term):
    marker = MAGIC + term.encode() + b"\n"
    header = None
    offset = 0
    bad = "Invalid or incomplete register backup."
    with source.open("rb") as src, target.open("xb") as dst:
        while True:
            length = src.read(4)
            if len(length)!=4:
                raise ValueError(bad)
            count, = struct.unpack(">I",length)
            if count>BLOCK+65536:
                raise ValueError(bad)
            block = src.read(count)
            if len(block)!=count or not block.startswith(PREFIX):
                raise ValueError(bad)
            raw = unprotect(block)
            if header is None:
                if not raw.startswith(marker) or len(raw)<len(marker)+32:
                    raise ValueError(bad)
                header = raw[:len(marker)+24]
                size, = struct.unpack(">Q",header[-8:])
            prefix = header + struct.pack(">Q",offset)
            chunk = raw[len(prefix):]
            if not raw.startswith(prefix) or not chunk or len(chunk)!=min(BLOCK,size-offset):
                raise ValueError(bad)
            dst.write(chunk)
            offset += len(chunk)
            if offset == size:
                if src.read(1):
                    raise ValueError(bad)
                return


@contextmanager
def temporary_snapshot():
    with TemporaryDirectory(prefix="ClassSense-register-") as folder:
        yield Path(folder)/"register.sqlite"



def snapshots(registry):
    folder = registry.path.parent/"register_backups"
    return sorted(folder.glob("*.csreg"),reverse=True)


def prune(registry):
    cutoff = date.today()-timedelta(days=7)
    counts = {}
    for path in snapshots(registry):
        kind = path.stem.rsplit("_", 1)[-1]
        counts[kind] = counts.get(kind, 0) + 1
        if counts[kind] > (2 if kind == "safety" else 7) or path.name[:10] <= cutoff.isoformat():
            path.unlink(missing_ok=True)


def save_backup(registry, automatic=False, *, safety=False):
    with _lock, temporary_snapshot() as source:
        prune(registry)
        if automatic and any(p.name.startswith(date.today().isoformat()) for p in snapshots(registry)):
            return None
        with registry.connect() as db, closing(sqlite3.connect(source)) as copy:
            if automatic and not db.execute("SELECT 1 FROM students LIMIT 1").fetchone():
                return None
            db.backup(copy)
            copy.execute("PRAGMA secure_delete=ON")
            copy.execute("DELETE FROM removed")
            copy.commit()
            if copy.execute("PRAGMA freelist_count").fetchone()[0]:
                copy.execute("VACUUM")
            if copy.execute("PRAGMA quick_check").fetchone()!=("ok",):
                raise ValueError("Register failed SQLite checks.")
        folder = registry.path.parent/"register_backups"
        folder.mkdir(exist_ok=True)
        kind = "safety" if safety else "daily" if automatic else "manual"
        path = folder/(datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")+"_"+kind+".csreg")
        temporary = path.with_suffix(".tmp")
        try:
            write_snapshot(source,temporary,registry.term)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        prune(registry)
        return path


@contextmanager
def validated_snapshot(registry,path,progress):
    with _lock, temporary_snapshot() as source:
        if path not in snapshots(registry) or path.is_symlink():
            raise ValueError("Choose a local backup of this register.")
        progress("Opening protected backup…")
        read_snapshot(path,source,registry.term)
        with closing(sqlite3.connect(source)) as copy:
            copy.execute("PRAGMA query_only=ON")
            check_copy(copy,progress)
            yield copy


def verify_backup(registry,path,progress=lambda text: None):
    """Check the protected copy without opening or modifying the active register."""
    with validated_snapshot(registry,path,progress) as copy:
        profiles = copy.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        enrolled,photos = copy.execute("SELECT COUNT(DISTINCT student_id),COUNT(*) FROM originals").fetchone()
        return profiles,enrolled,photos


def restore_backup(registry, path, progress=lambda text: None):
    """Validate first, then replace only register tables in one transaction."""
    with validated_snapshot(registry,path,progress) as copy:
        progress("Saving a safety copy of the current register…")
        safety = save_backup(registry,safety=True)
        progress("Restoring profiles, photos and updates…")
        with registry.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM students")
            for table,cols in (("students",4),("originals",4),("adaptations",3)):
                marks = ",".join("?" for _ in range(cols))
                db.executemany(f"INSERT INTO {table} VALUES({marks})",copy.execute(f"SELECT * FROM {table}"))
            if copy.execute("SELECT 1 FROM sqlite_master WHERE name='photo_scores'").fetchone():
                db.executemany("INSERT INTO photo_scores VALUES(?,?,?,?)",copy.execute("SELECT * FROM photo_scores"))
            registry.flag_rosters(db)
        return safety


def check_copy(db, progress=lambda text: None):
    progress("Checking database structure and links…")
    if db.execute("PRAGMA integrity_check").fetchone()!=("ok",) or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Damaged register or orphaned references.")
    if db.execute("SELECT 1 FROM originals GROUP BY student_id HAVING count(*)<>5").fetchone():
        raise ValueError("Incomplete photo set in backup.")
    total = db.execute("SELECT count(*) FROM originals").fetchone()[0]
    for table in ("originals","adaptations"):
        for index,(vector,) in enumerate(db.execute(f"SELECT vector FROM {table}"),1):
            if index==1 or index%50==0:
                kind = "reference vectors" if table=="originals" else "approved updates"
                progress(f"Checking {kind}   ·   {index}")
            if not isinstance(vector, bytes) or not vector.startswith(PREFIX):
                raise ValueError("Unprotected vector.")
            values = np.frombuffer(unprotect(vector),dtype=np.float32)
            if values.shape!=(512,) or not np.isclose(np.linalg.norm(values),1,atol=.001):
                raise ValueError("Invalid protected vector.")
    for index,(image,) in enumerate(db.execute("SELECT image FROM originals"),1):
        if index==1 or index%50==0 or index==total:
            progress(f"Checking photos   ·   {index} of {total}")
        if not image.startswith(PREFIX) or cv2.imdecode(np.frombuffer(unprotect(image),np.uint8),1) is None:
            raise ValueError("Invalid protected photograph.")
