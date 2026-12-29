"""Disposable teacher rehearsal. No access to the installed register, cameras or email."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch


def rehearse(check, day_two=False):
    import cv2
    import numpy as np
    import main
    from core.attendance import Capture, Detection, Lecture, Policy
    from core.registry import Registry, Student
    from tabs import live_capture_tab, enrollment_tab
    from tkinter import messagebox

    registry = Registry(main.DATA_DIR/"students.sqlite")
    records = [Student.create(f"{i:02}",f"Practice student {i}",div)
               for div in ("A","B") for i in range(1,7)]
    registry.register(records)
    keys = [s.student_id for s in records if s.roll!="06"]
    labels = {s.student_id:s.label for s in records}
    (main.DATA_DIR/"lecture_rosters.json").write_text(json.dumps({"DBMS":keys[:5]}))
    board = np.full((380,660,3),(44,36,33),np.uint8)
    cv2.putText(board,"PRACTICE   /   SIMULATED CLASSROOM",(42,55),0,.78,(255,255,255),2)
    boxes = []
    for i in range(10):
        x,y = 80+125*(i%5),140+130*(i//5)
        cv2.circle(board,(x,y),40,(182,125,76),-1)
        cv2.putText(board,str(i+1),(x-15,y+8),0,.75,(255,255,255),2)
        boxes.append((x-40,y-40,x+40,y+40))
    if day_two:
        from practice_camera import Classroom
        room = Classroom()
        # This file is running in its own disposable Python process.
        live_capture_tab.monotonic = lambda: room.seconds
        live_capture_tab.datetime = room

    class PracticeCamera:
        def __init__(self, source):
            self.stop = Event()

        def snapshot(self):
            sample = board.copy()
            cv2.putText(sample, f"Practice   {int(monotonic())}", (45, 355), 0, .6, (255,255,255), 1)
            return sample

    def measure(frame, bounds, regions):
        from core.regions import assess
        from face_recognition_module import MIN_FACE_SIZE_RECO, BLUR_THRESHOLD_ENROLL
        return assess(frame, bounds, True, regions, minimum=MIN_FACE_SIZE_RECO,
                      focus_limit=BLUR_THRESHOLD_ENROLL)[0]

    def framing(frame, balanced, zones, *, include_regions=False):
        from core.regions import mark_grid
        regions = {}
        marked = frame.copy()
        if include_regions:
            mark_grid(marked)
        simulated = room.boxes if day_two else boxes
        usable = 0
        for bounds in simulated:
            passed = measure(frame, bounds, regions)
            usable += int(passed)
            cv2.rectangle(marked, bounds[:2], bounds[2:], (112,225,134) if passed else (36,162,255), 2)
        result = marked, usable, len(simulated)
        return (*result, regions) if include_regions else result

    def observe(frame, lecture, stamp, camera, point):
        faces = []
        ids = room.angles[camera-1] if day_two else range(len(keys))
        for i,index in enumerate(ids):
            key = keys[index]
            bounds = room.boxes[i] if day_two else boxes[i]
            if day_two and (key not in lecture.roster or index == 4):
                faces.append(Detection(bounds, None, .12, "unknown"))
            elif key in lecture.roster:
                uncertain = key == lecture.roster[0]
                faces.append(Detection(bounds, key, .38 if uncertain else .81,
                                       "review" if uncertain else "strong"))
        image = cv2.imencode(".jpg",frame)[1].tobytes()
        from core.analysis import inspect_view
        regions = {}
        for face in faces:
            measure(frame, face.box, regions)
        metrics = inspect_view(frame, faces, region_quality=regions)
        return Capture(stamp,faces,image,camera,point,metrics),frame

    def unavailable(*args,**kwargs):
        messagebox.showinfo("Practice session","Use the simulated classroom and sample records in this session.")

    engine = SimpleNamespace(registry=registry,labels=labels,legacy={},recent={},
        originals={k:[None]*5 for k in keys},db=SimpleNamespace(data=dict.fromkeys(keys)),
        get_all_students=lambda:list(keys),observe=observe,framing=framing,
        suggestions=lambda lecture: ())
    class PracticeApp(main.AttendanceApp):
        def show_settings(self):
            unavailable()

        def show_cleanup(self):
            unavailable()

        def show_enrollment(self):
            super().show_enrollment()
            if self.current_page=="enrollment":
                for button in self.enrollment_tab.controls[:4]:
                    button.configure(state="disabled")

        def show_live_capture(self):
            super().show_live_capture()
            if self.current_page=="live_capture":
                self.live_capture_tab.upload_btn.configure(state="disabled")
                self.live_capture_tab.extras.configure(state="disabled")
                if day_two:
                    room.install(self.live_capture_tab)

    with patch.object(main,"FaceRecognitionModule",return_value=engine), \
         patch.object(main,"EmailAutomation",return_value=SimpleNamespace(send_attendance_report=lambda *a,**k:False)), \
         patch.object(live_capture_tab,"Camera",room.camera if day_two else PracticeCamera), \
         patch.object(enrollment_tab,"Camera",PracticeCamera):
        app = PracticeApp()
        app.title("ClassSense   /   PRACTICE ONLY   /   Simulated camera and students")
        app.settings_manager.update({"sources":"0\n1" if day_two else "0","email_enabled":False,
            "faculty_emails":{"DBMS":"","Networks":""},"subjects_configured":True})
        engine.refresh_student = lambda key: None
        # Prevent changing the simulated directory or saving personal files in practice.
        app.enrollment_tab.import_register = unavailable
        app.enrollment_tab.save_template = unavailable
        from tabs import students_tab
        original_question = students_tab.messagebox.askyesno
        def confirm(title,*args,**kwargs):
            if title=="Confirm":
                unavailable()
                return False
            return original_question(title,*args,**kwargs)
        students_tab.messagebox.askyesno = confirm
        for i,subject in enumerate(("Networks","DBMS")):
            lecture = Lecture(subject,tuple(keys[5:]),Policy(),"09:00",labels=labels)
            view,_ = observe(room.board if day_two else board,lecture,"09:01",1,1)
            lecture.captures.append(view)
            if i:
                app.history.checkpoint(lecture,[view],[])
            else:
                app.report_generator.lecture_report(lecture,"10:00")
        if day_two:
            app.show_live_capture()
            app.subject_var.set("DBMS")
            app.live_capture_tab.on_subject_selected("DBMS")
        else:
            app.show_dashboard()
        if not check:
            app.mainloop()
            return
        errors = []
        app.report_callback_exception = lambda cls,value,trace: errors.append(value)
        app.update()
        app.show_enrollment()
        assert len(app.enrollment_tab.waiting)==2
        app.show_student_database()
        app.show_reports()
        app.show_live_capture()
        tab = app.live_capture_tab
        assert "DBMS" in tab.subjects
        app.subject_var.set("DBMS")
        tab.on_subject_selected("DBMS")
        if day_two:
            room.select("Dim left seats")
        tab.begin_preview()
        app.update()
        tab.check_framing()
        deadline = monotonic()+15
        while tab.framing_task:
            app.update()
            sleep(.02)
            assert monotonic() < deadline and not errors, errors
        assert tab.frozen
        if day_two:
            from tabs.region_map import RegionMap
            maps = [w for row in tab.feed_container.winfo_children() for w in row.winfo_children()
                    if isinstance(w, RegionMap)]
            assert len(maps) == 2
            assert all(m.regions["A1"]["dark"] and m.regions["C1"]["dark"] for m in maps)
            assert all(not m.regions["A4"]["dark"] for m in maps)
            room.select("Both live")
        tab.check_framing()
        assert not tab.frozen
        if day_two:
            tab.check_framing()
            deadline = monotonic()+15
            while tab.framing_task:
                app.update()
                sleep(.02)
                assert monotonic() < deadline and not errors, errors
            app.update()
            assert tab.frozen
            maps = [w for row in tab.feed_container.winfo_children() for w in row.winfo_children()
                    if isinstance(w, RegionMap)]
            assert len(maps) == 2
            for panel in maps:
                panel.select(0)
                assert "low light 1 → 0" in panel.change.cget("text")
            tab.check_framing()
        tab.start_automated_session()
        assert not tab.previous_checks
        def wait():
            end = monotonic()+45
            while tab.busy or tab.finishing:
                app.update()
                sleep(.02)
                assert monotonic()<end and not errors, errors
        wait()
        assert len(tab.lecture.results())==5
        if day_two:
            from core.capture_schedule import lecture_coverage
            from docx import Document
            active = tab.lecture
            assert len(active.captures) == 2
            assert [active.results()[key] for key in keys[:5]] == [
                "Review", "Present", "Present", "Present", "Not detected"]
            assert active.counts()[keys[2]] == 1
            for mode in ("Camera 2 frozen", "Both offline", "Both live", "Camera 2 offline", "Both live"):
                room.select(mode)
                app.update()
                room.advance_button.invoke()
                wait()
            assert len(active.checkpoints()) == 5 and len(active.captures) == 8
            assert active.missing == {2: "2", 4: "2"}
            assert active.captures[2].metrics["repeated_cameras"] == [2]
            assert lecture_coverage(active).missing == (1200,)
            room.select("Duplicate feed")
            tab.capture_btn.invoke()
            wait()
            assert len(active.captures) == 9 and active.captures[-1].camera == 1
            assert active.captures[-1].metrics["duplicate_feeds"] == [
                "Camera 2 repeated camera 1 at checkpoint 6"]
            assert active.missing[6] == "2"
            room.advance_button.invoke()
            wait()
            app.update()
            dialog = app.grab_current()
            assert dialog and dialog.cover.winfo_ismapped()
            dialog.destroy()
            report = next(main.REPORTS_DIR.glob("DBMS*.docx"))
            document = Document(report)
            assert len(document.inline_shapes) == 2
            text = " ".join(p.text for p in document.paragraphs)
            assert "2 of 9 photos included" in text
            assert "5/6 scheduled" in text and "scheduled minute 20" in text
            assert "Camera 2 repeated camera 1 at checkpoint 6" in text
            print("Practice passed with frozen, offline, recovered and duplicate feeds")
        else:
            tab.stop_camera(send=False)
            wait()
        assert len(app.history.sessions())==2 and len(app.history.unfinished())==1
        assert not errors, errors
        app.close_window()
        print("Practice register, enrollment, history, preview, lecture and reports passed")


if __name__=="__main__":
    if "--temporary-child" in sys.argv:
        sys.path.insert(0,str(Path(__file__).resolve().parent/"src"))
        rehearse("--check" in sys.argv, "--day-two" in sys.argv)
    else:
        with TemporaryDirectory(prefix="ClassSensePractice-") as folder:
            dest = Path(folder)
            shutil.copytree(Path(__file__).resolve().parents[1]/"src",dest/"src",
                            ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            (dest/"assets").mkdir()
            shutil.copyfile(Path(__file__).resolve().parents[1]/"assets/ClassSense.ico",
                            dest/"assets/ClassSense.ico")
            shutil.copyfile(__file__,dest/"practice.py")
            if "--day-two" in sys.argv:
                shutil.copyfile(Path(__file__).with_name("practice_camera.py"),dest/"practice_camera.py")
            subprocess.run([sys.executable,"-E","-s","-B","-X","utf8","practice.py","--temporary-child",
                            *[arg for arg in ("--check","--day-two") if arg in sys.argv]],cwd=dest,check=True)
