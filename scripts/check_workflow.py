"""Day 10 scripted classroom rehearsal. Run against a temporary copy of src."""
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter, sleep
from types import SimpleNamespace
from unittest.mock import patch


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def exercise(output, rounds):
    import cv2
    import numpy as np
    import customtkinter as ctk
    from PIL import ImageGrab
    from tkinter import messagebox
    import main
    from core.registry import Registry, Student
    from core.attendance import Capture, Detection
    from tabs.insights import TimelinePreview
    from tabs import live_capture_tab

    assert Path(main.__file__).resolve().parent == Path.cwd() / "src"
    registry = Registry(main.DATA_DIR / "students.sqlite")
    subjects = ["Database Systems Division A", "Computer Networks Division B"]
    people = [Student.create(f"{i:03}", f"Practice student {i}", section)
              for section in ("A", "B") for i in range(1, 101)]
    registry.register(people)
    labels = {s.student_id:s.label for s in people}
    rosters = {subject:[s.student_id for s in people if s.division == subject[-1]] for subject in subjects}
    (main.DATA_DIR/"lecture_rosters.json").write_text(json.dumps(rosters))
    frame = np.full((540, 960, 3), (49, 47, 31), np.uint8)
    boxes = []
    for i in range(100):
        x, y = 47+96*(i%10), 50+50*(i//10)
        boxes.append((x-20, y-20, x+20, y+20))
        cv2.circle(frame, (x,y), 18, (99, 132, 74), -1)
        cv2.putText(frame, str(i+1), (x-11,y+4), 0, .4, (255,255,255), 1)
    cv2.putText(frame, "SYNTHETIC CLASSROOM", (10,18), 0, .48, (255,255,255), 1)

    class Camera:
        def __init__(self, source):
            self.stop = Event()

        def snapshot(self):
            return frame.copy()

    def observe(image, lecture, stamp, camera, point):
        faces = [Detection(boxes[i], key, .42 if i==76 else .83, "review" if i==76 else "strong")
                 for i,key in enumerate(lecture.roster)]
        return Capture(stamp, faces, cv2.imencode(".jpg", image)[1].tobytes(), camera, point), image

    engine = SimpleNamespace(registry=registry, labels=labels, legacy={}, recent={}, originals={},
        db=SimpleNamespace(data=dict.fromkeys(labels)), get_all_students=lambda:list(labels),
        observe=observe, suggestions=lambda lecture: ())
    errors = []
    with patch.object(main,"FaceRecognitionModule",return_value=engine), \
         patch.object(main,"EmailAutomation",return_value=SimpleNamespace()), \
         patch.object(live_capture_tab,"Camera",Camera), \
         patch.object(messagebox,"askretrycancel",return_value=False), \
         patch.object(messagebox,"showwarning",side_effect=AssertionError):
        app = main.AttendanceApp()
        app.title("ClassSense   /   Day 10   /   Simulated class")
        app.report_callback_exception = lambda cls, value, tb: errors.append(value)
        app.settings_manager.update({"sources":"0","email_enabled":False,
            "faculty_emails":dict.fromkeys(subjects,""),"subjects_configured":True})
        app.geometry("1120x650+0+0")
        app.update()
        tab = app.live_capture_tab

        def wait(test):
            end = perf_counter()+25
            while not test():
                app.update()
                assert not errors and perf_counter()<end, errors
                sleep(.005)
            app.update()
            assert not errors, errors

        def screenshot(window, name):
            if output is None:
                return
            window.update()
            hwnd = int(window.wm_frame(), 0)
            image = ImageGrab.grab(window=hwnd)
            assert image.width > 500 and image.getextrema()[0][1] > 100
            image.save(output / (name+".png"))

        data = []
        for i in range(rounds):
            subject = subjects[i%2]
            section = subject[-1]
            start = perf_counter()
            next(w for w in walk(app.main_frame) if isinstance(w,ctk.CTkButton)
                 and "New lecture" in w.cget("text")).invoke()
            app.update()
            tab.subject_dropdown.invoke()
            app.update()
            picker = app.grab_current()
            picker.query.set(subject.split()[0]+" Division "+section)
            app.update()
            picker.confirm.invoke()
            app.update()
            assert app.subject_var.get() == subject
            tab.try_btn.invoke()
            app.update()
            assert tab.previewing and not tab.lecture
            tab.start_btn.invoke()
            wait(lambda: tab.lecture and tab.lecture.captures and not tab.busy)
            start_ms = round(1000*(perf_counter()-start))
            assert tuple(rosters[subject]) == tab.lecture.roster
            if i == 0:
                screenshot(app, "started")
            tab.stop_camera(send=False)
            wait(lambda: not tab.lecture and not tab.busy and not tab.finishing)
            app.show_dashboard()
            app.update()
            record = app.history.find_lectures(subject)[0][-1]
            search = next(w for w in walk(app.main_frame) if isinstance(w, ctk.CTkEntry))
            search.focus_force()
            app.update()
            start = perf_counter()
            search.insert(0, "#"+record[-6:])
            search.event_generate("<KeyRelease>", keysym="1")
            def cards():
                return [w for w in walk(app.main_frame) if hasattr(w, "update_lecture") and w.winfo_ismapped()]
            immediate = bool(search._entry.bind("<Return>"))
            if immediate:
                search.event_generate("<Return>")
            else:
                wait(lambda: len(cards()) == 1)
                cards()[0].action()
            app.update()
            analysis = app.grab_current()
            assert analysis.key == record
            entry = analysis.roster_search
            entry.focus_set()
            app.update()
            entry.insert(0, "=077 @"+section)
            entry.event_generate("<Return>")
            app.update()
            preview = next(w for w in walk(analysis.box) if isinstance(w, TimelinePreview))
            wait(lambda: preview.photo is not None and preview.rendered is not None)
            evidence_ms = round(1000*(perf_counter()-start))
            assert analysis.rows[analysis.student_index][1] == rosters[subject][76]
            assert any("Face 77" in w.cget("text") for w in walk(analysis.box) if isinstance(w,ctk.CTkLabel))
            x,y,*_ = boxes[76]
            assert preview.photo.getpixel((x,y)) == (0,234,255)
            if hasattr(preview, "locate"):
                assert preview.zoom > 1 and abs(preview.cx-(x+20)) < 2, (preview.zoom, preview.cx)
            if i == 0:
                screenshot(analysis, "evidence")
            analysis.destroy()
            app.update()
            search.delete(0,"end")
            search.event_generate("<KeyRelease>", keysym="BackSpace")
            wait(lambda: len(cards()) == min(i+1,12))
            data.append(dict(division=section, start_ms=start_ms, evidence_ms=evidence_ms, direct=immediate))
            print(data[-1], flush=True)
        screenshot(app, "lectures")
        app.close_window()
        print("Medians", median(row["start_ms"] for row in data), median(row["evidence_ms"] for row in data))
        if output:
            (output/"times.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    if "--child" in sys.argv:
        if Path(__file__).resolve() != Path.cwd() / "run.py" or (Path.cwd() / "data").exists():
            raise RuntimeError("Rehearsal requires an empty temporary workspace.")
        sys.path.insert(0, str(Path.cwd()/"src"))
        exercise(Path(sys.argv[2]) if sys.argv[2] else None, int(sys.argv[3]))
    else:
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("--output", type=Path)
        parser.add_argument("--rounds", type=int, default=6, choices=range(1,13))
        args = parser.parse_args()
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
        with TemporaryDirectory(prefix="ClassSenseRehearsal-") as work:
            root = Path(work)
            shutil.copytree(Path(__file__).resolve().parents[1]/"src",root/"src",
                            ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            (root/"assets").mkdir()
            shutil.copyfile(Path(__file__).resolve().parents[1]/"assets/ClassSense.ico",
                            root/"assets/ClassSense.ico")
            shutil.copyfile(__file__, root/"run.py")
            subprocess.run([sys.executable,"-E","-s","-B","-X","utf8","run.py","--child",
                            str(args.output.resolve()) if args.output else "",str(args.rounds)],cwd=root,check=True)
