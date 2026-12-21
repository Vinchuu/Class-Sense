"""Teacher review tools for a single stored lecture."""
from collections import Counter
import csv
from io import BytesIO
from tkinter import ttk, filedialog, messagebox
from zipfile import ZipFile
from posixpath import normpath
from xml.etree import ElementTree as ET
import customtkinter as ctk
from PIL import Image, ImageDraw

from core.analysis import compare, coverage


def evidence_picture(history, key, view):
    # Older reports include every image in capture order.
    photo = view.get("report_photo", view["position"])
    if photo is not None:
        return picture(history.reports / (key+".docx"), photo)
    with Image.open(BytesIO(history.local_photo(key, view["position"]))) as source:
        return source.convert("RGB")


def picture(path, position):
    """Use the document drawing order, including images deduplicated by Word."""
    with ZipFile(path) as doc:
        rels = ET.fromstring(doc.read("word/_rels/document.xml.rels"))
        targets = {e.get("Id"): e.get("Target") for e in rels}
        drawings = ET.fromstring(doc.read("word/document.xml")).findall(".//{*}blip")
        key = drawings[position-1].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        member = normpath("word/" + targets[key])
        if not member.startswith("word/media/"):
            raise ValueError("Invalid image reference.")
        with Image.open(BytesIO(doc.read(member))) as img:
            return img.convert("RGB")


def table(parent, columns, height=8):
    frame = ctk.CTkFrame(parent)
    frame.pack(fill="both", expand=True, pady=6)
    widget = ttk.Treeview(frame, show="headings", columns=list(range(len(columns))),
                          height=height, selectmode="browse")
    for i, (heading, width) in enumerate(columns):
        widget.heading(i, text=heading, anchor="w")
        widget.column(i, width=width, minwidth=40)
    bar = ttk.Scrollbar(frame, command=widget.yview)
    widget.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    widget.pack(fill="both", expand=True)
    return widget


def note(parent, text):
    label = ctk.CTkLabel(parent, text=text, text_color="#385849", wraplength=720,
                         justify="left", anchor="w")
    label.pack(fill="x", pady=4)
    return label


