import gc
from datetime import datetime
from ui import font, heading, line, quiet, ACCENT, INK, RUST, WASH, LINE, MUTED
import customtkinter as ctk
from tkinter import messagebox
from tabs.insights import Insights


class DashboardTab:
    def __init__(self, app):
        self.app = app

    def recover(self, key, button, dialog=None, expected_views=None):
        tab = self.app.live_capture_tab
        if tab.busy or tab.lecture:
            return
        button.configure(text="Saving...", state="disabled")
        tab.busy = True

        def export():
            lecture = self.app.history.recover(key, verify_images=True, expected_views=expected_views)
            self.app.report_generator.lecture_report(lecture, lecture.captures[-1].time)
            return (lecture.subject, lecture.day, lecture.start, len(lecture.checkpoints()))

        def complete(subject, day, start, points):
            tab.busy = False
            if dialog:
                dialog.destroy()
            self.app.show_dashboard()
            unit = "checkpoint" if points == 1 else "checkpoints"
            messagebox.showinfo("Report recovered", f"{subject}   /   {day}   /   {start}\n"
                                f"Saved {points} {unit} in Reports. No email was sent.")

        def failed(error):
            tab.busy = False
            if dialog:
                dialog.unlock()
            button.configure(text="Save report")
            if not dialog:
                button.configure(state="normal")
            messagebox.showerror("Recovery failed", error, parent=dialog or self.app)

        # Release cycles from closed Tk dialogs on the UI thread before the
        # allocation-heavy Word export can trigger font finalizers on its worker.
        gc.collect()
        tab.run_job(export, complete, failed)

    def render(self, container):
        rows = self.app.history.find_lectures(show_finish=True)
        page = ctk.CTkFrame(container, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=32, pady=(26,18))
        header = ctk.CTkFrame(page, fg_color="transparent")
        header.pack(fill="x", pady=(0,22))
        left = ctk.CTkFrame(header, fg_color="transparent")
        left.pack(side="left")
        ctk.CTkLabel(left, text=datetime.now().strftime("%A, %d %B %Y"), font=font(14),
                     height=22,text_color=MUTED).pack(anchor="w")
        heading(left,"Lectures").pack(anchor="w")
        ctk.CTkButton(header,text="+   New lecture",height=45,width=155,font=font(15,True),
                      command=self.app.show_live_capture).pack(side="right")
        from tabs.experiment_panel import ExperimentPanel
        quiet(header, "Research", lambda: ExperimentPanel(self.app), height=45, width=112).pack(side="right", padx=6)
        if rows:
            quiet(header,"Analysis",lambda: inspect(None, "All"),height=45,width=145).pack(side="right",padx=10)
        count = self.app.history.unfinished_count()
        if count:
            row = ctk.CTkFrame(page, fg_color="#FFE8C4", corner_radius=14)
            row.pack(fill="x", pady=(0, 14))
            title = f"{count} interrupted lecture" + ("s" if count != 1 else "")
            ctk.CTkLabel(row, text=title, font=font(15, True), text_color=RUST).pack(side="left", padx=16)
            ctk.CTkButton(row, text="Review drafts", width=145, height=40,
                          command=self.open_drafts).pack(side="right", padx=8, pady=7)
        if not rows:
            self.first_lecture(page, len(self.app.face_recognition.get_all_students()))
            return
        tools = ctk.CTkFrame(page, fg_color="transparent")
        tools.pack(fill="x", pady=(0, 4))
        search = ctk.CTkEntry(tools, placeholder_text="Subject, term, date, time or #ref", height=40)
        search.pack(side="left", fill="x", expand=True, padx=(0, 16))
        selection = ctk.CTkOptionMenu(tools, values=["All lectures", "Needs review", "Review",
                                                    "Not detected", "All present", "Saved place"],
                                      height=40, width=158, font=font(14, True))
        selection.pack(side="right")
        selection.set("All lectures")
        clear = quiet(tools, "Reset", lambda: reset(), height=40, width=80)
        clear.pack(side="right", padx=(0, 10))
        ledger = ctk.CTkScrollableFrame(page, fg_color="#FFFEF9", corner_radius=0)
        ledger.pack(fill="both", expand=True)
        pending = None
        cards, dates = [], []
        transient = []
        last = layout = None

        def inspect(key, mode):
            window = self.open_analysis(key, mode)
            def closed(event):
                if event.widget is window and selection.winfo_exists() and selection.get() == "Saved place":
                    refresh(last[2], force=True)
            window.bind("<Destroy>", closed, add="+")

        def refresh(offset=0, records=None, force=False):
            nonlocal pending, last, layout
            if pending:
                search.after_cancel(pending)
                pending = None
            query, status = search.get().strip(), selection.get()
            state = (query.casefold(), status, offset)
            if not force and last == state:
                return
            last = state
            if records is None:
                records = self.app.history.find_lectures(query, offset=offset, status=status, show_finish=True)
            if not records and offset:
                refresh(0, force=True)
                return
            for widget in transient:
                widget.destroy()
            transient.clear()
            days = tuple(record[0] for record in records[:12])
            rearrange = days != layout
            if rearrange:
                for widget in cards + dates:
                    widget.pack_forget()
                layout = days
            ledger._parent_canvas.yview_moveto(0)
            if not records:
                empty = ctk.CTkLabel(ledger, text="No matching lectures. Try Reset to see all lectures.",
                                     font=font(15, True), text_color=MUTED)
                empty.pack(pady=60)
                transient.append(empty)
            previous = None
            group = 0
            for i, (day, start, finish, subject, points, yes, check, unseen, key) in enumerate(records[:12]):
                if rearrange and previous != day:
                    date = datetime.fromisoformat(day)
                    age = (datetime.now().date() - date.date()).days
                    caption = {0:"Today", 1:"Yesterday"}.get(age, date.strftime("%A"))
                    stamp = date.strftime("%d %b" if date.year==datetime.now().year else "%d %b %Y")
                    if group == len(dates):
                        dates.append(ctk.CTkLabel(ledger, text="", font=font(13, True), text_color=MUTED))
                    dates[group].configure(text=f"{caption}   ·   {stamp}")
                    dates[group].pack(anchor="w", padx=9, pady=(15, 3))
                    group += 1
                    previous = day
                span = f"{start} – {finish}" if finish else start
                detail = f"{span}   ·   {points} checkpoint" + ("s" if points != 1 else "")
                detail += f"   ·   #{key[-6:]}"
                mode = status if status in ("Needs review", "Review", "Not detected") else "All"
                action = lambda k=key, m=mode: inspect(k, m)
                if i == len(cards):
                    cards.append(self.item(ledger, subject, detail, action, counts=(yes, check+unseen)))
                else:
                    row = cards[i]
                    row.update_lecture(subject, detail, action, (yes, check+unseen))
                    if rearrange:
                        row.pack(fill="x", pady=2)
            if offset or len(records)>12:
                pager = ctk.CTkFrame(ledger, fg_color="transparent")
                transient.append(pager)
                pager.pack(fill="x", pady=12)
                if offset:
                    quiet(pager, "Newer lectures", lambda:refresh(offset-12), height=38).pack(side="left")
                if len(records)>12:
                    quiet(pager, "Older lectures", lambda:refresh(offset+12), height=38).pack(side="right")

        def changed(event):
            nonlocal pending
            if pending:
                search.after_cancel(pending)
            pending = search.after(140, refresh)

        def reset():
            search.delete(0, "end")
            selection.set("All lectures")
            refresh()

        search.bind("<KeyRelease>", changed)
        selection.configure(command=lambda value: refresh())
        refresh(records=rows)

    def open_drafts(self):
        from tabs.draft_review import DraftReview
        DraftReview(self)

    def open_analysis(self, key=None, status='All'):
        return Insights(self.app, key, status)

    def item(self, parent, title, detail, command, glyph=None, counts=None):
        bg = "white" if counts else "#F2F3EB"
        row = ctk.CTkFrame(parent, fg_color=bg, corner_radius=16, cursor="hand2")
        row.pack(fill="x", pady=2 if counts else 5)
        row.columnconfigure(1, weight=1)
        icon = ctk.CTkLabel(row, text=glyph or "", width=42, height=42, corner_radius=14,
                            text_color=ACCENT, fg_color=WASH if counts else "white",
                            font=font(19, family="Segoe MDL2 Assets") if glyph else font(15, True))
        icon.grid(row=0, column=0, rowspan=2, padx=(10, 14), pady=10)
        name = ctk.CTkLabel(row, text=title, font=font(16, True), height=23, anchor="w", justify="left",
                            wraplength=245 if counts else 400)
        name.grid(row=0, column=1, sticky="sw", pady=(9,0))
        times = ctk.CTkLabel(row, text=detail, text_color=MUTED, font=font(13), height=21, anchor="w",
                             justify="left", wraplength=305 if counts else 400)
        times.grid(row=1, column=1, sticky="nw", pady=(0,9))
        row.action = command
        if counts:
            total = ctk.CTkLabel(row, text="", font=font(14))
            total.grid(row=0, column=2, rowspan=2, padx=12)
            badge = ctk.CTkLabel(row, text="", font=font(13, True), width=105, height=29, corner_radius=14)
            badge.grid(row=0, column=3, rowspan=2)

            def update(title, detail, command, counts):
                row.action = command
                present, unresolved = counts
                words = title.split()
                initials = title[:2] if len(words) < 2 else "".join(w[0] for w in words[:2])
                for widget, text in ((icon, initials.upper()), (name, title), (times, detail),
                                     (total, f"{present} / {present+unresolved} present")):
                    if widget.cget("text") != text:
                        widget.configure(text=text)
                label = f"{unresolved} to review" if unresolved else "All present"
                if badge.cget("text") != label:
                    badge.configure(text=label, text_color=RUST if unresolved else "#207354",
                                    fg_color="#FFF3DE" if unresolved else "#E5F6EE")
            row.update_lecture = update
            update(title, detail, command, counts)
        ctk.CTkLabel(row, text="\ue76c", font=font(12, family="Segoe MDL2 Assets"),
                     text_color=MUTED).grid(row=0, column=4, rowspan=2, padx=16)
        row._canvas.configure(takefocus=1)
        row._canvas.bind("<Return>", lambda e:row.action())
        row._canvas.bind("<FocusIn>", lambda e:row.configure(fg_color=WASH))
        row._canvas.bind("<FocusOut>", lambda e:row.configure(fg_color=bg))
        for widget in [row, *row.winfo_children()]:
            widget.configure(cursor="hand2")
            widget.bind("<Enter>", lambda e:row.configure(fg_color="#E6EEE2"))
            widget.bind("<Leave>", lambda e:row.configure(fg_color=bg))
            widget.bind("<Button-1>", lambda e:row.action())

        return row

    def first_lecture(self, page, enrolled):
        pane = ctk.CTkFrame(page, fg_color="transparent", width=555, height=390)
        pane.pack(expand=True)
        pane.pack_propagate(False)
        import tkinter as tk
        s = pane._get_widget_scaling()
        art = tk.Canvas(pane, width=round(116*s), height=round(84*s), bg="#FFFEF9", highlightthickness=0)
        art.pack()
        art.create_oval(9, 10, 105, 78, fill="#FBEBCF", outline="")
        art.create_polygon(26,16, 28,9, 35,8, 75,8, 82,10, 82,17, 82,65, 79,72, 72,72,
                           34,72, 26,71, 26,65, smooth=True, fill="#E3F1E5", outline=ACCENT, width=2*s)
        for y in (24,39,54):
            art.create_line(22,y,32,y,width=3*s,capstyle="round",fill=ACCENT)
            art.create_line(44,y,67,y,width=3*s,capstyle="round",fill="#83AF98")
        art.create_oval(61,41,99,79,fill=ACCENT,outline="white",width=3*s)
        art.create_line(72,60,78,66,89,54,width=3*s,fill="white",capstyle="round",joinstyle="round")
        art.scale("all",0,0,s,s)
        ctk.CTkLabel(pane, text="Set up your first lecture", font=font(22, True)).pack(pady=(8,14))
        for title, detail, cmd, glyph in [
            ("Subjects and cameras", "Check the subject list and camera sources for this room.",
             self.app.show_settings, "\ue713"),
            ("Enroll students", f"{enrolled} enrolled so far" if enrolled else "Import a class list or add students individually.",
             self.app.show_enrollment, "\ue8fa"),
            ("Preview the classroom", "Choose a roster and check the view before taking attendance.",
             self.app.show_live_capture, "\ue714")]:
            self.item(pane, title, detail, cmd, glyph)
