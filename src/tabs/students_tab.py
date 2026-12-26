"""Directory for registered students and protected biometric references."""
import re
from core.roster import register_query, matches_register
from tkinter import messagebox, ttk
import customtkinter as ctk
from ui import heading, quiet, ACCENT, MUTED, font


def natural_key(value):
    return tuple(int(part) if i%2 else part.casefold()
                 for i,part in enumerate(re.split(r"(\d+)",str(value))))


class StudentsTab:
    def __init__(self, app):
        self.app = app

    def render(self, container):
        engine = self.app.face_recognition
        layout = ctk.CTkFrame(container, fg_color="transparent")
        layout.pack(fill="both", expand=True, padx=24, pady=24)
        head = ctk.CTkFrame(layout,fg_color="transparent")
        head.pack(fill="x",pady=(0,18))
        heading(head,"Students").pack(side="left")
        ctk.CTkButton(head,text="Open enrollment",command=self.app.show_enrollment,
                      font=font(14,True),height=42).pack(side="right")
        if hasattr(engine,"terms"):
            from tabs.register_tools import RegisterTools
            quiet(head,"Register tools",lambda:RegisterTools(self.app),height=42).pack(side="right",padx=10)
            if engine.registry.term:
                ctk.CTkLabel(head,text=engine.registry.term,text_color=MUTED).pack(side="left",padx=12)
        if hasattr(engine,"terms"):
            quiet(head,"Select all",lambda:select_all(None),width=92,height=42).pack(side="right")
        toolbar = ctk.CTkFrame(layout,fg_color="transparent")
        toolbar.pack(fill="x",pady=(0,12))
        search = ctk.CTkEntry(toolbar, placeholder_text="Name, =001 or @A", height=40)
        search.pack(side="left",fill="x",expand=True,padx=(0,10))
        def clear_filters():
            search.delete(0,"end")
            division.set("All divisions")
            mode.set("All")
            refresh()

        quiet(toolbar,"Clear",clear_filters,width=65,height=40).pack(side="right",padx=(8,0))
        mode = ctk.CTkSegmentedButton(toolbar,values=["All","Pending","Enrolled"],height=40,
                                      command=lambda _:refresh())
        mode.set("All")
        mode.pack(side="right")
        body = ctk.CTkFrame(layout, fg_color="#F1F3EB", corner_radius=15)
        body.pack(fill="both", expand=True)
        columns = ("Pick", "Division", "Roll", "Name", "Photos", "Updates")
        table = ttk.Treeview(body, columns=columns, show="headings", selectmode="extended", height=3)
        scroll = ctk.CTkScrollbar(body, width=20, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", pady=9)
        table.pack(fill="both", expand=True, padx=(10,0), pady=9)
        order = None
        reverse = False

        def sort_by(column):
            nonlocal order,reverse
            reverse = order==column and not reverse
            order = column
            for key in columns[1:]:
                table.heading(key,text=key + ((" ↓" if reverse else " ↑") if key==order else ""))
            sort_rows()

        def sort_rows():
            if order is None:
                return
            def value(row):
                text = table.set(row,order)
                return natural_key("0" if order=="Photos" and text=="Pending" else text)
            table.set_children("",*sorted(table.get_children(),key=value,reverse=reverse))
            if table.selection():
                table.see(table.selection()[0])
            else:
                table.yview_moveto(0)

        def pick(event):
            if table.identify_column(event.x)=="#1" and table.identify_region(event.x,event.y)=="cell":
                row = table.identify_row(event.y)
                if row in students:
                    table.selection_toggle(row)
                    table.focus(row)
                    table.focus_set()
                return "break"

        table.bind("<Button-1>",pick)
        scale = table.master._get_widget_scaling()
        for key,width in zip(columns,(54,95,78,215,98,99)):
            table.heading(key,text=key,anchor="w")
            if key!="Pick":
                table.heading(key,command=lambda k=key:sort_by(k))
            table.column(key,width=round(width*scale),minwidth=round(45*scale),stretch=key=="Name")
        table.tag_configure("pending",foreground="#665137")
        footer = ctk.CTkFrame(layout, fg_color="transparent")
        footer.pack(fill="x", pady=(14, 0))
        count = ctk.CTkLabel(footer, text="")
        count.pack(side="left")

        empty = ctk.CTkLabel(body, text="", text_color=MUTED, fg_color="#FFFEF9", font=font(15))
        students = engine.registry.students()
        divisions = sorted({s.division for s in students.values()})
        division = ctk.CTkOptionMenu(toolbar, values=["All divisions", *divisions],
                                    width=135, height=40, dynamic_resizing=False, command=lambda _:refresh())
        division.pack(side="right",padx=(0,10))

        rows = {}
        last_filter = None
        visible_count = ""

        def rebuild():
            nonlocal last_filter
            if rows:
                table.delete(*rows)
                rows.clear()
            for key,student in students.items():
                enrolled = key in engine.db.data
                table.insert("", "end", iid=key, tags=() if enrolled else ("pending",),
                             values=("☐",student.division,student.roll,student.name,
                                     len(engine.originals.get(key,[])) or "Pending",len(engine.recent.get(key,[]))))
                rows[key] = (student.division,enrolled,student.label.casefold())
            for key in sorted(engine.legacy.keys()-students.keys()):
                row = table.insert("", "end", values=("", "Legacy", "", key, len(engine.legacy[key]), 0))
                rows[row] = (None,True,key.casefold())
            last_filter = None
            refresh()

        def refresh(event=None):
            nonlocal last_filter, visible_count
            words = register_query(search.get())
            group,status = division.get(),mode.get()
            if last_filter == (words,group,status):
                return
            last_filter = (words,group,status)
            visible = [key for key,(section,enrolled,label) in rows.items()
                       if (group=="All divisions" or section==group)
                       and (status=="All" or enrolled==(status=="Enrolled"))
                       and matches_register(label, students[key].roll if key in students else None, words, section)]
            if table.selection():
                table.selection_set([])
            table.focus("")
            table.set_children("",*visible)
            table.yview_moveto(0)
            sort_rows()
            total = len(visible)
            pending_count = sum(not rows[key][1] for key in visible)
            visible_count = f"{total} records" + (f" · {pending_count} pending" if pending_count else "")
            empty.place_forget()
            if not total:
                empty.configure(text="No matching students." if students or engine.legacy else
                                "Open enrollment to import your class list or add a student.")
                empty.place(relx=.5, rely=.55, anchor="center")
            update_actions()

        checked = set()
        last_actions = None

        def update_actions(event=None):
            nonlocal checked,last_actions
            selection = table.selection()
            current = set(selection).intersection(students)
            for key in checked.symmetric_difference(current):
                if table.exists(key):
                    table.set(key,"Pick","☑" if key in current else "☐")
            checked = current
            valid = len(selection)==1 and selection[0] in students
            many = len(selection)>1 and all(k in students for k in selection)
            count.configure(text=f"{len(selection)} selected" if selection else visible_count)
            pending = (valid or many) and all(key not in engine.db.data for key in selection)
            actions = valid,many,pending
            if last_actions==actions:
                return
            last_actions = actions
            enroll.configure(text="Enroll selected" if many and pending else "Complete enrollment",
                             state="normal" if pending else "disabled",
                             fg_color=ACCENT if pending else "#E4E9DF")
            reset.configure(state="normal" if valid and not pending else "disabled")
            edit.configure(text="Transfer" if many else "Edit profile",
                           state="normal" if (many or valid) and hasattr(engine,"terms") else "disabled")
            delete.configure(state="normal" if valid else "disabled")

        def complete(event=None):
            selected=table.selection()
            if len(selected)>1 and all(k in students and k not in engine.db.data for k in selected):
                picks = set(selected)
                ordered = [k for k in table.get_children() if k in picks]
                self.app.show_enrollment()
                self.app.enrollment_tab.start_queue(ordered)
                return
            if len(selected)!=1 or selected[0] not in students or selected[0] in engine.db.data:
                messagebox.showinfo("Enrollment","Select a pending student to collect photos.")
                return
            label=students[selected[0]].label
            self.app.show_enrollment()
            form=self.app.enrollment_tab
            if label in form.waiting:
                form.register.set(label)
                form.select(label)

        def edit_profile(event=None):
            selection = table.selection()
            if not hasattr(engine,"terms") or not selection or selection[0] not in students:
                return
            if len(selection)>1:
                if not all(k in students for k in selection):
                    return
                from tkinter.simpledialog import askstring
                target = askstring("Transfer students",f"Destination division for {len(selection)} students",parent=self.app)
                if not target:
                    return
                if not messagebox.askyesno("Confirm transfer",
                        f"Move {len(selection)} selected students to {target.strip().upper()}? Rolls stay the same. Review affected lecture rosters afterwards.",
                        default="no",parent=self.app):
                    return
                try:
                    moved = engine.registry.transfer([students[k] for k in selection],target)
                except Exception as exc:
                    messagebox.showerror("Transfer failed",str(exc))
                    return
                engine.labels.update({key:student.label for key,student in engine.registry.students().items()})
                self.app.show_student_database()
                messagebox.showinfo("Transfer complete",f"{moved} students moved.")
                return
            student = students[selection[0]]
            dialog = ctk.CTkToplevel(self.app)
            dialog.title("Edit student")
            dialog.geometry("440x455")
            dialog.transient(self.app)
            dialog.grab_set()
            body = ctk.CTkFrame(dialog)
            body.pack(fill="both",expand=True,padx=12,pady=12)
            heading(body,"Edit student").pack(anchor="w",padx=22,pady=(14,4))
            fields = []
            for label,value in (("Roll number",student.roll),("Full name",student.name),("Division",student.division)):
                ctk.CTkLabel(body,text=label).pack(anchor="w",padx=22)
                field = ctk.CTkEntry(body,height=38)
                field.insert(0,value)
                field.pack(fill="x",padx=22,pady=(0,6))
                fields.append(field)
            ctk.CTkLabel(body,text="Photos stay with this student. Changing roll or division requires a review of affected rosters. Past reports stay unchanged.",
                         wraplength=355,justify="left",text_color=MUTED).pack(anchor="w",padx=22,pady=7)

            def save():
                try:
                    engine.registry.edit(student,*(field.get() for field in fields))
                except Exception as exc:
                    messagebox.showerror("Cannot save student",str(exc),parent=dialog)
                    return
                engine.labels[student.student_id] = engine.registry.student(student.student_id).label
                dialog.destroy()
                self.app.show_student_database()

            actions = ctk.CTkFrame(body,fg_color="transparent")
            actions.pack(fill="x",padx=22,pady=6)
            quiet(actions,"Cancel",dialog.destroy,height=40).pack(side="left")
            ctk.CTkButton(actions,text="Save changes",command=save,height=40).pack(side="right")

        def change(remove):
            selected = table.selection()
            if len(selected)!=1 or selected[0] not in students:
                messagebox.showinfo("Directory", "Select a registered student first.")
                return
            student_id = selected[0]
            action = "Move this profile and its photos to Recently deleted for 7 days" if remove else "Reset approved appearance updates"
            if not messagebox.askyesno("Confirm", f"{action} for {students[student_id].label}?"):
                return
            try:
                if remove:
                    engine.registry.recycle(student_id)
                    students.pop(student_id, None)
                else:
                    engine.registry.reset(student_id)
                engine.refresh_student(student_id)
                if remove:
                    groups = ["All divisions", *sorted({s.division for s in students.values()})]
                    division.configure(values=groups)
                    if division.get() not in groups:
                        division.set("All divisions")
                rebuild()
            except Exception as exc:
                messagebox.showerror("Directory", str(exc))

        enroll = ctk.CTkButton(footer, text="Complete enrollment", command=complete, height=40,
                               font=font(14,True), text_color_disabled=MUTED)
        enroll.pack(side="right")
        reset = quiet(footer,"Reset updates",lambda:change(False),height=40,width=116)
        reset.pack(side="right",padx=10)
        delete = ctk.CTkButton(footer,text="Delete",width=80,fg_color="transparent",text_color="#A7372F",
                               hover_color="#FCE6DF",command=lambda:change(True),height=40)
        delete.pack(side="right")
        edit = quiet(footer,"Edit profile",edit_profile,width=106,height=40)
        edit.pack(side="right",padx=5)
        def select_all(event):
            table.selection_set([k for k in table.get_children() if k in students])
            return "break"
        table.bind("<Control-a>",select_all)
        table.bind("<Return>",edit_profile)
        table.bind("<<TreeviewSelect>>", update_actions)
        search.bind("<<FilterChanged>>", refresh)
        def filter_changed(event):
            event.widget.event_generate("<<FilterChanged>>",when="tail")
        for action in ("<KeyRelease>","<<Paste>>","<<Cut>>"):
            search.bind(action,filter_changed)
        rebuild()
