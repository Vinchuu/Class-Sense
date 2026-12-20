"""Separate active rosters and registers by academic year and semester."""
from pathlib import Path
import re
from uuid import uuid4
import shutil
from core.registry import Registry

MAIN = "Main register"


class Terms:
    def __init__(self, root):
        self.root = Path(root)
        self.pointer = self.root/"active_term.txt"
        self.folder = self.root/"terms"

    @staticmethod
    def label(year, semester):
        if not re.fullmatch(r"20[0-9]{2}",str(year)) or not re.fullmatch(r"[1-9]|1[0-2]",str(semester)):
            raise ValueError("Use a four-digit start year and semester 1 to 12.")
        return f"{year}-{(int(year)+1)%100:02} S{semester}"

    def names(self, *, recovery=False):
        folders = {p.parent for p in self.folder.glob("*/students.sqlite")}
        if recovery:
            folders.update(p.parent.parent for p in self.folder.glob("*/register_backups/*.csreg"))
        return [MAIN] + sorted(folder.name for folder in folders
                               if re.fullmatch(r"20[0-9]{2}-[0-9]{2} S([1-9]|1[0-2])",folder.name))

    def active(self):
        name = self.pointer.read_text(encoding="utf8").strip() if self.pointer.exists() else MAIN
        return self.open(name)

    def open(self,name):
        if name not in self.names():
            raise ValueError("The selected semester register is unavailable.")
        registry = Registry((self.root if name==MAIN else self.folder/name)/"students.sqlite")
        registry.term = "" if name==MAIN else name
        return registry

    def activate(self,name):
        if name not in self.names():
            raise ValueError("Unknown semester.")
        temp = self.pointer.with_suffix(".tmp")
        temp.write_text(name,encoding="utf8")
        temp.replace(self.pointer)

    def create(self,year,semester,source=None):
        name = self.label(year,semester)
        target = self.folder/name
        if target.exists():
            raise ValueError("This semester already exists. Open it from the list.")
        temp = self.folder/uuid4().hex
        temp.mkdir(parents=True)
        try:
            path = temp/"students.sqlite"
            new = Registry(path)
            if source:
                with source.connect() as src, new.connect() as dst:
                    src.execute("BEGIN")
                    for table,cols in (("students",4),("originals",4),("photo_scores",4)):
                        marks = ",".join("?" for _ in range(cols))
                        dst.executemany(f"INSERT INTO {table} VALUES({marks})",src.execute(f"SELECT * FROM {table}"))
            temp.rename(target)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
        return name
