"""Automated register tools exercise with temporary synthetic records only."""
import sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import main,config,settings_manager
import tabs.reports_tab as reports
with tempfile.TemporaryDirectory() as work:
    config.DATA_DIR=Path(work)
    settings_manager.SETTINGS_FILE=Path(work)/'tmp.json'
    main.REPORTS_DIR=reports.REPORTS_DIR=Path(work)/'reports'
    main.REPORTS_DIR.mkdir()
    from core.terms import Terms
    from core.registry import Student
    from tabs.register_tools import RegisterTools
    from core.database import FaceDatabase
    import customtkinter as ctk
    import cv2,numpy as np
    from tkinter import ttk
    eng=main.FaceRecognitionModule.__new__(main.FaceRecognitionModule)
    eng.terms=Terms(Path(work))
    eng.registry=eng.terms.active()
    eng.main_legacy=eng.legacy={}
    eng.db=FaceDatabase(Path(work)/"test.pkl")
    students=[Student.create(f"{i:02}",f"Practice student {i}","A") for i in range(1,12)]
    eng.registry.register(students)
    eng.registry.recycle(students[-1].student_id)
    eng.refresh_gallery()
    with patch.object(main,"FaceRecognitionModule",return_value=eng):
        app=main.AttendanceApp()
    errors=[]
    app.report_callback_exception=lambda cls,val,tb:errors.append(val)
    app.geometry("990x590+0+0")
    app.show_student_database()
    app.update()
    def widgets(parent):
        for w in parent.winfo_children():
            yield w
            yield from widgets(w)
    def click(parent,label):
        button=next(w for w in widgets(parent) if isinstance(w,ctk.CTkButton) and w.cget("text")==label)
        button.invoke()
        app.update()
    def wait(w):
        end=time.monotonic()+60
        while w.busy:
            app.update()
            time.sleep(.04)
            assert time.monotonic()<end and not errors, errors
        app.update()
    def select(window,key=None):
        table=next(w for w in widgets(window) if isinstance(w,ttk.Treeview))
        table.selection_set(key or table.get_children()[0])
        app.update()
    select(app.main_frame,students[0].student_id)
    app.update()
    click(app,"Full screen")
    assert app.board_mode and app.attributes("-fullscreen")
    click(app,"Exit full screen")
    assert not app.board_mode and app.current_page=="students"
    click(app.main_frame,"Edit profile")
    dialog=app.grab_current()
    app.update()
    fields=[w for w in widgets(dialog) if isinstance(w,ctk.CTkEntry)]
    fields[2].delete(0,"end")
    fields[2].insert(0,"B")
    click(dialog,"Save changes")
    assert eng.registry.student(students[0].student_id).division=="B"
    table=next(w for w in widgets(app.main_frame) if isinstance(w,ttk.Treeview))
    table.tk.call(table.heading("Roll","command"))
    app.update()
    assert table.set(table.get_children()[0],"Roll")=="01"
    for row in table.get_children()[:2]:
        x,y,w,h=table.bbox(row,"Pick")
        table.event_generate("<Button-1>",x=x+w//2,y=y+h//2)
        app.update()
    assert len(table.selection())==2
    table.tk.call(table.heading("Roll","command"))
    assert table.set(table.get_children()[0],"Roll")=="10" and len(table.selection())==2
    search=next(w for w in widgets(app.main_frame) if isinstance(w,ctk.CTkEntry))
    search.insert(0,"student 10 A")
    search.focus_set()
    app.update()
    search._entry.event_generate("<<FilterChanged>>")
    app.update()
    assert len(table.get_children())==1 and not table.selection(),table.get_children()
    click(app.main_frame,"Clear")
    assert len(table.get_children())==10
    click(app.main_frame,"Select all")
    with patch("ui.ask_text",return_value="C"), patch("tabs.students_tab.messagebox.askyesno",return_value=True), patch("tabs.students_tab.messagebox.showinfo"):
        click(app.main_frame,"Transfer")
    assert {s.division for s in eng.registry.students().values()}=={"C"}
    click(app.main_frame,"Register tools")
    dialog=app.grab_current()
    app.update()
    dialog.show("Backups")
    click(dialog,"Back up now")
    wait(dialog)
    app.update()
    select(dialog)
    click(dialog,"Verify selected")
    wait(dialog)
    assert "10 students" in dialog.status.cget("text"),dialog.status.cget("text")
    with patch("tabs.register_tools.messagebox.askyesno",return_value=True):
        click(dialog,"Restore selected")
        wait(dialog)
    assert not dialog.winfo_exists()
    dialog=RegisterTools(app)
    dialog.show("Recently deleted")
    select(dialog)
    app.update()
    with patch("tabs.register_tools.messagebox.askyesno",return_value=True):
        click(dialog,"Restore student")
        wait(dialog)
    assert len(eng.registry.students())==11
    dialog=RegisterTools(app)
    dialog.show("Diagnostics")
    click(dialog,"Run checks")
    wait(dialog)
    app.update()
    assert "0 issues" in dialog.status.cget("text"),dialog.status.cget("text")
    dialog.show("Semesters")
    with patch("tabs.register_tools.messagebox.askyesno",return_value=True):
        click(dialog,"Create and open")
        wait(dialog)
    assert eng.registry.term and not eng.registry.students()
    app.show_enrollment()
    form=app.enrollment_tab
    eng.registry.register(students[:2])
    form.refresh_register()
    form.next_button.invoke()
    first = form.selected_id
    form.next_button.invoke()
    assert first and form.selected_id and first != form.selected_id
    form.select("Individual registration")
    pic = cv2.imencode(".jpg",np.full((110,110,3),135,np.uint8))[1].tobytes()
    form.samples=[(pic,np.ones(512))]*3
    form.quality=[(89,"Clear photo"),(88,"Clear photo"),(75,"Move closer")]
    form.update_progress()
    app.update()
    assert form.next_button.cget("state")=="disabled"
    form.explain_photo(2)
    assert "Move closer" in form.hint.cget("text")
    form.reset()
    frame = cv2.imdecode(np.frombuffer(pic,np.uint8),1)
    key = eng.registry.enroll(students[0],[(pic,np.ones(512))]*5,ratings=[(89,"Clear photo")]*5)
    eng.refresh_gallery()
    with patch.object(eng,"enrollment_vector",return_value=(np.ones(512),(89,"Clear photo"),frame)):
        form.validate([frame])
        limit=time.monotonic()+12
        while form.pending:
            app.update()
            assert time.monotonic()<limit
    assert not form.samples and form.comparison and form.comparison[0]==key,form.hint.cget("text")
    click(app,"Review possible duplicate")
    click(app.grab_current(),"Close comparison")
    form.reset()
    dialog=RegisterTools(app)
    dialog.show("Quality")
    app.update()
    updates = [np.array([1., 0.])]*3 + [np.array([.67, -np.sqrt(1-.67**2)])]*3
    with patch.object(eng, "originals", {"test": [np.array([1.,0.])]*4 + [np.array([0.,1.])]}), \
         patch.object(eng, "recent", {"test": updates}):
        click(dialog, "Check reference photos")
        wait(dialog)
        audit = next(w for w in widgets(dialog) if isinstance(w, ttk.Treeview))
        assert audit.item("0", "values")[1:] == ("5", "0.550", "0", "3")
        click(dialog, "Back to quality")
    dialog.close()
    eng.registry.register(students[2:4])
    app.show_student_database()
    app.update()
    table=next(w for w in widgets(app.main_frame) if isinstance(w,ttk.Treeview))
    table.tk.call(table.heading("Roll","command"))
    table.tk.call(table.heading("Roll","command"))
    table.selection_set([s.student_id for s in students[1:3]])
    app.update()
    click(app.main_frame,"Enroll selected")
    assert form.selected_id==students[2].student_id and len(form.waiting)==2
    form.search.insert(0, "=" + students[2].roll)
    form.filter_waiting()
    assert len(form.matches) == 1
    for index in (2,1):
        assert form.selected_id==students[index].student_id and not form.samples
        form.samples=[(pic,np.eye(1,512,index)[0])]*5
        form.quality=[(88,"Clear photo")]*5
        form.update_progress()
        with patch("tabs.enrollment_tab.messagebox.showinfo"), patch("tabs.enrollment_tab.messagebox.showerror") as failure:
            click(app,"Save enrollment")
            assert not failure.called,failure.call_args
        assert not form.camera_active and not form.samples and eng.registry.reference(students[index].student_id)==pic
        if index == 2:
            assert not form.matches and form.needs_choice() and not form.selected_id
            assert form.controls[3].cget("state") == "disabled"
            form.clear_pending_search(None)
            form.next_pending()
    assert not form.queue_ids and list(form.waiting)==[students[3].label]
    app.show_live_capture()
    live=app.live_capture_tab
    app.subject_var.set("Practice")
    live.roster_file.write_text('{"Practice":["missing"]}',encoding="utf8")
    with patch("tabs.live_capture_tab.get_all_subjects",return_value=["Practice"]):
        live.edit_roster()
    app.update()
    dialog=app.grab_current()
    table=next(w for w in widgets(dialog) if isinstance(w,ttk.Treeview))
    assert len(table.get_children())==3
    click(dialog,"Add visible")
    click(dialog,"Reset selection")
    assert all(not table.set(k,"selected") for k in table.get_children())
    click(dialog,"Add visible")
    only=next(w for w in widgets(dialog) if isinstance(w,ctk.CTkCheckBox))
    only.toggle()
    click(dialog,"Clear visible")
    assert not table.get_children()
    only.toggle()
    click(dialog,"Add visible")
    with patch("tabs.live_capture_tab.messagebox.askyesno",return_value=False):
        click(dialog,"Save roster")
    assert live.read_rosters()["Practice"]==["missing"]
    with patch("tabs.live_capture_tab.messagebox.askyesno",return_value=True):
        click(dialog,"Save roster")
    assert live.read_rosters()["Practice"]==[s.student_id for s in students[:3]]
    eng.registry.transfer([eng.registry.students()[students[2].student_id]], "B")
    eng.refresh_gallery()
    with patch("tabs.live_capture_tab.get_all_subjects",return_value=["Practice"]):
        live.edit_roster()
    app.update()
    dialog=app.grab_current()
    group=next(w for w in widgets(dialog) if isinstance(w,ctk.CTkOptionMenu))
    group.set("B")
    group.cget("command")("B")
    with patch("tabs.live_capture_tab.messagebox.askyesno", return_value=False) as confirm:
        click(dialog,"Use only visible")
        assert confirm.called and "2" in confirm.call_args.args[1]
    assert len(live.read_rosters()["Practice"]) == 3
    with patch("tabs.live_capture_tab.messagebox.askyesno", return_value=True) as confirm:
        click(dialog,"Use only visible")
        assert confirm.called
    click(dialog,"Undo")
    click(dialog,"Redo")
    click(dialog,"Save roster")
    assert live.read_rosters()["Practice"] == [students[2].student_id]
    lecture = live.new_lecture()
    assert lecture.roster == (students[2].student_id,) and set(lecture.labels) == set(lecture.roster)
    assert "B (1)" in live.status_label.cget("text")
    app.close_window()
    assert not errors,errors
    print("Edit, backup, restore, recovery, diagnostics, semester and quality controls passed")
