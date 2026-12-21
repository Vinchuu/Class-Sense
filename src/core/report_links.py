"""Internal Word bookmarks and one representative photo per roster entry."""
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import RGBColor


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
    link = OxmlElement("w:hyperlink")
    link.set(qn("w:anchor"), target)
    run = paragraph.add_run(text)
    run.font.color.rgb = RGBColor.from_string("12634F")
    run.underline = True
    link.append(run._r)
    paragraph._p.append(link)
