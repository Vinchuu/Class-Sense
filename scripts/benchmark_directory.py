"""Exercise filtering on 200 invented students without loading any database."""
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from types import SimpleNamespace
from tkinter import ttk
import customtkinter as ctk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.registry import Student
from tabs.students_tab import StudentsTab
import ui


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def main():
    app = ctk.CTk()
    app.geometry("784x570")
    ui.setup(app)
    records = [Student.create(f"{i:02}",f"Practice student {i}","A") for i in range(1,201)]
    students = {s.student_id:s for s in records}
    app.face_recognition = SimpleNamespace(registry=SimpleNamespace(students=lambda:students),
                                          db=SimpleNamespace(data={}),legacy={},originals={},recent={})
    app.show_enrollment = lambda:None
    StudentsTab(app).render(app)
    search = next(w for w in descendants(app) if isinstance(w,ctk.CTkEntry))
    table = next(w for w in descendants(app) if isinstance(w,ttk.Treeview))
    app.update()
    search.focus_set()
    app.update()
    times = []
    for _ in range(5):
        start = perf_counter()
        for query,expected in (("student 12",12),("student 1",119),("student",200),("",200)):
            search.delete(0,"end")
            if query:
                search.insert(0,query)
            search._entry.event_generate("<<FilterChanged>>")
            app.update()
            assert len(table.get_children())==expected,(query,len(table.get_children()))
        times.append(1000*(perf_counter()-start))
    print(f"200 students, four filter changes, median {median(times):.1f} ms over five runs")
    app.destroy()


if __name__=="__main__":
    main()
