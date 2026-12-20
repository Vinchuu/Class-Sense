"""Offline register replacement for a database that prevents normal startup."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import msvcrt
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from core.register_backup import read_snapshot, snapshots, check_copy
from core.registry import Registry
from core.terms import MAIN, Terms


def target_for(root, name):
    terms = Terms(root)
    if name not in terms.names(recovery=True):
        raise ValueError("Select an existing register.")
    directory = root if name==MAIN else terms.folder/name
    if directory.resolve()!=directory.absolute():
        raise ValueError("Use the original local register folder.")
    return SimpleNamespace(path=directory/"students.sqlite",term="" if name==MAIN else name)


def recover(root,name,backup):
    target = target_for(root,name)
    db = target.path
    if backup not in snapshots(target) or backup.is_symlink() or db.is_symlink():
        raise ValueError("Select a local register backup.")
    with (root/"classsense.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise ValueError("Close ClassSense before recovering a register.") from exc
        if any(Path(str(db)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
            raise ValueError("SQLite has pending transaction files. Preserve the data folder for manual recovery.")
        with TemporaryDirectory(dir=db.parent,prefix="restore-") as temp:
            candidate = Path(temp)/"students.sqlite"
            read_snapshot(backup,candidate,target.term)
            with closing(sqlite3.connect(candidate)) as copy:
                check_copy(copy)
            restored = Registry(candidate)
            with restored.connect() as conn:
                restored.flag_rosters(conn,path=db.parent/"lecture_rosters.json")
            saved = None
            if db.exists():
                saved = db.with_name("previous-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite")
                shutil.copy2(db,saved)
            candidate.replace(db)
            return saved
