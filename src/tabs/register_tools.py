"""Students > Register tools. Long-running operations stay off the Tk thread."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from queue import SimpleQueue, Empty
from tkinter import messagebox, ttk
import customtkinter as ctk
from ui import OptionMenu

from core.diagnostics import check_register
from core.register_backup import save_backup, restore_backup, snapshots, verify_backup
from core.terms import MAIN, Terms
from ui import heading, quiet, font, MUTED, ACCENT, RUST, SOFT


class RegisterTools(ctk.CTkToplevel):
    sections = ("Semesters","Recently deleted","Backups","Diagnostics","Quality")

    def __init__(self,app):
        super().__init__(app)
        self.app = app
        self.engine = app.face_recognition
        self.registry = self.engine.registry
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.geometry("725x515")
        self.minsize(660,470)
        self.title("Register tools")
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.bind("<Escape>",lambda _:self.close())
        page = ctk.CTkFrame(self,fg_color="#FFFEF9")
        page.pack(fill="both",expand=True,padx=10,pady=10)
        header = ctk.CTkFrame(page,fg_color="transparent")
        header.pack(fill="x",padx=22,pady=(16,10))
        heading(header,"Register tools").pack(side="left")
        ctk.CTkLabel(header,text=self.registry.term or MAIN,text_color=ACCENT,font=font(15,True)).pack(side="right")
        self.nav = ctk.CTkSegmentedButton(page,values=list(self.sections),command=self.show,height=40)
        self.nav.pack(fill="x",padx=22)
        self.status = ctk.CTkLabel(page,text="",anchor="w",justify="left",text_color=MUTED,wraplength=580)
        self.status.pack(side="bottom",fill="x",padx=22,pady=(2,12))
        self.body = ctk.CTkFrame(page,fg_color="transparent")
        self.body.pack(fill="both",expand=True,padx=22,pady=(14,0))
        self.show(self.sections[0])

    def close(self):
        if self.busy:
            self.status.configure(text="Wait for the current task to finish.")
        else:
            self.worker.shutdown(wait=False,cancel_futures=True)
            self.destroy()

    def show(self,name):
        self.nav.set(name)
        self.status.configure(text="")
        for child in self.body.winfo_children():
            child.destroy()
        try:
            (self.semesters,self.deleted,self.backups,self.diagnostics,self.quality)[self.sections.index(name)]()
        except Exception as exc:
            self.status.configure(text=str(exc),text_color=RUST)

    def run(self, task, complete):
        if self.busy:
            return
        self.busy = True
        self.messages = SimpleQueue()
        self.nav.configure(state="disabled")
        self.status.configure(text="Working…",text_color=MUTED)
        future = self.worker.submit(task)

        def poll():
            latest = None
            try:
                while True:
                    latest = self.messages.get_nowait()
            except Empty:
                if latest:
                    self.status.configure(text=latest)
            if not future.done():
                self.after(80,poll)
                return
            self.busy = False
            self.nav.configure(state="normal")
            try:
                result = future.result()
                self.status.configure(text="")
                complete(result)
            except Exception as exc:
                self.status.configure(text=str(exc),text_color=RUST)
        poll()

    def note(self,text):
        ctk.CTkLabel(self.body,text=text,anchor="w",justify="left",text_color=MUTED,
                     wraplength=580).pack(fill="x",pady=(0,12))

    def bar(self):
        row = ctk.CTkFrame(self.body,fg_color="transparent")
        row.pack(fill="x",pady=5)
        return row

    def semesters(self):
        terms = self.engine.terms
        self.note("Each semester has its own students, lecture rosters and backups. Switching keeps previous reports and lecture history available.")
        row = self.bar()
        current = OptionMenu(row,values=terms.names(),width=245,height=40)
        current.set(self.registry.term or MAIN)
        current.pack(side="left")

        def activate(name):
            if name == (self.registry.term or MAIN):
                return
            self.run(lambda:self.engine.switch_term(name),self.changed)
        quiet(row,"Open register",lambda:activate(current.get()),height=40).pack(side="left",padx=10)
        ctk.CTkLabel(self.body,text="Create semester",font=font(18,True)).pack(anchor="w",pady=(15,6))
        row = self.bar()
        ctk.CTkLabel(row,text="Start year").pack(side="left")
        year = ctk.CTkEntry(row,width=100,height=39)
        year.insert(0,str(date.today().year))
        year.pack(side="left",padx=(10,25))
        ctk.CTkLabel(row,text="Semester").pack(side="left")
        semester = OptionMenu(row,values=[str(i) for i in range(1,13)],height=39,width=90)
        semester.pack(side="left",padx=10)
        carry = ctk.CTkCheckBox(self.body,text="Copy active students and their original photos")
        carry.pack(anchor="w",pady=10)
        def create():
            start,number = year.get().strip(),semester.get()
            source = self.registry if carry.get() else None
            try:
                label = Terms.label(start,number)
            except ValueError as exc:
                self.status.configure(text=str(exc),text_color=RUST)
                return
            detail = "Copy profiles and photos only." if source else "Start with an empty register."
            if not messagebox.askyesno("New semester",f"Create and open {label}? {detail}",parent=self):
                return
            def task():
                self.engine.switch_term(terms.create(start,number,source))
            self.run(task,self.changed)
        ctk.CTkButton(self.body,text="Create and open",height=40,command=create).pack(anchor="w",pady=4)

    def changed(self,_):
        self.app.live_capture_tab.roster_file = self.engine.registry.roster_path
        self.app.subject_var.set("Choose a subject")
        self.close()
        self.app.show_student_database()

    def table(self,columns,rows):
        body = ctk.CTkFrame(self.body,fg_color=SOFT)
        body.pack(fill="both",expand=True,pady=(0,8))
        table = ttk.Treeview(body,columns=columns,show="headings",height=3,selectmode="browse")
        for i,title in enumerate(columns):
            table.column(title,width=(105 if len(columns)>3 else 250 if i==0 else 135),anchor="w")
            table.heading(title,text=title,anchor="w")
        bar = ctk.CTkScrollbar(body,width=14,command=table.yview)
        bar.pack(side="right",fill="y",pady=8)
        table.configure(yscrollcommand=bar.set)
        table.pack(fill="both",expand=True,padx=(12,0),pady=9)
        for i,values in enumerate(rows):
            table.insert("","end",iid=str(i),values=values)
        return table

    def deleted(self):
        self.note("Deleted profiles stay recoverable for seven days. Removing a profile here leaves prior backups and historical reports intact.")
        records = self.registry.removed()
        if not records:
            self.note("No profiles are waiting for recovery.")
            return
        actions = self.bar()
        table = self.table(("Student","Expires"),[row[1:] for row in records])

        def act(permanent):
            if self.busy or not table.selection():
                return
            key,label,_ = records[int(table.selection()[0])]
            verb = "Permanently remove from recovery" if permanent else "Restore"
            if not messagebox.askyesno(verb,f"{verb}  {label}?",parent=self,default="no"):
                return
            def task():
                if permanent:
                    self.registry.forget(key)
                else:
                    self.registry.recover_student(key)
                    self.engine.refresh_student(key)
            self.run(task,self.changed)
        ctk.CTkButton(actions,text="Restore student",command=lambda:act(False),height=40).pack(side="left")
        quiet(actions,"Remove permanently",lambda:act(True),height=40).pack(side="left",padx=10)

    def backups(self):
        self.note("This Windows account keeps up to 7 daily, 7 manual and 2 pre-restore backups for 7 days. Includes current profiles, photos and approved updates. Excludes deleted profiles, saved rosters, history and reports.")
        paths = snapshots(self.registry)
        actions = self.bar()
        def backup_done(path):
            self.show("Backups")
            self.status.configure(text="Backup saved in "+str(path.parent),text_color=MUTED)
        ctk.CTkButton(actions,text="Back up now",command=lambda:self.run(
            lambda:save_backup(self.registry),backup_done),height=40).pack(side="left")
        if not paths:
            self.note("No backups available for this register yet.")
            return
        types = {"safety":"Before restore","daily":"Automatic","manual":"Manual"}
        rows, available = [], []
        for p in paths:
            try:
                size = p.stat().st_size
            except OSError:
                continue
            available.append(p)
            rows.append((p.stem[:10]+"   "+p.stem[11:19].replace("-",":"),
                         types.get(p.stem.rsplit("_",1)[-1],"Register"),f"{size/1024:.0f} KB"))
        paths = available
        if not paths:
            self.note("Backups changed. Reopen this section.")
            return
        table = self.table(("Created locally","Source","Size"),rows)

        def verify():
            if self.busy:
                return
            if not table.selection():
                self.status.configure(text="Select a backup to check.",text_color=MUTED)
                return
            index = int(table.selection()[0])
            def done(result):
                profiles,enrolled,photos = result
                self.status.configure(text=f"Verified {rows[index][0]}    ·    {profiles} students    ·    "
                                           f"{enrolled} enrolled    ·    {photos} photos",text_color=ACCENT)
            self.run(lambda:verify_backup(self.registry,paths[index],self.messages.put),done)

        quiet(actions,"Verify selected",verify,height=40).pack(side="left",padx=(10,0))

        def restore():
            if self.busy or not table.selection():
                return
            index = int(table.selection()[0])
            path = paths[index]
            if not messagebox.askyesno("Restore register",
                    f"Restore the {rows[index][0]} backup? The current register will be saved as Before restore. "
                    "Review and save lecture rosters again before taking attendance.",parent=self,default="no"):
                return
            def task():
                restore_backup(self.registry,path,progress=self.messages.put)
                self.messages.put("Refreshing face recognition…")
                self.engine.refresh_gallery()
            self.run(task,self.changed)
        quiet(actions,"Restore selected",restore,height=40).pack(side="left",padx=10)

    def diagnostics(self):
        self.note("Check the current register, protected photo sets, face embeddings, saved rosters and lecture database. This check makes no changes.")
        button = ctk.CTkButton(self.bar(),text="Run checks",height=40)
        button.pack(side="left")
        def done(result):
            total,enrolled,counts = result
            if hasattr(button, "results"):
                button.results.master.destroy()
            button.results = self.table(("Check","Issues"),list(counts.items()))
            self.status.configure(text=f"{total} registered    ·    {enrolled} enrolled    ·    {sum(counts.values())} issues",
                                  text_color=RUST if any(counts.values()) else ACCENT)
        button.configure(command=lambda:self.run(lambda:check_register(
            self.registry,self.app.history,self.engine.legacy),done))

    def audit_photos(self):
        from core.attendance import Policy
        from core.quality import reference_check, supports_update, stable_updates
        settings = self.app.settings_manager.get("recognition_policy") or {}

        def scan():
            policy = Policy(**settings)
            rows = []
            skipped = 0
            originals, updates, labels = self.engine.gallery_snapshot()
            for key, refs in originals.items():
                if len(refs) < 3:
                    skipped += 1
                    continue
                weak, cutoff = reference_check(refs, policy)
                recent = sum(not supports_update(refs, v, policy)
                             for v in updates.get(key, ()))
                samples = updates.get(key, ())
                held = len(samples) - len(stable_updates(refs, samples, policy))
                if weak or recent or held:
                    rows.append((labels.get(key, key), ", ".join(map(str, weak)) or "—",
                                 f"{cutoff:.3f}", recent, held))
            return rows, len(originals) - skipped, skipped

        def done(result):
            rows, checked, skipped = result
            for child in self.body.winfo_children():
                child.destroy()
            quiet(self.body, "Back to quality", lambda: self.show("Quality"), height=36).pack(anchor="w", pady=(0, 10))
            self.note(f"{checked} profiles checked   ·   {len(rows)} to review   ·   {skipped} with too few photos")
            self.note("Photo numbers flag unusual permanent views. The cutoff applies with photo support enabled. "
                      "Recent counts updates without majority support. Drift counts updates excluded from matching.")
            if rows:
                table = self.table(("Student", "Photo numbers", "Cutoff", "Recent", "Drift"), rows)
                table.column("Student", width=230)
        self.run(scan, done)

    def quality(self):
        rows,tips,total = self.registry.quality_summary()
        quiet(self.body, "Check reference photos", self.audit_photos, height=36).pack(anchor="w", pady=(0, 10))
        rated = sum(row[1] for row in rows)
        self.note(f"{rated} of {total} enrolled students have saved photo ratings. Older profiles without scores are excluded. These are capture scores, not attendance confidence.")
        if not rows:
            self.note("Save a five-photo enrollment to see scores by division.")
            return
        if tips:
            self.note("Most frequent suggestions    " + "    ·    ".join(f"{tip} ({n})" for tip,n in tips[:3]))
        self.table(("Division","Students","Photos","Mean / 100","Lowest"),rows)
