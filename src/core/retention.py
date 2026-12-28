"""Describe expired evidence without decrypting photos, faces or drafts."""
from dataclasses import dataclass
from pathlib import Path
import stat


class PreviewChanged(ValueError):
    """The confirmed cleanup no longer matches the expired items."""


@dataclass(frozen=True)
class EvidenceFile:
    path: Path
    size: int
    modified: int
    inode: int

    @classmethod
    def read(cls, path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            return None
        return cls(path, info.st_size, info.st_mtime_ns, info.st_ino)


def expired_files(db, reports, cutoff):
    # Enumerate actual files once. Never construct paths from database IDs.
    keys = {key for key, in db.execute("SELECT id FROM lectures WHERE utc_stamp(recorded)<?", (cutoff,))}
    if not keys or reports.is_symlink() or getattr(reports, "is_junction", lambda: False)():
        return
    for folder, suffix in ((reports, ".docx"), (reports / "scores", ".csv")):
        if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
            continue
        try:
            paths = list(folder.iterdir())
        except FileNotFoundError:
            continue
        for path in paths:
            if path.suffix.lower() != suffix or path.stem not in keys:
                continue
            try:
                item = EvidenceFile.read(path)
            except FileNotFoundError:
                continue
            if item:
                yield item


@dataclass(frozen=True)
class RetentionPreview:
    cutoff: str
    files: tuple
    photos: tuple
    details: tuple
    places: tuple
    drafts: tuple

    @property
    def counts(self):
        return (
            ("Lecture documents", sum(f.path.suffix.lower() == ".docx" for f in self.files)),
            ("Score files", sum(f.path.suffix.lower() == ".csv" for f in self.files)),
            ("Stored photos", len(self.photos)),
            ("Views with face details", len(self.details)),
            ("Saved review positions", len(self.places)),
            ("Interrupted lectures", len(self.drafts)),
        )

    @property
    def has_items(self):
        return any(count for _, count in self.counts)


def preview(db, reports, cutoff):
    def records(sql):
        return tuple(db.execute(sql, (cutoff,)))

    return RetentionPreview(
        cutoff,
        tuple(sorted(expired_files(db, reports, cutoff), key=lambda item: item.path)),
        records("""SELECT lecture, position FROM local_photos JOIN lectures ON lecture=id
                   WHERE utc_stamp(recorded)<? ORDER BY lecture, position"""),
        records("""SELECT lecture, position FROM camera_views JOIN lectures ON lecture=id
                   WHERE utc_stamp(recorded)<? AND faces IS NOT NULL ORDER BY lecture, position"""),
        records("""SELECT lecture FROM review_places JOIN lectures ON lecture=id
                   WHERE utc_stamp(recorded)<? ORDER BY lecture"""),
        records("""SELECT id, created, COUNT(draft) FROM drafts LEFT JOIN draft_views ON draft=id
                   WHERE utc_stamp(created)<? GROUP BY id, created ORDER BY id"""),
    )
