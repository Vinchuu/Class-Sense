"""Internal Word bookmarks and one representative photo per roster entry."""
from itertools import combinations


def matched_students(view, roster, guarded=False):
    return {face.student for face in view.detections
            if face.student in roster and not (guarded and face.flagged) and face.decision in ("strong", "probable", "adaptive")}


def photo_quality(view):
    """Break coverage ties using existing measurements, without running inference again."""
    warnings = len(view.metrics.get("warnings") or [])
    flagged = sum(face.flagged for face in view.detections)
    stability = view.metrics.get("stability")
    detail = view.metrics.get("detail")
    regions = (view.metrics.get("region_quality") or {}).values()
    seen = sum(cell.get("seen", 0) for cell in regions)
    # Focus and exposure may both fail on the same face. Keep the rates separate.
    usable = sum(cell.get("usable", 0) for cell in regions) / seen if seen else -1
    exposed = 1 - sum(cell.get("dark", 0) + cell.get("bright", 0)
                      for cell in regions) / seen if seen else -1
    # Cap detail so noisy images cannot dominate once both are clear enough.
    return (-flagged, usable, exposed, -warnings, stability if stability is not None else -1,
            min(detail, 100) if detail is not None else -1)


def select_photos(lecture):
    """One-based source positions. Prefer the most matches, then additional students."""
    if len(lecture.captures) <= 3:
        return list(range(1, len(lecture.captures)+1))
    roster = set(lecture.roster)
    pool = {}
    for pos, view in enumerate(lecture.captures, 1):
        matches = matched_students(view, roster, lecture.guarded_timing)
        candidates = {face.student for face in view.detections if face.student in roster}
        pool[pos] = (matches, candidates, len(view.detections), photo_quality(view))
    available = pool.copy()
    selected, covered, seen = [], set(), set()
    while pool and len(selected) < 3:
        def rank(pos):
            matches, candidates, faces, quality = pool[pos]
            return (len(matches-covered), len(candidates-seen), len(matches), quality, faces, -pos)

        position = max(pool, key=rank)
        matches, candidates, _, _ = pool.pop(position)
        if len(selected) >= 2 and not (matches-covered or candidates-seen):
            break
        selected.append(position)
        covered.update(matches)
        seen.update(candidates)
    if len(selected) == 2:
        # Spend the spare slot on a flagged view only if it adds review evidence.
        def flags(pos):
            return {f.student for f in lecture.captures[pos-1].detections if f.flagged}
        shown = flags(selected[0]) | flags(selected[1])
        extra = max(pool, key=lambda pos: (len(flags(pos)-shown), available[pos][3], -pos))
        if flags(extra)-shown:
            selected.append(extra)
        return selected
    if len(selected) < 3 or all(m <= covered and c <= seen for m, c, _, _ in pool.values()):
        return selected

    # Keep the strongest overview. Two complementary photos can cover more
    # people together than choosing the next largest group twice.
    first = selected[0]
    primary, visible = available[first][:2]
    bits = {student: 1 << i for i, student in enumerate(lecture.roster)}
    options = {}
    for pos, (matches, candidates, faces, quality) in available.items():
        new_matches = matches - primary
        new_candidates = candidates - visible
        if not (new_matches or new_candidates):
            continue
        masks = (sum(bits[k] for k in new_matches), sum(bits[k] for k in new_candidates))
        priority = (len(new_matches), len(new_candidates), len(matches), quality, faces, -pos)
        if masks not in options or priority > options[masks][0]:
            options[masks] = (priority, pos)
    best = (len(covered - primary), len(seen - visible))
    for left, right in combinations(options, 2):
        score = ((left[0] | right[0]).bit_count(), (left[1] | right[1]).bit_count())
        if score > best:
            best = score
            pair = sorted((options[left], options[right]), reverse=True)
            selected = [first, pair[0][1], pair[1][1]]
            if best[0] + len(primary) == len(roster):
                break
    return selected


def representative_faces(views):
    """Prefer counted evidence. Review-only candidates still need a reference."""
    ranks = {"strong": 3, "probable": 2, "adaptive": 1}
    best = {}
    for photo, view in enumerate(views, 1):
        for number, face in enumerate(view.detections, 1):
            if face.student is None:
                continue
            priority = ranks.get(face.decision, 0)
            rank = (priority > 0, not face.flagged, priority, face.score)
            if face.student not in best or best[face.student][0] < rank:
                best[face.student] = (rank, photo, number)
    return {key: (photo, number) for key, (_, photo, number) in best.items()}


def bookmark(paragraph, name, identifier):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(identifier))
    start.set(qn("w:name"), name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(identifier))
    # Bookmark paragraph content after optional paragraph properties.
    node = paragraph._p
    node.insert(1 if node.pPr is not None else 0, start)
    node.append(end)


def internal_link(paragraph, text, target):
    """Link only to a generated bookmark in this document."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import RGBColor

    link = OxmlElement("w:hyperlink")
    link.set(qn("w:anchor"), target)
    run = paragraph.add_run(text)
    run.font.color.rgb = RGBColor.from_string("12634F")
    run.underline = True
    link.append(run._r)
    paragraph._p.append(link)
