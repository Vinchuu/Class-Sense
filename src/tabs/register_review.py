"""Review a register without changing the database until the teacher confirms."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import messagebox, ttk
import customtkinter as ctk

from ui import ACCENT, INK, MUTED, RUST, SOFT, font, heading, quiet
from core.registry import review_register
from core.roster import register_query, matches_register


class RegisterReview(ctk.CTkToplevel):
    def __init__(self, app, path, on_saved):
        self.registry = app.face_recognition.registry
        self.path = Path(path)
        self.on_saved = on_saved
        super().__init__(app)
        self.worker = ThreadPoolExecutor(max_workers=1,thread_name_prefix="register")
        self.pending = None
        self.writing = False
        self.title("Review class register")
        self.geometry("785x535")
        self.minsize(680,465)
        self.transient(app)
        self.configure(fg_color="white")
        self.grab_set()
        self.bind("<Escape>", lambda _:self.cancel())
        self.protocol("WM_DELETE_WINDOW",self.cancel)
        self.page = ctk.CTkFrame(self, fg_color="transparent")
        self.page.pack(fill="both", expand=True, padx=24, pady=20)
        self.reload()

    def cancel(self):
        if not self.writing:
            self.destroy()

    def detach_search(self):
        if getattr(self, "search_trace", None):
            self.filter_text.trace_remove("write", self.search_trace)
            self.search_trace = None

    def destroy(self):
        self.detach_search()
        self.worker.shutdown(wait=False,cancel_futures=True)
        super().destroy()

    def reload(self):
        if self.pending is not None:
            return
        self.detach_search()
        for child in self.page.winfo_children():
            child.destroy()
        self.rows = ()
        heading(self.page,"Review class register").pack(anchor="w")
        ctk.CTkLabel(self.page,text="Reading the register and checking student records…",
                     text_color=MUTED).pack(pady=60)
        quiet(self.page,"Cancel",self.cancel,height=40).pack()
        registry,path = self.registry,self.path
        self.pending = self.worker.submit(lambda:review_register(path,registry.students().values()))
        self.after(40,self.poll)

    def poll(self):
        if not self.pending.done():
            self.after(40,self.poll)
            return
        task,self.pending = self.pending,None
        writing,self.writing = self.writing,False
        try:
            result = task.result()
        except Exception as exc:
            self.destroy()
            messagebox.showerror("Import failed" if writing else "Cannot read register",str(exc))
            return
        if writing:
            self.destroy()
            self.on_saved(result)
        else:
            self.rows = result
            self.show_review()

    def show_review(self):
        page = self.page
        for child in page.winfo_children():
            child.destroy()
        counts = Counter(row.status for row in self.rows)
        self.blocked = bool(counts["Fix"])
        self.additions = counts["New"]
        heading(page, "Review class register").pack(anchor="w")
        filename = self.path.name
        if len(filename)>53:
            filename = filename[:35]+"…"+filename[-16:]
        ctk.CTkLabel(page, text=f"{filename}    ·    {len(self.rows)} rows", text_color=MUTED).pack(anchor="w")
        toolbar = ctk.CTkFrame(page,fg_color="transparent")
        toolbar.pack(fill="x",pady=(12,10))
        summary = f"{self.additions} new     {counts['Existing']} existing     {counts['Fix']} to fix"
        ctk.CTkLabel(toolbar,text=summary,font=font(14,True)).pack(side="left")
        if self.blocked:
            self.mode = ctk.CTkSegmentedButton(toolbar,values=["All rows","To fix"],
                                                command=self.render_rows,height=36)
            self.mode.pack(side="right")
            self.mode.set("To fix")
        self.filter_text = ctk.StringVar(value="")
        filters = ctk.CTkFrame(page, fg_color="transparent")
        filters.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(filters, text="Find name, =001 or @A", text_color=MUTED).pack(side="left", padx=(0,8))
        self.search = ctk.CTkEntry(filters, textvariable=self.filter_text, height=34)
        self.search.pack(side="left", fill="x", expand=True)
        quiet(filters, "Clear", lambda: self.filter_text.set(""), width=68, height=34).pack(side="left",padx=(6,0))
        self.search.bind("<Escape>", self.clear_search)
        self.search_rows = [(" ".join(row.values).casefold(),row.values[0],row.values[2])
                            for row in self.rows]
        self.last_filter = None
        actions = ctk.CTkFrame(page,fg_color="transparent")
        actions.pack(side="bottom",fill="x",pady=(12,0))
        self.recheck = quiet(actions,"Recheck file",self.reload,width=125,height=42)
        self.recheck.pack(side="left")
        enabled = self.additions and not self.blocked
        self.submit = ctk.CTkButton(actions,text=f"Import {self.additions} new" if enabled else "Import",
                                    height=42,font=font(14,True),command=self.commit,
                                    fg_color=ACCENT if enabled else "#E4E9DF",text_color_disabled=MUTED,
                                    state="normal" if enabled else "disabled")
        self.submit.pack(side="right")
        self.close_button = quiet(actions,"Cancel" if enabled else "Close",self.cancel,width=95,height=42)
        self.close_button.pack(side="right",padx=10)
        note = ("Correct the source file, save it and select Recheck file. Nothing has been imported." if self.blocked
                else "Search filters the preview only. Import adds all new rows and preserves existing photos." if enabled
                else "Everyone in this file is already registered.")
        ctk.CTkLabel(page, text=note, text_color=RUST if self.blocked else MUTED,
                     anchor="w", wraplength=610, justify="left").pack(side="bottom",fill="x",pady=(8,0))
        self.pager = ctk.CTkFrame(page,fg_color="transparent")
        self.previous = quiet(self.pager,"Previous",lambda:self.show_page(self.offset-100),width=98,height=35)
        self.previous.pack(side="left")
        self.next_page = quiet(self.pager,"Next",lambda:self.show_page(self.offset+100),width=98,height=35)
        self.next_page.pack(side="right")
        self.range_label = ctk.CTkLabel(self.pager,text="",text_color=MUTED)
        self.range_label.pack()
        self.body = body = ctk.CTkFrame(page,fg_color=SOFT)
        body.pack(fill="both",expand=True)
        self.detail = ctk.CTkLabel(body,text="",height=36,text_color=INK,anchor="w",
                                   justify="left",wraplength=580)
        self.detail.pack(side="bottom",fill="x",padx=14,pady=4)
        titles = ("Row","Division","Roll","Name","Review")
        self.table = ttk.Treeview(body, columns=titles,show="headings",height=3,selectmode="browse")
        for title,width in zip(titles,(48,78,74,175,220)):
            self.table.heading(title,text=title,anchor="w")
            self.table.column(title,width=width,minwidth=40,stretch=title in ("Name","Review"))
        scroll = ctk.CTkScrollbar(body,width=13,command=self.table.yview)
        scroll.pack(side="right",fill="y",pady=8)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.tag_configure("Fix",foreground=RUST,background="#FFF5E6")
        self.table.tag_configure("Existing",foreground=MUTED)
        self.table.pack(fill="both",expand=True,padx=(12,0),pady=(10,0))
        self.table.bind("<<TreeviewSelect>>",self.describe)
        self.render_rows("To fix" if self.blocked else "All rows")
        self.search_trace = self.filter_text.trace_add("write",lambda *_:self.render_rows(self.current_mode))

    def clear_search(self, event):
        if self.filter_text.get():
            self.filter_text.set("")
            return "break"

    def render_rows(self, mode):
        self.current_mode = mode
        query = register_query(self.filter_text.get())
        if self.last_filter == (mode, query):
            return
        self.last_filter = (mode, query)
        self.visible = [i for i,(label,roll,division) in enumerate(self.search_rows)
                        if (mode!="To fix" or self.rows[i].status=="Fix")
                        and matches_register(label, roll, query, division)]
        self.show_page(0)

    def show_page(self, offset):
        self.offset = offset
        self.table.delete(*self.table.get_children())
        end = min(offset+100,len(self.visible))
        self.previous.configure(state="normal" if offset else "disabled")
        self.next_page.configure(state="normal" if end<len(self.visible) else "disabled")
        self.range_label.configure(text=f"{offset+1}–{end} of {len(self.visible)}")
        if len(self.visible)>100:
            self.pager.pack(side="bottom",fill="x",before=self.body,pady=(6,0))
        else:
            self.pager.pack_forget()
        for i in self.visible[offset:end]:
            row = self.rows[i]
            roll,name,division = row.values
            self.table.insert("","end",iid=str(i),tags=(row.status,),
                              values=(row.number,division,roll,name,row.detail or row.status))
        if not self.visible:
            self.detail.configure(text="No matching rows. Clear the search or change the filter.")
            return
        first = self.table.get_children()[0]
        self.table.selection_set(first)
        self.table.focus(first)
        self.table.see(first)
        self.describe()

    def describe(self,event=None):
        selection = self.table.selection()
        if selection:
            row = self.rows[int(selection[0])]
            roll,name,division = row.values
            text = row.detail or row.status
            self.detail.configure(text=f"Row {row.number}    ·    {text}    ·    {division[:40]} / {roll[:40]}    {name[:100]}")

    def commit(self):
        if self.pending is not None or self.blocked or not self.additions:
            return
        self.writing = True
        self.submit.configure(text="Saving…",state="disabled")
        self.recheck.configure(state="disabled")
        self.close_button.configure(state="disabled")
        self.pending = self.worker.submit(self.registry.import_review,self.rows)
        self.after(40,self.poll)
