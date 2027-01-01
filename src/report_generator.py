#!/usr/bin/env python3
"""
Report Generation Module
Generate faculty review documents and separate technical scores.
"""

import os
import csv
from core.inputs import filename_part, csv_safe
from io import BytesIO
from core.history import History
from core.report_links import bookmark, internal_link, representative_faces, select_photos, matched_students
from core.capture_schedule import lecture_coverage, timing_warning
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import logging
from config import *

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generate attendance documents and evidence links."""
    
    def __init__(self):
        pass
    
    def _format_student_name(self, student_id):
        """Format a legacy student identifier."""
        try:
            parts = student_id.split('_')
            if len(parts) >= 2:
                roll_no = parts[0]
                name = ' '.join(parts[1:]) 
                return f"Roll No: {roll_no}, Name: {name}"
            else:
                return student_id
        except Exception as e:
            return student_id
    
    def lecture_report(self, lecture, end):
        """Return the faculty attachments. Keep similarity scores local."""
        from docx.oxml import OxmlElement
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        if not lecture.captures:
            raise ValueError("No captures available for this report.")
        results, counts = lecture.assess()
        checkpoints = lecture.checkpoints()
        total = len(checkpoints)
        now = datetime.now()
        filename_part(lecture.subject)
        if lecture.term:
            filename_part(lecture.term)
        title = lecture.subject + (" - " + lecture.term if lecture.term else "")
        base = f"{title}_{now:%Y%m%d_%H%M%S_%f}"
        directory = Path(REPORTS_DIR)
        scores = directory / "scores"
        scores.mkdir(parents=True, exist_ok=True)
        selected = select_photos(lecture)
        photos = [lecture.captures[pos-1] for pos in selected]
        references = representative_faces(photos)
        all_candidates = {f.student for v in lecture.captures for f in v.detections if f.student}
        roster = set(lecture.roster)
        matches = [matched_students(view, roster, lecture.guarded_timing) for view in photos]
        doc = Document()
        section = doc.sections[0]
        section.page_height, section.page_width = Inches(11.69), Inches(8.27)
        section.left_margin = section.right_margin = Inches(.65)
        section.top_margin = section.bottom_margin = Inches(.65)
        doc.styles["Normal"].font.size = Pt(10)
        doc.styles["Normal"].paragraph_format.space_after = Pt(1)
        doc.styles["Normal"].paragraph_format.line_spacing = 1.0
        section.footer.paragraphs[0].text = f"{title}   |   {lecture.day}   |   Faculty review"
        for style in ("Title", "Heading 1", "Heading 2"):
            doc.styles[style].font.color.rgb = RGBColor.from_string("163B32")
        doc.add_heading(title + " | Faculty review", 0)
        doc.add_paragraph(f"{lecture.day}    {lecture.start} - {end}    {total} checkpoints")
        if lecture.recovered:
            doc.add_paragraph("Recovered from saved checkpoints. The end time is the last saved capture. "
                              "Check for missing observations before recording attendance.")
        summary = "   ".join(f"{label}: {list(results.values()).count(label)}"
                             for label in ("Present", "Review", "Not detected"))
        if lecture.strict_timing:
            summary += "   |   Requires a strong match and another match at least 60 seconds apart."
        elif lecture.guarded_timing:
            single = f"one score of {lecture.solo_threshold:.2f} or higher, or " if lecture.solo_threshold <= 1 else ""
            summary += f"   |   Guarded requires {single}two matches 60 seconds apart. Only unflagged matches with valid times qualify."
        elif lecture.paired_timing:
            summary += "   |   Requires two matches at least 60 seconds apart."
        held = sum(view.metrics.get("roster_conflicts", 0) for view in lecture.captures)
        if held:
            summary += f"   |   Semester check excluded {held} face observations. Verify in Timeline."
        similar = [v for v in lecture.captures if v.metrics.get("similar_point")]
        if similar:
            summary += (f"   |   Views with low scene change {len(similar)}. "
                        "Compare in Timeline. These views still count.")
        from core.presentation import screening_summary
        screening = screening_summary(lecture.captures)
        if screening:
            summary += "   |   " + screening
        doc.add_paragraph(summary)
        doc.add_paragraph(f"{len(photos)} of {len(lecture.captures)} photos included   |   "
                          f"{len(set().union(*matches))} distinct roster matches in these photos. "
                          "Attendance uses all checkpoints. Verify unresolved cases before ERP entry.")
        coverage = lecture_coverage(lecture)
        timing_note = timing_warning(lecture, coverage)
        if timing_note:
            doc.add_paragraph(timing_note)
        if coverage:
            doc.add_paragraph(coverage.summary())
            if coverage.missing:
                gaps = coverage.gaps() if len(coverage.missing) <= 12 else (
                    f"{len(coverage.missing)} scheduled gaps. See the text report for times.")
                doc.add_paragraph(gaps + " Missing evidence cannot establish absence.")
        notes = []
        for checkpoint, missing in lecture.missing.items():
            repeated = next((v.metrics["repeated_cameras"] for v in checkpoints.get(checkpoint, ())
                             if v.metrics.get("repeated_cameras")), None)
            note = f"Checkpoint {checkpoint} | Missing cameras: {missing}"
            if repeated:
                note += " | Repeated images skipped for cameras " + ", ".join(map(str, repeated))
                for capture in checkpoints.get(checkpoint, ()):
                    for warning in capture.metrics.get("duplicate_feeds", ()):
                        note += " | " + warning
            notes.append(note)
        if len(notes) <= 3:
            for note in notes:
                doc.add_paragraph(note)
        else:
            doc.add_paragraph(f"Missing cameras at {len(notes)} checkpoints. See the text report for details.")
        flagged_omitted = sum(any(f.flagged for f in view.detections)
                              for pos, view in enumerate(lecture.captures, 1) if pos not in selected)
        if flagged_omitted:
            doc.add_paragraph(f"Check photo flags in {flagged_omitted} additional views in the app.")
        bookmark(doc.add_paragraph("Photo / face links open a candidate. Browse starts manual review. "
                                   "In app means the candidate is in another view."), "Roster", 0)
        table = doc.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 6"
        table.autofit = False
        for column, width in zip(table.columns, (3.0, 1.18, 1.34, 1.28)):
            column.width = Inches(width)
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for cell, column in zip(table.rows[0].cells, table.columns):
            cell.width = column.width
        for cell, heading in zip(table.rows[0].cells, ("Division / roll and name", "Observations", "Status", "Photo / face")):
            cell.text = heading
        for student, status in results.items():
            row = table.add_row()
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            cells = row.cells
            cells[0].text = lecture.label(student)
            cells[1].text = f"{counts[student]}/{total}"
            cells[2].text = status
            if student in references:
                photo, face = references[student]
                internal_link(cells[3].paragraphs[0], f"{photo} / {face}", f"Photo_{photo}")
            elif student in all_candidates:
                cells[3].text = "In app"
            else:
                internal_link(cells[3].paragraphs[0], "Browse", "Photo_1")

        for index, capture in enumerate(photos, 1):
            point = capture.checkpoint or selected[index-1]
            heading = doc.add_heading(f"Photo {index}   /   {len(matches[index-1])} roster matches"
                                      f"   /   Checkpoint {point}   /   Camera {capture.camera}", 2)
            heading.paragraph_format.page_break_before = index == 1
            heading.paragraph_format.space_before = Pt(6)
            heading.paragraph_format.space_after = Pt(2)
            bookmark(heading, f"Photo_{index}", index)
            detail_line = doc.add_paragraph(capture.time)
            detail_line.paragraph_format.keep_with_next = True
            if coverage:
                slot = capture.metrics["scheduled_s"]
                origin = "Manual" if capture.metrics["manual"] else "Automatic"
                detail = capture.metrics.get("followup", "Extra capture") if slot is None else f"Scheduled minute {slot//60}"
                detail_line.add_run(f"    /    {origin}    /    {detail}")
            detail_line.add_run("      ")
            internal_link(detail_line, "Back to roster", "Roster")
            picture_paragraph = doc.add_paragraph()
            # Keep only these selected photos available after the draft is retired.
            capture.image = capture.image_bytes()
            picture = picture_paragraph.add_run().add_picture(BytesIO(capture.image), width=Inches(6))
            if picture.height > Inches(6):
                picture.width = round(picture.width * Inches(6) / picture.height)
                picture.height = Inches(6)
            picture._inline.docPr.set("descr", f"Photo {index}, camera {capture.camera}, {capture.time}")
            picture_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            warnings = capture.metrics.get("warnings", [])
            if warnings:
                doc.add_paragraph("Camera checks  |  " + ", ".join(warnings))
            if not capture.detections:
                doc.add_paragraph("No faces detected. Check the image manually.")
            flagged = [str(i) for i, f in enumerate(capture.detections, 1) if f.flagged]
            if flagged:
                doc.add_heading("Check possible photo or screen presentations", 2)
                doc.add_paragraph("Face numbers " + ", ".join(flagged) +
                                  ". Verify in person. Screening can make errors. Check the attendance rule above.")
            if capture.metrics.get("screening") == "Unavailable":
                doc.add_paragraph("Photo screening was unavailable.")
            elif capture.metrics.get("screening") == "Partial":
                doc.add_paragraph("Only some faces could be screened. Check the original image.")
            unresolved = sum(1 for face in capture.detections
                             if results.get(face.student) != "Present"
                             or face.decision not in ("strong", "probable", "adaptive"))
            if unresolved:
                detail_line.add_run(f"    /    {unresolved} to check")

        with TemporaryDirectory(dir=directory) as staging:
            temp = Path(staging)
            document = temp / (base + ".docx")
            document_text = temp / (base + ".txt")
            technical = temp / (base + ".csv")
            doc.save(document)
            with document_text.open("w", encoding="utf8") as output:
                print(title, lecture.day, lecture.start, end, file=output)
                if lecture.recovered:
                    print("Recovered checkpoints only. End time is the last saved capture.", file=output)
                print(summary, file=output)
                for pos, view in enumerate(lecture.captures, 1):
                    flags = [str(i) for i, f in enumerate(view.detections, 1) if f.flagged]
                    status = view.metrics.get("screening")
                    if flags or status in ("Partial", "Unavailable"):
                        print(f"Checkpoint {view.checkpoint or pos}, camera {view.camera}",
                              status or "", "Verify faces " + ", ".join(flags) if flags else "", file=output)
                if timing_note:
                    print(timing_note, file=output)
                if coverage:
                    print(coverage.summary(), file=output)
                    if coverage.missing:
                        print(coverage.gaps(), "Missing evidence cannot establish absence.", file=output)
                for note in notes:
                    print(note, file=output)
                for view in similar:
                    print(f"Camera {view.camera} | Compare checkpoints {view.metrics['similar_point']} "
                          f"and {view.checkpoint} for low scene change.", file=output)
                for status in ("Present", "Review", "Not detected"):
                    print("=" * 60, file=output)
                    print(status.upper() + " STUDENTS", file=output)
                    for i, (student, result) in enumerate(results.items(), 1):
                        if result == status:
                            pointer = ""
                            if student in references:
                                photo, number = references[student]
                                pointer = f"   |   Photo {photo}, face {number}"
                            elif student in all_candidates:
                                pointer = "   |   Review in app"
                            print(f"{i}. {counts[student]}/{total}  Name: {lecture.label(student)}{pointer}",
                                  file=output)
            with technical.open("w", newline="", encoding="utf-8-sig") as output:
                writer = csv.writer(output)
                writer.writerow(["checkpoint", "camera", "time", "face", "candidate", "score", "decision", "spoof_score", "before_retry", "estimated_stability"])
                for i, capture in enumerate(lecture.captures, 1):
                    for j, face in enumerate(capture.detections, 1):
                        score = "" if face.decision == "poor quality" else round(face.score, 6)
                        writer.writerow([capture.checkpoint or i, capture.camera, capture.time, j, csv_safe(lecture.label(face.student)) if face.student else "", score, face.decision, face.spoof,
                                         face.original_score, face.stability])
            published = []
            try:
                for source, destination in ((technical, scores), (document_text, directory),
                                            (document, directory)):
                    published.append(source.replace(destination / source.name))
                History(directory).save(base, lecture, end, now,
                                        {pos: i for i, pos in enumerate(selected, 1)})
            except Exception:
                for path in published:
                    path.unlink(missing_ok=True)
                raise
        return [str(directory / document.name), str(directory / document_text.name)]

    def generate_report(self, attendance, emotion_summary, subject, time_start, time_end, report_format='both', image_path=None):
        """
        Export the legacy attendance format.
        """
        report_files = []
        
        try:
            timestamp = datetime.now().strftime(REPORT_TIMESTAMP_FORMAT)
            base_filename = f"{filename_part(subject)}_{timestamp}"
            
            if report_format in ['txt', 'both']:
                txt_file = self._generate_txt_report(
                    attendance, emotion_summary, subject,
                    time_start, time_end, base_filename
                )
                if txt_file:
                    report_files.append(txt_file)
            
            if report_format in ['docx', 'both']:
                docx_file = self._generate_docx_report(
                    attendance, emotion_summary, subject,
                    time_start, time_end, base_filename, image_path
                )
                if docx_file:
                    report_files.append(docx_file)
            
            logger.info(f"{len(report_files)} reports created")
            return report_files
            
        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            return []
    
    def _generate_txt_report(self, attendance, emotion_summary, subject, time_start, time_end, base_filename):
        """TXT format report"""
        try:
            filepath = os.path.join(REPORTS_DIR, f"{base_filename}.txt")
            
            date_str = datetime.now().strftime("%Y-%m-%d")
            present = [name for name, status in attendance.items() if status == "Present"]
            absent = [name for name, status in attendance.items() if status == "Absent"]
            total = len(attendance)
            attendance_rate = (len(present) / total * 100) if total > 0 else 0
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write("=" * 70 + "\n")
                f.write(f"ATTENDANCE REPORT\n")
                f.write("=" * 70 + "\n\n")
                
                f.write(f"Subject: {subject}\n")
                f.write(f"Date: {date_str}\n")
                f.write(f"Time: {time_start} – {time_end}\n\n")
                
                f.write("-" * 70 + "\n")
                f.write("ATTENDANCE SUMMARY\n")
                f.write("-" * 70 + "\n\n")
                
                f.write(f"Total Students: {total}\n")
                f.write(f"Present: {len(present)}\n")
                f.write(f"Absent: {len(absent)}\n")
                f.write(f"Attendance Rate: {attendance_rate:.1f}%\n\n")
                
                f.write("-" * 70 + "\n")
                f.write("PRESENT STUDENTS\n")
                f.write("-" * 70 + "\n\n")
                
                if present:
                    for i, name in enumerate(sorted(present), 1):
                        formatted_name = self._format_student_name(name)
                        f.write(f"{i}. {formatted_name}\n")
                else:
                    f.write("No students present\n")
                
                f.write("\n")
                f.write("-" * 70 + "\n")
                f.write("ABSENT STUDENTS\n")
                f.write("-" * 70 + "\n\n")
                
                if absent:
                    for i, name in enumerate(sorted(absent), 1):
                        formatted_name = self._format_student_name(name)
                        f.write(f"{i}. {formatted_name}\n")
                else:
                    f.write("No students absent\n")
                
                # Emotion summary
                f.write("\n")
                f.write("-" * 70 + "\n")
                f.write("CLASS EMOTION SUMMARY\n")
                f.write("-" * 70 + "\n\n")
                
                if emotion_summary and len(emotion_summary) > 0:
                    for emotion, percentage in emotion_summary.items():
                        bar = "█" * int(percentage / 5)
                        f.write(f"{emotion:12} {percentage:5.1f}%  {bar}\n")
                else:
                    f.write("Unavailable for manual uploads\n")
                
                f.write("\n")
                f.write("=" * 70 + "\n")
                f.write(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("ClassSense\n")
                f.write("=" * 70 + "\n")
            
            logger.info(f"TXT report saved")
            return filepath
            
        except Exception as e:
            logger.error(f"TXT report error: {e}")
            return None
    
    def _generate_docx_report(self, attendance, emotion_summary, subject, time_start, time_end, base_filename, image_path=None):
        """DOCX format report"""
        from docx import Document
        from docx.shared import Inches, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        try:
            filepath = os.path.join(REPORTS_DIR, f"{base_filename}.docx")
            
            doc = Document()
            
            style = doc.styles['Normal']
            font = style.font
            font.name = 'Calibri'
            font.size = Pt(11)
            
            # Title
            title = doc.add_heading('Attendance Report', 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # Metadata
            date_str = datetime.now().strftime("%Y-%m-%d")
            metadata = doc.add_paragraph()
            metadata.add_run(f"Subject: ").bold = True
            metadata.add_run(f"{subject}\n")
            metadata.add_run(f"Date: ").bold = True
            metadata.add_run(f"{date_str}\n")
            metadata.add_run(f"Time: ").bold = True
            metadata.add_run(f"{time_start} – {time_end}")
            
            if image_path and os.path.exists(image_path):
                doc.add_heading('Class Capture', 1)
                try:
                    doc.add_picture(image_path, width=Inches(6.0))
                except Exception as e:
                    logger.warning(f"Photo unavailable: {e}")
            
            # Summary
            doc.add_heading('Attendance Summary', 1)
            
            present = [name for name, status in attendance.items() if status == "Present"]
            absent = [name for name, status in attendance.items() if status == "Absent"]
            total = len(attendance)
            attendance_rate = (len(present) / total * 100) if total > 0 else 0
            
            # Summary table
            table = doc.add_table(rows=4, cols=2)
            table.style = 'Light Grid Accent 1'
            
            table.rows[0].cells[0].text = 'Total Students'
            table.rows[0].cells[1].text = str(total)
            table.rows[1].cells[0].text = 'Present'
            table.rows[1].cells[1].text = str(len(present))
            table.rows[2].cells[0].text = 'Absent'
            table.rows[2].cells[1].text = str(len(absent))
            table.rows[3].cells[0].text = 'Attendance Rate'
            table.rows[3].cells[1].text = f"{attendance_rate:.1f}%"
            
            # Present students
            doc.add_heading('Present Students', 1)
            if present:
                for i, name in enumerate(sorted(present), 1):
                    formatted_name = self._format_student_name(name)
                    doc.add_paragraph(f"{i}. {formatted_name}", style='List Number')
            else:
                doc.add_paragraph("No students present")
            
            # Absent students
            doc.add_heading('Absent Students', 1)
            if absent:
                for i, name in enumerate(sorted(absent), 1):
                    formatted_name = self._format_student_name(name)
                    doc.add_paragraph(f"{i}. {formatted_name}", style='List Number')
            else:
                doc.add_paragraph("No students absent")
            
            # Emotion summary
            doc.add_heading('Class Emotion Summary', 1)
            if emotion_summary and len(emotion_summary) > 0:
                for emotion, percentage in emotion_summary.items():
                    p = doc.add_paragraph()
                    p.add_run(f"{emotion}: ").bold = True
                    p.add_run(f"{percentage:.1f}%")
            else:
                doc.add_paragraph("Unavailable for manual uploads")
            
            # Footer
            doc.add_paragraph()
            footer = doc.add_paragraph()
            footer.add_run(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n").italic = True
            footer.add_run("ClassSense").italic = True
            footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # Save document
            doc.save(filepath)
            logger.info(f"DOCX report saved")
            return filepath
            
        except Exception as e:
            logger.error(f"DOCX report error: {e}")
            return None