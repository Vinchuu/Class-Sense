"""Store the proposed attendance independently of the exported documents."""
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from functools import partial
from PIL import Image
import sqlite3
import pywintypes

import json
from dataclasses import asdict
from core.attendance import Lecture, Policy, Capture, Detection
from core.protection import PREFIX, protect, unprotect
from core.retention import EvidenceFile, PreviewChanged, expired_files, preview


_RECORD_ERRORS = (ValueError, TypeError, AttributeError, KeyError, IndexError, OSError, OverflowError, pywintypes.error)


def protected_json(value):
    return protect(json.dumps(value, allow_nan=False).encode("utf8"))


def decode(blob):
    if not isinstance(blob, bytes) or not blob.startswith(PREFIX):
        raise ValueError("Unprotected recovery record")
    return unprotect(blob)


def draft_rows(db, key, digest):
    """Fingerprint the protected rows as they stream, without retaining the photos."""
    for point, camera, details, image in db.execute(
            """SELECT checkpoint,camera,details,image FROM draft_views WHERE draft=?
               ORDER BY checkpoint,camera""", (key,)):
        if digest is not None:
            digest.update(f"{point},{camera},{len(details)},{len(image)}:".encode())
            digest.update(details)
            digest.update(image)
        yield point, camera, details, image


def utc_stamp(value):
    """Legacy naive values represent the Windows local clock. Never rewrite them."""
    try:
        stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
        if not isinstance(stamp, datetime):
            return None
        return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError, OSError):
        # An invalid date cannot authorize either access or deletion.
        return None


def retention_cutoff(days=15):
    return utc_stamp(datetime.now(timezone.utc) - timedelta(days=days))