class Insights(ctk.CTkToplevel):
    pages = ["Overview", "Coverage", "Compare", "Timeline", "Camera health"]

    def __init__(self, app, key=None):
        super().__init__(app)
        self.app = app
        self.title("ClassSense   /   Lecture analysis")
        scale = app._get_window_scaling()
        self.geometry(f"{min(1020,int((app.winfo_screenwidth()-40)/scale))}x{min(730,int((app.winfo_screenheight()-100)/scale))}")
        self.transient(app)
        self.grab_set()
        self.sessions = app.history.sessions()
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(18, 10))
        ctk.CTkLabel(top, text="Lecture analysis", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        names = [f"{day}   {start}   /   {subject}   ·   {i+1}" for i, (_,day,start,subject,_) in enumerate(self.sessions)]
        if not names:
            note(self, "Complete a lecture to start exploring classroom observations.")
            return
        self.session_index = {name:i for i,name in enumerate(names)}
        self.lecture = ctk.CTkComboBox(top, values=names, state="readonly", width=375, height=39,
                                      fg_color="white", border_width=0, corner_radius=12,
                                      button_color="white", button_hover_color="#DCEFE4",
                                      command=self.load)
        self.lecture.pack(side="right")
        self.lecture.set(names[next((i for i,r in enumerate(self.sessions) if r[0]==key),0)])
        self.nav = ctk.CTkSegmentedButton(self, values=self.pages, command=self.render, height=34)
        self.nav.pack(fill="x", padx=20)
        self.nav.set(self.pages[0])
        self.body = ctk.CTkFrame(self, fg_color="white")
        self.body.pack(fill="both", expand=True, padx=20, pady=16)
        self.load()

    def load(self, event=None):
        self.key, _, _, _, self.points = self.sessions[self.session_index[self.lecture.get()]]
        self.rows = self.app.history.paired(self.key)
        self.views = self.app.history.views(self.key)
        self.render(self.nav.get())

    def render(self, page):
        for child in self.body.winfo_children():
            child.destroy()
        self.box = ctk.CTkFrame(self.body, fg_color="transparent")
        self.box.pack(fill="both", expand=True, padx=16, pady=12)
        if not self.views and page in ("Coverage", "Camera health", "Timeline"):
            note(self.box, "This older report has no stored camera measurements. Open its DOCX in Reports.")
            return
        if page == "Compare" and (not self.rows or self.rows[0][2] is None):
            note(self.box, "Comparison is available for lectures processed after this update.")
            return
        [self.overview, self.coverage, self.compare, self.timeline, self.health][self.pages.index(page)]()

    def coverage(self):
        cameras = sorted({v["camera"] for v in self.views})
        note(self.box, "Usable face views / all detections in each image region. Empty cells may be empty seats or blind spots.")
        grid = ctk.CTkFrame(self.box, fg_color="transparent")
        def draw(value):
            for child in grid.winfo_children():
                child.destroy()
            views = [v for v in self.views if v["camera"] == int(value.split()[-1])]
            for i, (seen, good) in enumerate(coverage(views)):
                r, c = divmod(i, 4)
                color = "#F0F3EC" if not seen else "#c5eee0" if good/seen >= .75 else "#ffe4b9"
                text = f"{'ABC'[r]}{c+1}\n{good} / {seen}" if seen else f"{'ABC'[r]}{c+1}\nNo detections"
                ctk.CTkLabel(grid, text=text, fg_color=color, text_color="#1C382E",
                             corner_radius=10, font=ctk.CTkFont(size=15, weight="bold")).grid(
                                 row=r, column=c, sticky="nsew", padx=4, pady=4)
        choices = [f"Camera {n}" for n in cameras]
        ctk.CTkOptionMenu(self.box, values=choices, command=draw).pack(anchor="w", pady=8)
        note(self.box, "Green means at least 75% passed image quality checks. Amber suggests checking focus and camera placement. Rows run from top to bottom.")
        grid.pack(fill="both", expand=True)
        for i in range(4):
            grid.columnconfigure(i, weight=1, uniform="x")
        for i in range(3):
            grid.rowconfigure(i, weight=1, uniform="y")
        draw(choices[0])

    def compare(self):
        changed = sum(r[2] != r[3] for r in self.rows)
        note(self.box, f"{changed} of {len(self.rows)} proposals changed with approved updates. Supply a separate roll call to measure accuracy.")
        actions = ctk.CTkFrame(self.box, fg_color="transparent")
        actions.pack(fill="x", pady=8)
        summary = note(self.box, "Enter Present or Absent in the actual column. The comparison uses the stored predictions.")
        def export():
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                                initialfile="roll_call.csv", filetypes=[("CSV","*.csv")])
            if not path:
                return
            try:
                with open(path,"w",encoding="utf-8-sig",newline="") as file:
                    writer = csv.writer(file)
                    writer.writerow(["session","student","actual","division_roll_name"])
                    for row in self.rows:
                        writer.writerow([row[0], row[1], "", row[4]])
                summary.configure(text="Template saved. Fill in actual using Present or Absent. Keep the other columns unchanged.")
            except OSError as exc:
                messagebox.showerror("Template",str(exc),parent=self)
        def score():
            path = filedialog.askopenfilename(parent=self,filetypes=[("CSV","*.csv")])
            if not path:
                return
            try:
                results = compare(self.rows,path)
                summary.configure(text="\n".join(
                    f"{name}   ·   Precision {p}   ·   Recall {r}   ·   False marks {fp}   ·   Missed or pending {miss}   ·   Review {review}"
                    for name,(p,r,fp,miss,review) in zip(("Originals","Adaptive"), results)))
            except (OSError, ValueError, csv.Error) as exc:
                messagebox.showerror("Check roll call",str(exc),parent=self)
        ctk.CTkButton(actions,text="Export roll call",command=export).pack(side="left")
        ctk.CTkButton(actions,text="Score completed CSV",command=score).pack(side="left",padx=8)
        t = table(self.box,[("Student",330),("Originals only",125),("With updates",125)])
        for r in sorted(self.rows,key=lambda r:r[2]==r[3]):
            t.insert("","end",values=(r[4],r[2],r[3]))

    def timeline(self):
        if all(v["faces"] is None for v in self.views):
            note(self.box, "Individual evidence has expired or cannot be read under this Windows account.")
            return
        note(self.box, "Select a student and a camera view to inspect the numbered evidence. A missing match needs manual verification.")
        selector = ttk.Combobox(self.box, values=[r[4] for r in self.rows], state="readonly")
        selector.pack(fill="x", pady=6)
        selector.current(0)
        panel = ctk.CTkFrame(self.box, fg_color="transparent")
        panel.pack(fill="both", expand=True)
        left = ctk.CTkFrame(panel,fg_color="transparent")
        left.pack(side="left", fill="both", expand=True)
        t = table(left,[("Point",50),("Time",76),("Cam",45),("Face / decision",175)])
        preview = ctk.CTkLabel(panel, text="", width=350, fg_color="#18312A", text_color="white",wraplength=300)
        preview.pack(side="right",fill="both",expand=True,padx=(10,0))
        def show(event=None):
            if not t.selection():
                return
            v = self.views[int(t.selection()[0])]
            if not preview.winfo_exists():
                return
            key = self.rows[selector.current()][1]
            try:
                if v["faces"] is None:
                    raise ValueError()
                img = evidence_picture(self.app.history, self.key, v)
                paint = ImageDraw.Draw(img)
                for name,_,bounds,_ in v["faces"]:
                    if name == key:
                        paint.rectangle(bounds, outline="#00eaff",width=4)
                img.thumbnail((350,330))
                preview.configure(image=ctk.CTkImage(img,size=img.size),text="")
            except Exception:
                preview.configure(image=ctk.CTkImage(Image.new("RGB",(1,1),"#18312A"), size=(1,1)),
                                  text="Image unavailable or expired.")
        def populate(event=None):
            t.delete(*t.get_children())
            key = self.rows[selector.current()][1]
            for i,v in enumerate(self.views):
                matches = [f"{n} / {d}" + (" • check photo" if flagged else "")
                           for n,(name,d,_,flagged) in enumerate(v["faces"] or [],1) if name==key]
                detail = ", ".join(matches) or ("Unavailable" if v["faces"] is None else "No match")
                t.insert("","end",iid=str(i),values=(v["point"],v["time"],v["camera"],detail))
            t.selection_set("0")
        selector.bind("<<ComboboxSelected>>", populate)
        t.bind("<<TreeviewSelect>>", show)
        populate()

    def health(self):
        note(self.box, "Brightness runs from 0 to 255. Detail is Laplacian variance. Low detail can reflect the scene or focus. Photo flags require a teacher check.")
        note(self.box, "Stability estimates how similar a face embedding is to a clear view (0–1). It is experimental and does not establish identity.")
        retry_count = sum(v.get("retries_mirror",0) for v in self.views)
        if any(v.get("mirror_enabled") for v in self.views):
            supported = sum(v.get("supported_mirror",0) for v in self.views)
            note(self.box, f"Mirrored ArcFace   /   {retry_count} retries   /   {supported} supported candidates")
        t = table(self.box,[("Point",46),("Cam",40),("Resolution",96),("FPS",48),("Retries",54),("Light",52),("Detail",57),
                            ("Stability",65),("Flags / tested",100),("Diagnostics",205)])
        for v in self.views:
            warnings = list(v.get("warnings",[]))
            if v.get("missing"):
                warnings.append("Unavailable cameras " + v["missing"])
            if v.get("screening") != "Checked":
                warnings.append(v.get("screening","No check"))
            t.insert("","end",values=(v["point"],v["camera"],v.get("resolution","-"),v.get("fps") or "-",v.get("retries","-"),v.get("light","-"),
                v.get("detail","-"),v["stability"] if v.get("stability") is not None else "-",f'{v.get("flagged",0)} / {v.get("checked",0)}',", ".join(warnings) or "OK"))

    def overview(self):
        counts = Counter(r[3] for r in self.rows)
        note(self.box, f"{len(self.rows)} roster entries   /   {self.points} checkpoints   /   {len(self.views)} stored camera views")
        for status, color in (("Present","#12826a"),("Review","#ce8426"),("Not detected","#597963")):
            note(self.box, f"{status}   {counts[status]}   ({counts[status]/max(1,len(self.rows)):.1%})")
            bar = ctk.CTkProgressBar(self.box, progress_color=color, fg_color="#E9EEE3", height=10)
            bar.pack(fill="x")
            bar.set(counts[status]/max(1,len(self.rows)))
        filters = ctk.CTkFrame(self.box,fg_color="transparent")
        filters.pack(fill="x",pady=(16,2))
        search = ctk.CTkEntry(filters,placeholder_text="Search name, division or roll")
        search.pack(side="left",fill="x",expand=True)
        t = table(self.box,[("Student",370),("Observations",110),("Proposed status",135)])
        def refresh(event=None):
            t.delete(*t.get_children())
            for r in self.rows:
                if search.get().casefold() in r[4].casefold() and mode.get() in ("All",r[3]):
                    t.insert("","end",values=(r[4],f"{r[5]} / {self.points}",r[3]))
        mode = ctk.CTkOptionMenu(filters,values=["All","Present","Review","Not detected"],command=refresh)
        mode.pack(side="right",padx=8)
        search.bind("<KeyRelease>",refresh)
        refresh()
