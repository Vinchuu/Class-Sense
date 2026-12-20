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


def rehearse(check):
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
    image = cv2.imencode(".jpg",board)[1].tobytes()

    class PracticeCamera:
        def __init__(self, source):
            self.stop = Event()

        def snapshot(self):
            return board.copy()

    def observe(frame, lecture, stamp, camera, point):
        faces = []
        for i,key in enumerate(keys):
            if key in lecture.roster:
                uncertain = key==lecture.roster[0]
                faces.append(Detection(boxes[i],key,.38 if uncertain else .81,
                                       "review" if uncertain else "strong"))
        return Capture(stamp,faces,image,camera,point),board

    def unavailable(*args,**kwargs):
        messagebox.showinfo("Practice session","Use the simulated classroom and sample records in this session.")

    engine = SimpleNamespace(registry=registry,labels=labels,legacy={},recent={},
        originals={k:[None]*5 for k in keys},db=SimpleNamespace(data=dict.fromkeys(keys)),
        get_all_students=lambda:list(keys),observe=observe,framing=lambda *args:(board,10,10))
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

    with patch.object(main,"FaceRecognitionModule",return_value=engine), \
         patch.object(main,"EmailAutomation",return_value=SimpleNamespace(send_attendance_report=lambda *a,**k:False)), \
         patch.object(live_capture_tab,"Camera",PracticeCamera), \
         patch.object(enrollment_tab,"Camera",PracticeCamera):
        app = PracticeApp()
        app.title("ClassSense   /   PRACTICE ONLY   /   Simulated camera and students")
        app.settings_manager.update({"sources":"0","email_enabled":False,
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
            view,_ = observe(board,lecture,"09:01",1,1)
            lecture.captures.append(view)
            if i:
                app.history.checkpoint(lecture,[view],[])
            else:
                app.report_generator.lecture_report(lecture,"10:00")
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
        assert "DBMS" in tab.subject_dropdown.cget("values")
        app.subject_var.set("DBMS")
        tab.on_subject_selected("DBMS")
        tab.begin_preview()
        app.update()
        tab.start_automated_session()
        def wait():
            end = monotonic()+45
            while tab.busy or tab.finishing:
                app.update()
                sleep(.02)
                assert monotonic()<end and not errors, errors
        wait()
        assert len(tab.lecture.results())==5
        tab.stop_camera(send=False)
        wait()
        assert len(app.history.sessions())==2 and len(app.history.unfinished())==1
        assert not errors, errors
        app.close_window()
        print("Practice register, enrollment, history, preview, lecture and reports passed")


if __name__=="__main__":
    if "--temporary-child" in sys.argv:
        sys.path.insert(0,str(Path(__file__).resolve().parent/"src"))
        rehearse("--check" in sys.argv)
    else:
        with TemporaryDirectory(prefix="ClassSensePractice-") as folder:
            dest = Path(folder)
            shutil.copytree(Path(__file__).resolve().parents[1]/"src",dest/"src",
                            ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
            shutil.copyfile(__file__,dest/"practice.py")
            subprocess.run([sys.executable,"-E","-s","-B","-X","utf8","practice.py","--temporary-child",
                            *(["--check"] if "--check" in sys.argv else [])],cwd=dest,check=True)