class History:
    def __init__(self, reports):
        self.reports = Path(reports)
        self.path = self.reports.parent / "lectures.sqlite"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS lectures(
                    id TEXT PRIMARY KEY, day TEXT, subject TEXT, start TEXT, finish TEXT,
                    captures INTEGER, recorded TEXT);
                CREATE TABLE IF NOT EXISTS observations(
                    lecture TEXT REFERENCES lectures ON DELETE CASCADE,
                    student TEXT, label TEXT, status TEXT, sightings INTEGER,
                    PRIMARY KEY(lecture,student));
                CREATE INDEX IF NOT EXISTS subject_history ON lectures(subject,day DESC,start DESC);
                CREATE INDEX IF NOT EXISTS by_day ON lectures(day);
                CREATE INDEX IF NOT EXISTS register_order ON lectures(day DESC,start DESC,recorded DESC,id DESC);
                CREATE INDEX IF NOT EXISTS pending_lectures ON observations(lecture)
                    WHERE status IN ('Review','Not detected');
                CREATE INDEX IF NOT EXISTS by_recorded ON lectures(recorded DESC);
                CREATE TABLE IF NOT EXISTS lecture_terms(
                    session_id TEXT PRIMARY KEY REFERENCES lectures ON DELETE CASCADE, term TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS baseline(
                    lecture TEXT REFERENCES lectures ON DELETE CASCADE, student TEXT, status TEXT,
                    PRIMARY KEY(lecture,student));
                CREATE TABLE IF NOT EXISTS camera_views(
                    lecture TEXT REFERENCES lectures ON DELETE CASCADE, position INTEGER,
                    point INTEGER, camera INTEGER, stamp TEXT, metrics TEXT, faces BLOB,
                    PRIMARY KEY(lecture,position));
                CREATE TABLE IF NOT EXISTS local_photos(
                    lecture TEXT, position INTEGER, image BLOB NOT NULL,
                    PRIMARY KEY(lecture,position),
                    FOREIGN KEY(lecture,position) REFERENCES camera_views(lecture,position) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS review_places(
                    lecture TEXT PRIMARY KEY REFERENCES lectures ON DELETE CASCADE,
                    place BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS drafts(
                    id TEXT PRIMARY KEY, created TEXT, header BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS draft_views(
                    draft TEXT REFERENCES drafts ON DELETE CASCADE, checkpoint INTEGER,
                    camera INTEGER, details BLOB NOT NULL, image BLOB NOT NULL,
                    PRIMARY KEY(draft,checkpoint,camera));
            """)

            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute("PRAGMA user_version=1")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.create_function("utc_stamp", 1, utc_stamp)
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db

    def draft_photo(self, draft, point, camera):
        with self.connect() as db:
            cutoff = retention_cutoff()
            row = db.execute("""SELECT image FROM draft_views JOIN drafts ON id=draft
                                WHERE draft=? AND checkpoint=? AND camera=? AND utc_stamp(created)>=?""",
                             (draft, point, camera, cutoff)).fetchone()
        if not row:
            raise ValueError("Saved checkpoint photo missing or expired.")
        return decode(row[0])

    def checkpoint(self, lecture, captures, missing, *, release_images=False):
        """Commit all views together. Exclude adaptive vectors and expression data."""
        header = dict(subject=lecture.subject, term=lecture.term, roster=lecture.roster, day=lecture.day,
                      start=lecture.start, policy=asdict(lecture.policy), strict_timing=lecture.strict_timing, paired_timing=lecture.paired_timing, guarded_timing=lecture.guarded_timing,
                      labels={key: lecture.label(key) for key in lecture.roster})
        captures = tuple(captures)
        rows = []
        for view in captures:
            faces = [(f.box, f.student, float(f.score), f.decision, f.spoof, f.original_score, f.stability) for f in view.detections]
            details = protected_json([view.time, faces, missing, view.metrics])
            rows.append((lecture.draft_id, view.checkpoint, view.camera, details, protect(view.image_bytes())))
        if not rows:
            return
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO drafts VALUES(?,?,?)",
                       (lecture.draft_id, utc_stamp(datetime.now(timezone.utc)), protected_json(header)))
            db.executemany("INSERT INTO draft_views VALUES(?,?,?,?,?)", rows)
        # A failed commit must leave every JPEG in memory for the report.
        if release_images:
            for view in captures:
                view.image_reader = partial(self.draft_photo, lecture.draft_id, view.checkpoint, view.camera)
                view.image = None

    def unfinished_count(self):
        """Only check for the first saved view of each draft on the dashboard."""
        cutoff = retention_cutoff()
        with self.connect() as db:
            return db.execute("""SELECT COUNT(*) FROM drafts WHERE utc_stamp(created)>=?
                AND EXISTS (SELECT 1 FROM draft_views WHERE draft=id)""", (cutoff,)).fetchone()[0]

    def unfinished(self):
        cutoff = retention_cutoff()
        with self.connect() as db:
            return db.execute("""SELECT id, created, COUNT(DISTINCT checkpoint)
                FROM drafts JOIN draft_views ON draft=id WHERE utc_stamp(created)>=?
                GROUP BY id ORDER BY utc_stamp(created) DESC""", (cutoff,)).fetchall()

    def draft_summaries(self):
        """Read protected headers and final timestamps without loading camera images."""
        cutoff = retention_cutoff()
        with self.connect() as db:
            rows = db.execute("""
                SELECT id, created, header, COUNT(DISTINCT checkpoint), COUNT(*),
                       (SELECT details FROM draft_views WHERE draft=id
                        ORDER BY checkpoint DESC, camera LIMIT 1)
                FROM drafts JOIN draft_views ON draft=id WHERE utc_stamp(created)>=?
                GROUP BY id ORDER BY utc_stamp(created) DESC, id DESC""", (cutoff,)).fetchall()
        summaries = []
        for key, created, header, points, views, details in rows:
            created = datetime.fromisoformat(created).astimezone().isoformat()
            record = dict(key=key, created=created, points=points, views=views,
                          expires=(datetime.fromisoformat(utc_stamp(created)) + timedelta(days=15)).astimezone())
            try:
                data = json.loads(decode(header))
                try:
                    last = json.loads(decode(details))[0]
                except _RECORD_ERRORS:
                    last = "Check"
                record.update(subject=data["subject"], term=data.get("term", ""),
                              day=data["day"], start=data["start"], last=last,
                              size=len(data["roster"]), readable=True)
            except _RECORD_ERRORS:
                # An unreadable draft must not block independent sessions.
                record.update(subject="Unavailable", term="", day=created[:10],
                              start=created[11:19], last="—", size=None, readable=False)
            summaries.append(record)
        return summaries

    def recover(self, key, *, verify_images=False, expected_views=None, release_images=False):
        return self._read_draft(key, expected_views, verify_images or release_images,
                                check_only=False, release_images=release_images)

    def check_draft(self, key, expected_views):
        """Check one view at a time without retaining its image or publishing a report."""
        return self._read_draft(key, expected_views, verify_images=True, check_only=True)

    def _read_draft(self, key, expected_views, verify_images, check_only, release_images=False):
        points = set()
        count = 0
        with self.connect() as db:
            cutoff = retention_cutoff()
            # Read header, count and protected rows from the same SQLite snapshot.
            db.execute("BEGIN")
            row = db.execute("SELECT header FROM drafts WHERE id=? AND utc_stamp(created)>=?", (key, cutoff)).fetchone()
            if not row:
                raise ValueError("This lecture was saved or expired.")
            if expected_views is not None:
                current = db.execute("SELECT COUNT(*) FROM draft_views WHERE draft=?", (key,)).fetchone()[0]
                if current != expected_views:
                    raise ValueError("The draft changed. Reopen Review drafts to see the latest checkpoints.")
            try:
                data = json.loads(decode(row[0]))
                data["roster"] = tuple(data["roster"])
                data["policy"] = Policy(**data["policy"])
                lecture = Lecture(**data, draft_id=key, recovered=True)
            except _RECORD_ERRORS as exc:
                raise ValueError("Cannot read this draft under the current Windows account.") from exc
            digest = None if check_only else sha256(row[0])
            for point, camera, details, image in draft_rows(db, key, digest):
                try:
                    timestamp, faces, missing, *extra = json.loads(decode(details))
                    if not isinstance(faces, list) or (extra and not isinstance(extra[0], dict)):
                        raise ValueError("Malformed view details.")
                    detections = [Detection(tuple(f[0]), *f[1:4], spoof=f[4] if len(f)>4 else None,
                                            original_score=f[5] if len(f)>5 else None,
                                            stability=f[6] if len(f)>6 else None)
                                  for f in faces]
                    raw = decode(image)
                    if verify_images:
                        with Image.open(BytesIO(raw)) as photo:
                            photo.load()
                    count += 1
                    points.add(point)
                    if not check_only:
                        reader = partial(self.draft_photo, key, point, camera) if release_images else None
                        lecture.captures.append(Capture(timestamp, detections, None if reader else raw,
                                                        camera, point, extra[0] if extra else {}, reader))
                    if missing:
                        lecture.missing[point] = ", ".join(map(str, missing))
                except (*_RECORD_ERRORS, Image.DecompressionBombError, SyntaxError) as exc:
                    raise ValueError(f"Cannot read checkpoint {point}, camera {camera}. "
                                     "The draft was kept. Check the original Windows account or backup.") from exc
        if expected_views is not None and count != expected_views:
            raise ValueError("The draft changed. Reopen Review drafts to see the latest checkpoints.")
        if not count:
            raise ValueError("No saved checkpoints found.")
        if check_only:
            return count, len(lecture.missing), max(points) - len(points)
        lecture.draft_digest = digest.digest()
        return lecture

    def save(self, key, lecture, end, now, report_photos=None):
        results, counts = lecture.assess()
        overlap = lecture.camera_overlap()
        roster = set(lecture.roster)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            draft = db.execute("SELECT created,header FROM drafts WHERE id=?", (lecture.draft_id,)).fetchone()
            if draft and (utc_stamp(draft[0]) or "") < retention_cutoff():
                raise ValueError("This lecture draft expired. Reopen the dashboard.")
            if lecture.recovered:
                if not draft:
                    raise ValueError("Saved checkpoints changed. Reopen the dashboard.")
                digest = sha256(draft[1])
                count = sum(1 for _ in draft_rows(db, lecture.draft_id, digest))
                if count != len(lecture.captures) or digest.digest() != lecture.draft_digest:
                    raise ValueError("Saved checkpoints changed. Reopen the dashboard.")
            db.execute("INSERT INTO lectures VALUES(?,?,?,?,?,?,?)",
                       (key, lecture.day, lecture.subject, lecture.start, end,
                        len(lecture.checkpoints()), utc_stamp(draft[0] if draft else now)))
            if lecture.term:
                db.execute("INSERT INTO lecture_terms VALUES(?,?)",(key,lecture.term))
            db.executemany("INSERT INTO observations VALUES(?,?,?,?,?)",
                           [(key, student, lecture.label(student), status, counts[student])
                            for student, status in results.items()])

            db.executemany("INSERT INTO baseline VALUES(?,?,?)",
                           [(key, student, status) for student, status in lecture.results(False).items()])
            for pos, view in enumerate(lecture.captures, 1):
                details = [[f.student, f.decision, f.box, f.flagged] for f in view.detections]
                metrics = dict(view.metrics, strict_timing=lecture.strict_timing, paired_timing=lecture.paired_timing, guarded_timing=lecture.guarded_timing, missing=lecture.missing.get(view.checkpoint, ""))
                identities = Counter(f.student for f in view.detections if f.student)
                summary = overlap.pop(view.checkpoint or pos, None)
                if summary is not None:
                    metrics["camera_overlap"] = summary
                # Aggregate only. Individual links still expire with protected evidence.
                if lecture.guarded_timing:
                    metrics["solo_threshold"] = lecture.solo_threshold
                candidates = [f for f in view.detections if f.student in roster]
                metrics["counted_students"] = len({f.student for f in candidates
                    if f.decision in ("strong", "probable", "adaptive") and not (lecture.guarded_timing and f.flagged)})
                bins = [0]*5
                for face in candidates:
                    if -1 <= face.score <= 1.00001:
                        bins[min(4, max(0, int(face.score*5)))] += 1
                metrics["similarity_bins"] = bins
                metrics["duplicates"] = sum(n > 1 for n in identities.values())
                metrics["flagged"] = sum(f.flagged for f in view.detections)
                metrics["checked"] = sum(f.spoof is not None for f in view.detections)
                if report_photos is not None:
                    metrics["report_photo"] = report_photos.get(pos)
                db.execute("INSERT INTO camera_views VALUES(?,?,?,?,?,?,?)",
                           (key, pos, view.checkpoint or pos, view.camera, view.time,
                            json.dumps(metrics), protected_json(details)))

                if report_photos is not None and pos not in report_photos:
                    if view.image is None:
                        # Transfer the existing protected blob without decoding it into Python.
                        moved = db.execute("""INSERT INTO local_photos
                            SELECT ?, ?, image FROM draft_views
                            WHERE draft=? AND checkpoint=? AND camera=?""",
                            (key, pos, lecture.draft_id, view.checkpoint, view.camera))
                        if moved.rowcount != 1:
                            raise ValueError("A saved checkpoint photo is missing.")
                    else:
                        db.execute("INSERT INTO local_photos VALUES(?,?,?)", (key, pos, protect(view.image)))
                elif view.image is None:
                    # Only report photos need to stay resident for the immediate review.
                    photo = db.execute("""SELECT image FROM draft_views
                        WHERE draft=? AND checkpoint=? AND camera=?""",
                        (lecture.draft_id, view.checkpoint, view.camera)).fetchone()
                    if not photo:
                        raise ValueError("A saved checkpoint photo is missing.")
                    view.image = decode(photo[0])
            db.execute("DELETE FROM drafts WHERE id=?", (lecture.draft_id,))
        for pos, view in enumerate(lecture.captures, 1):
            view.image_reader = partial(self.local_photo, key, pos) if view.image is None else None

    def local_photo(self, key, position):
        cutoff = retention_cutoff()
        with self.connect() as db:
            row = db.execute("""SELECT image FROM local_photos JOIN lectures ON id=lecture
                                WHERE lecture=? AND position=? AND utc_stamp(recorded)>=?""",
                             (key, position, cutoff)).fetchone()
        if not row:
            raise ValueError("Photo missing or expired.")
        return decode(row[0])

    def save_place(self, key, student, position):
        """Keep only the selected identifiers. The lecture sets the expiry date."""
        cutoff = retention_cutoff()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            available = db.execute("""
                SELECT 1 FROM lectures l
                JOIN observations o ON o.lecture=l.id
                JOIN camera_views v ON v.lecture=l.id
                WHERE l.id=? AND o.student=? AND v.position=? AND v.faces IS NOT NULL
                AND utc_stamp(l.recorded)>=?""", (key, student, position, cutoff)).fetchone()
            if not available:
                raise ValueError("The selected view is unavailable or expired.")
            db.execute("""INSERT INTO review_places VALUES(?,?)
                        ON CONFLICT(lecture) DO UPDATE SET place=excluded.place""",
                       (key, protected_json([student, position])))

    def review_place(self, key):
        cutoff = retention_cutoff()
        with self.connect() as db:
            row = db.execute("""SELECT place FROM review_places JOIN lectures ON lecture=id
                                WHERE id=? AND utc_stamp(recorded)>=?""", (key, cutoff)).fetchone()
        if row:
            try:
                student, position = json.loads(decode(row[0]))
                if isinstance(student, str) and isinstance(position, int) and position > 0:
                    return student, position
            except _RECORD_ERRORS:
                # A damaged or unreadable optional bookmark must not block analysis.
                return None
        return None

    def clear_place(self, key):
        with self.connect() as db:
            db.execute("DELETE FROM review_places WHERE lecture=?", (key,))

    def session(self, key=None):
        """Resolve a register selection without loading the full lecture history."""
        sql = """SELECT id,day,start,subject || coalesce(' · ' || term,''),captures
                 FROM lectures LEFT JOIN lecture_terms ON session_id=id """
        with self.connect() as db:
            if key is None:
                return db.execute(sql + "ORDER BY utc_stamp(recorded) DESC, recorded DESC, id DESC LIMIT 1").fetchone()
            return db.execute(sql + "WHERE id=?", (key,)).fetchone()

    def sessions(self):
        with self.connect() as db:
            return db.execute("""SELECT id,day,start,subject || coalesce(' · ' || term,''),captures
                FROM lectures LEFT JOIN lecture_terms ON session_id=id
                ORDER BY utc_stamp(recorded) DESC, recorded DESC, id DESC""").fetchall()

    def trends(self, key):
        """Up to eight lectures through this one, matching subject, semester and student IDs."""
        with self.connect() as db:
            return db.execute("""
                WITH recent AS (
                    SELECT l.id,l.day,l.start,l.recorded FROM lectures l
                    JOIN lectures anchor ON anchor.id=? AND anchor.subject=l.subject
                    LEFT JOIN lecture_terms t ON t.session_id=l.id
                    LEFT JOIN lecture_terms a ON a.session_id=anchor.id
                    WHERE coalesce(t.term,'')=coalesce(a.term,'')
                    AND (l.day,l.start,utc_stamp(l.recorded),l.id) <=
                        (anchor.day,anchor.start,utc_stamp(anchor.recorded),anchor.id)
                    AND NOT EXISTS (SELECT student FROM observations WHERE lecture=l.id
                                    EXCEPT SELECT student FROM observations WHERE lecture=anchor.id)
                    AND NOT EXISTS (SELECT student FROM observations WHERE lecture=anchor.id
                                    EXCEPT SELECT student FROM observations WHERE lecture=l.id)
                    ORDER BY l.day DESC,l.start DESC,utc_stamp(l.recorded) DESC,l.id DESC LIMIT 8)
                SELECT id,day,start,count(*),sum(status='Present'),sum(status='Review'),
                       sum(status='Not detected')
                FROM recent JOIN observations ON lecture=id GROUP BY id
                ORDER BY day DESC,start DESC,utc_stamp(recorded) DESC,id DESC""", (key,)).fetchall()

    def trend_metrics(self, key):
        """Stream one anonymous view at a time, without joining protected evidence."""
        with self.connect() as db:
            for camera, raw in db.execute(
                    "SELECT camera,metrics FROM camera_views WHERE lecture=?", (key,)):
                view = json.loads(raw)
                if "similarity_bins" in view:
                    view["camera"] = camera
                    yield view

    def recurring_cases(self, sessions):
        """Use only the already matched trend cohort, without reading any camera evidence."""
        if len(sessions) < 3:
            return {}
        placeholders = ",".join("?" for _ in sessions)
        with self.connect() as db:
            return {key:(review, missing) for key, review, missing in db.execute(f"""
                SELECT student,sum(status='Review'),sum(status='Not detected')
                FROM observations WHERE lecture IN ({placeholders})
                  AND status IN ('Review','Not detected')
                GROUP BY student HAVING count(*)>=3 AND count(*)*2>=?""",
                (*sessions, len(sessions)))}

    def paired(self, key):
        with self.connect() as db:
            return db.execute("""SELECT o.lecture,o.student,b.status,o.status,o.label,o.sightings
                FROM observations o LEFT JOIN baseline b USING(lecture,student)
                WHERE o.lecture=? ORDER BY o.label""", (key,)).fetchall()

    def view_count(self, key):
        with self.connect() as db:
            return db.execute("SELECT COUNT(*) FROM camera_views WHERE lecture=?", (key,)).fetchone()[0]

    def views(self, key, *, include_faces=True):
        cutoff = retention_cutoff()
        with self.connect() as db:
            rows = db.execute("""SELECT position,point,camera,stamp,metrics,
                CASE WHEN ? AND utc_stamp(recorded)>=? THEN faces END, COALESCE(utc_stamp(recorded)<?,1) FROM camera_views JOIN lectures ON id=lecture
                WHERE id=? ORDER BY position""", (include_faces, cutoff, cutoff, key))
            result = []
            for position,point,camera,stamp,metrics,faces,expired in rows:
                try:
                    details = json.loads(decode(faces)) if faces else None
                except _RECORD_ERRORS:
                    details = None
                result.append(dict(position=position, point=point, camera=camera, time=stamp,
                                   faces=details, **json.loads(metrics)))
                result[-1]["evidence_expired"] = bool(expired)
            return result

    def dashboard(self, include_keys=False):
        with self.connect() as db:
            today = db.execute("""
                SELECT COUNT(DISTINCT CASE WHEN status='Present' THEN student END),
                       COUNT(DISTINCT id), SUM(status='Review')
                FROM lectures JOIN observations ON id=lecture WHERE day=?""",
                (date.today().isoformat(),)).fetchone()
            rows = db.execute("""
                SELECT day, start, subject || coalesce(' · ' || term,''), captures, SUM(status='Present'),
                       SUM(status='Review'), SUM(status='Not detected'), id
                FROM (SELECT * FROM lectures ORDER BY utc_stamp(recorded) DESC, recorded DESC, id DESC LIMIT 12) LEFT JOIN lecture_terms ON session_id=id
                JOIN observations ON id=lecture GROUP BY id ORDER BY utc_stamp(recorded) DESC, recorded DESC, id DESC""").fetchall()
            return today, rows if include_keys else [r[:-1] for r in rows]

    def find_lectures(self, query="", unresolved=False, offset=0, *, status=None, show_finish=False):
        """Filter before paging. Keep the original tuple layout for existing callers."""
        if status is None:
            status = "Needs review" if unresolved else "All lectures"
        filters = {
            "All lectures": "",
            "Needs review": "AND status IN ('Review','Not detected')",
            "Review": "AND status='Review'",
            "Not detected": "AND status='Not detected'",
            "All present": "",
            "Saved place": "",
        }
        condition = filters[status]
        complete = """AND NOT EXISTS (SELECT 1 FROM observations WHERE lecture=id
                       AND status IN ('Review','Not detected'))""" if status == "All present" else ""
        params = (offset,)
        if status == "Saved place":
            complete = "AND utc_stamp(recorded)>=? AND EXISTS (SELECT 1 FROM review_places WHERE lecture=id)"
            params = (retention_cutoff(), offset)
        terms = query.casefold().split()
        search = "matches_lecture(subject,term,day,start,finish,id) AND" if terms else ""
        extra = "finish," if show_finish else ""
        with self.connect() as db:
            if terms:
                def matches(subject, term, day, start, finish, key):
                    value = f"{subject} {term or ''} {day} {start} {finish} #{key[-6:]}".casefold()
                    return all(term in value for term in terms)
                db.create_function("matches_lecture", 6, matches)
            return db.execute(f"""
                WITH page AS (
                    SELECT id, day, start, finish, subject || coalesce(' · ' || term,'') AS title, captures, recorded
                    FROM lectures LEFT JOIN lecture_terms ON session_id=id
                    WHERE {search} EXISTS (SELECT 1 FROM observations WHERE lecture=id {condition})
                    {complete}
                    ORDER BY day DESC, start DESC, utc_stamp(recorded) DESC, id DESC LIMIT 13 OFFSET ?
                )
                SELECT day, start, {extra} title, captures, SUM(status='Present'),
                       SUM(status='Review'), SUM(status='Not detected'), id
                FROM page JOIN observations ON lecture=id
                GROUP BY id ORDER BY day DESC, start DESC, utc_stamp(recorded) DESC, id DESC
                """, params).fetchall()

    def month(self, month):
        with self.connect() as db:
            return db.execute("""
                WITH ranked AS (
                    SELECT subject, term, student, status, FIRST_VALUE(label) OVER (
                        PARTITION BY subject, term, student ORDER BY day DESC, start DESC, utc_stamp(recorded) DESC, id DESC
                    ) AS latest
                    FROM lectures JOIN observations ON id=lecture LEFT JOIN lecture_terms ON session_id=id
                    WHERE day BETWEEN ? AND ?)
                SELECT subject || coalesce(' · ' || term,''), student, latest, COUNT(*), SUM(status='Present'),
                       SUM(status='Review'), SUM(status='Not detected')
                FROM ranked GROUP BY subject, term, student, latest ORDER BY subject, term, latest
                """, (month + "-01", month + "-31")).fetchall()

    def expired(self, days=15):
        cutoff = retention_cutoff(days)
        with self.connect() as db:
            files = list(expired_files(db, self.reports, cutoff))
        return (item.path for item in files)

    def retention_preview(self):
        cutoff = retention_cutoff()
        with self.connect() as db:
            db.execute("BEGIN")
            return preview(db, self.reports, cutoff)

    def purge(self, *, confirmed=None):
        cutoff = retention_cutoff()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if confirmed is not None:
                if confirmed.cutoff > cutoff or preview(db, self.reports, confirmed.cutoff) != confirmed:
                    raise PreviewChanged("Expired evidence changed. Review the updated counts before removing it.")
                cutoff = confirmed.cutoff
                files = confirmed.files
            db.execute("DELETE FROM drafts WHERE utc_stamp(created)<?", (cutoff,))
            db.execute("""DELETE FROM review_places WHERE lecture IN
                        (SELECT id FROM lectures WHERE utc_stamp(recorded)<?)""", (cutoff,))
            db.execute("""DELETE FROM local_photos WHERE lecture IN
                        (SELECT id FROM lectures WHERE utc_stamp(recorded)<?)""", (cutoff,))
            db.execute("""UPDATE camera_views SET faces=NULL WHERE faces IS NOT NULL AND lecture IN
                        (SELECT id FROM lectures WHERE utc_stamp(recorded)<?)""", (cutoff,))
        if confirmed is None:
            with self.connect() as db:
                files = list(expired_files(db, self.reports, cutoff))
        removed, failed = 0, []
        for item in files:
            try:
                if EvidenceFile.read(item.path) != item:
                    failed.append(item.path.name)
                    continue
                item.path.unlink()
                removed += 1
            except OSError:
                failed.append(item.path.name)
        return removed, failed
