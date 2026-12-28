import gc
from datetime import datetime
from ui import keyboard_target, font, heading, line, quiet, ACCENT, INK, RUST, WASH, LINE, MUTED
import customtkinter as ctk
from ui import OptionMenu
from tkinter import messagebox
from tabs.insights import Insights


class DashboardTab:
    def __init__(self, app):
        self.app = app
        self.search = None
        app.bind("<Control-f>", self.find, add="+")

    def find(self, event):
        if self.search and self.search.winfo_exists() and self.search.winfo_ismapped() and not self.app.grab_current():
            self.search.focus_set()
            self.search.select_range(0, "end")
            return "break"

    def recover(self, key, button, dialog=None, expected_views=None):
        tab = self.app.live_capture_tab
        if tab.busy or tab.lecture:
            return
        button.configure(text="Saving...", state="disabled")
        tab.busy = True

        def export():
            lecture = self.app.history.recover(key, release_images=True, expected_views=expected_views)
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
        def submit_export():
            gc.collect(0)
            tab.run_job(export, complete, failed)
        self.app.after_idle(submit_export)

    def render(self, container):
        self.search = None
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
            analysis = quiet(header, "Analysis", lambda: enter(None), height=45, width=145)
            analysis.pack(side="right", padx=10)
        for button in header.winfo_children():
            if isinstance(button, ctk.CTkButton):
                keyboard_target(button)
        count = self.app.history.unfinished_count()
        if count:
            row = ctk.CTkFrame(page, fg_color="#FFE8C4", corner_radius=14)
            row.pack(fill="x", pady=(0, 14))
            title = f"{count} interrupted lecture" + ("s" if count != 1 else "")
            ctk.CTkLabel(row, text=title, font=font(15, True), text_color=RUST).pack(side="left", padx=16)
            drafts = ctk.CTkButton(row, text="Review drafts", width=145, height=44,
                          command=self.open_drafts)
            keyboard_target(drafts).pack(side="right", padx=8, pady=7)
        if not rows:
            self.first_lecture(page, len(self.app.face_recognition.get_all_students()))
            return
        tools = ctk.CTkFrame(page, fg_color="transparent")
        tools.pack(fill="x", pady=(0, 4))
        self.search = search = ctk.CTkEntry(tools, placeholder_text="Subject, term, date, time or #ref", height=44)
        search.pack(side="left", fill="x", expand=True, padx=(0, 16))
        selection = OptionMenu(tools, values=["All lectures", "Needs review", "Review",
                                                    "Not detected", "All present", "Saved place"],
                                      height=44, width=158, font=font(14, True))
        selection.pack(side="right")
        selection.set("All lectures")
        clear = quiet(tools, "Reset", lambda: reset(), height=44, width=80)
        keyboard_target(clear).pack(side="right", padx=(0, 10))
        ledger = ctk.CTkScrollableFrame(page, fg_color="#FFFEF9", corner_radius=0)
        ledger.pack(fill="both", expand=True)
        pending = None
        cards, dates = [], []
        transient = []
        last = layout = None
        shown = 0
        older = False

        def current():
            return last[:2] == (search.get().strip().casefold(), selection.get())

        def activate(key, mode):
            # A click may land on an old card during the short search delay.
            if not current():
                refresh()
                return
            inspect(key, mode)

        def inspect(key, mode):
            window = self.open_analysis(key, mode)
            def closed(event):
                if event.widget is window and selection.winfo_exists() and selection.get() == "Saved place":
                    refresh(last[2], force=True)
            window.bind("<Destroy>", closed, add="+")

        def refresh(offset=0, records=None, force=False):
            nonlocal pending, last, layout, shown, older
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
            shown, older = min(12, len(records)), len(records) > 12
            analysis.configure(state="normal" if shown else "disabled")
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
                span = f"{start} – {finish}" if finish and finish != start else start
                detail = f"{span}   ·   {points} checkpoint" + ("s" if points != 1 else "")
                detail += f"   ·   #{key[-6:]}"
                mode = status if status in ("Needs review", "Review", "Not detected") else "All"
                action = lambda k=key, m=mode: activate(k, m)
                if i == len(cards):
                    card = self.item(ledger, subject, detail, action, counts=(yes, check+unseen))
                    cards.append(card)
                    card._canvas.bind("<Control-Next>", lambda e: turn(12))
                    card._canvas.bind("<Control-Prior>", lambda e: turn(-12))
                    card._canvas.bind("<Down>", lambda e, n=i: focus_card(n+1))
                    card._canvas.bind("<Up>", lambda e, n=i: focus_card(n-1))
                    card._canvas.bind("<FocusIn>", lambda e, w=card: reveal(w), add="+")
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
                    keyboard_target(quiet(pager, "Newer lectures", lambda: turn(-12), height=44)).pack(side="left")
                if len(records)>12:
                    keyboard_target(quiet(pager, "Older lectures", lambda: turn(12), height=44)).pack(side="right")

        def reveal(card):
            canvas = ledger._parent_canvas
            top = card.winfo_rooty() - canvas.winfo_rooty()
            bottom = top + card.winfo_height()
            if top < 0 or bottom > canvas.winfo_height():
                canvas.yview_moveto(card.winfo_y() / max(1, ledger.winfo_height()))

        def focus_card(index):
            if not current():
                refresh()
                index = 0
            if index < 0:
                search.focus_set()
            elif index < shown:
                ledger.update_idletasks()
                cards[index]._canvas.focus_set()
            return "break"

        def turn(delta):
            if not current():
                refresh()
            elif (delta > 0 and older) or (delta < 0 and last[2]):
                refresh(last[2]+delta)
                focus_card(0)
            return "break"

        def enter(event):
            if not current():
                refresh()
            if event is None and not last[0] and last[1] == "All lectures" and not last[2]:
                inspect(None, "All")
            elif shown == 1 and not last[2] and not older:
                cards[0].action()
            elif shown:
                focus_card(0)
            return "break"

        def cycle(delta):
            values = selection.cget("values")
            selection.set(values[(values.index(selection.get())+delta) % len(values)])
            refresh()
            return "break"

        def changed(event=None):
            nonlocal pending
            if pending:
                search.after_cancel(pending)
                pending = None
            if not current():
                pending = search.after(140, refresh)

        def cancel_timer(event):
            if pending:
                search.after_cancel(pending)

        def reset():
            search.delete(0, "end")
            selection.set("All lectures")
            refresh()

        search.bind("<KeyRelease>", changed)
        search.bind("<Destroy>", cancel_timer)
        search.bind("<Down>", lambda event: focus_card(0))
        search.bind("<Return>", enter)
        search.bind("<Control-Next>", lambda event: turn(12))
        search.bind("<Control-Prior>", lambda event: turn(-12))
        search.bind("<Alt-Down>", lambda event: cycle(1))
        search.bind("<Alt-Up>", lambda event: cycle(-1))
        for action in ("<<Paste>>", "<<Cut>>"):
            search.bind(action, lambda event: search.after_idle(changed))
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
        row._canvas.bind("<space>", lambda e:row.action())
        row._canvas.bind("<FocusIn>", lambda e:row.configure(fg_color=WASH))
        row._canvas.bind("<FocusOut>", lambda e:row.configure(fg_color=bg))
        def leave(event):
            def reset():
                if row.winfo_exists():
                    x, y = row.winfo_pointerxy()
                    if not (0 <= x-row.winfo_rootx() < row.winfo_width()
                            and 0 <= y-row.winfo_rooty() < row.winfo_height()):
                        row.configure(fg_color=bg)
            row.after_idle(reset)

        for widget in [row, *row.winfo_children()]:
            widget.configure(cursor="hand2")
            widget.bind("<Enter>", lambda e:row.configure(fg_color="#E6EEE2"))
            widget.bind("<Leave>", leave)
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
