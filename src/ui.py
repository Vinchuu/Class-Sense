"""Common typography, navigation and controls for the Windows desktop."""
from tkinter import ttk, Frame, Misc
import customtkinter as ctk

PAPER = "#EDEBE3"
INK = "#1C302A"
MUTED = "#596B63"
LINE = "#DBDED4"
ACCENT = "#12634F"
HOVER = "#0B4C3D"
WASH = "#DCEFE4"
RUST = "#92510D"
SURFACE = "#FFFEF9"
SOFT = "#F1F3EB"
CAMERA = "#162C27"
RAIL = "#163B32"
GOLD = "#F8C487"
RAIL_HOVER = "#285046"


def font(size=14, bold=False, family="Segoe UI"):
    return ctk.CTkFont(family=family, size=size, weight="bold" if bold else "normal")


def heading(parent, text, **kw):
    return ctk.CTkLabel(parent, text=text, font=font(26,True), text_color=INK,
                        anchor="w", **kw)


def quiet(parent, text, command, **kw):
    return keyboard_target(ctk.CTkButton(parent, text=text, command=command, fg_color=SOFT, text_color=INK,
                         hover_color="#E1E9DD", border_width=0,
                         font=font(14,True), **kw))


def line(parent, color=LINE):
    ctk.CTkFrame(parent, height=2, corner_radius=0, fg_color=color).pack(fill="x")


class OptionMenu(ctk.CTkOptionMenu):
    """Keep CTk selection and keyboard behavior, with a DPI-sized vector arrow."""

    def destroy(self):
        # CTk 5.2 leaves the native menu registered for future DPI changes.
        menu = self._dropdown_menu
        ctk.ScalingTracker.remove_widget(menu._set_scaling, menu)
        super().destroy()

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        canvas = self._canvas
        canvas.itemconfigure("dropdown_arrow", state="hidden")
        scale = self._get_widget_scaling()
        x = (self._current_width - self._current_height / 2) * scale
        y = self._current_height * scale / 2
        radius = max(3, round(min(5, self._current_height / 6) * scale))
        color = self._text_color_disabled if self._state == "disabled" else self._text_color
        canvas.delete("classsense_arrow")
        canvas.create_line(x-radius, y-radius/2, x, y+radius/2, x+radius, y-radius/2,
                           width=max(2, round(1.8*scale)), capstyle="round", joinstyle="round",
                           fill=self._apply_appearance_mode(color), tags="classsense_arrow")


def ask_text(title, prompt, *, parent, initialvalue=""):
    """Modal single-line input. Restore a nested dialog's grab on return."""
    previous = parent.grab_current()
    window = ctk.CTkToplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(parent)
    window.resizable(False, False)
    ctk.CTkLabel(window, text=prompt, anchor="w", wraplength=350,
                 font=font(16, True)).pack(fill="x", padx=22, pady=(20, 10))
    entry = ctk.CTkEntry(window, width=350, height=44)
    entry.pack(padx=22)
    entry.insert(0, initialvalue)
    entry.select_range(0, "end")
    result = None

    def accept(event=None):
        nonlocal result
        result = entry.get()
        window.destroy()

    actions = ctk.CTkFrame(window, fg_color="transparent")
    actions.pack(fill="x", padx=22, pady=18)
    keyboard_target(ctk.CTkButton(actions, text="Continue", height=44,
                                  command=accept)).pack(side="right")
    quiet(actions, "Cancel", window.destroy, height=44).pack(side="left")
    window.bind("<Escape>", lambda event: window.destroy())
    entry.bind("<Return>", accept)
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width()-window.winfo_reqwidth())//2
    y = parent.winfo_rooty() + (parent.winfo_height()-window.winfo_reqheight())//2
    window.geometry(f"+{max(0,x)}+{max(0,y)}")
    window.deiconify()
    window.grab_set()
    window.after(100, entry.focus_set)
    try:
        parent.wait_window(window)
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
    return result


def set_windows_icon(root):
    from pathlib import Path
    import sys
    if sys.platform != "win32":
        return
    path = str(Path(__file__).resolve().parents[1] / "assets" / "ClassSense.ico")
    from tkinter import TclError
    try:
        root.wm_iconbitmap(default=path)
    except TclError:
        # A missing cosmetic resource must not prevent register recovery.
        return

    def set_child(event):
        if isinstance(event.widget, ctk.CTkToplevel):
            event.widget.wm_iconbitmap(path)

    root.bind_class("Toplevel", "<Map>", set_child, add="+")


def setup(root):
    set_windows_icon(root)
    theme = ctk.ThemeManager.theme
    root.configure(fg_color=PAPER)
    theme["CTkFrame"].update(corner_radius=16,fg_color=SURFACE,top_fg_color=SOFT)
    theme["CTkFont"].update(family="Segoe UI", size=14)
    theme["CTkLabel"].update(text_color=INK)
    theme["CTkButton"].update(fg_color=ACCENT, hover_color=HOVER, text_color="white", text_color_disabled="#69776E", corner_radius=13)
    theme["CTkOptionMenu"].update(fg_color=SOFT, button_color=SOFT, button_hover_color=WASH, corner_radius=12,
                                 text_color=INK)
    theme["CTkSegmentedButton"].update(fg_color="#EDEFE6", selected_color="white",corner_radius=12,
        border_width=3,selected_hover_color="#FFFAEF", unselected_color="#EDEFE6", unselected_hover_color="#DAE5D8", text_color=INK)
    for kind in ("CTkEntry","CTkTextbox"):
        theme[kind].update(fg_color=SOFT,border_color="#D7DECF",border_width=1,text_color=INK,corner_radius=11)
    theme["CTkCheckBox"].update(fg_color=ACCENT,hover_color=HOVER,border_color=MUTED)
    theme["CTkSwitch"].update(progress_color=ACCENT,button_hover_color=WASH)
    theme["CTkRadioButton"].update(fg_color=ACCENT,hover_color=HOVER)
    theme["CTkSlider"].update(button_color=ACCENT,button_hover_color=HOVER,progress_color=ACCENT)
    theme["DropdownMenu"].update(fg_color=SURFACE,hover_color=WASH,text_color=INK)
    theme["CTkProgressBar"].update(progress_color=ACCENT)
    theme["CTkToplevel"].update(fg_color=PAPER)
    theme["CTkScrollbar"].update(button_color="#D1DACC", button_hover_color="#95AA9C")
    style = ttk.Style(root)
    style.theme_use("clam")
    s = ctk.ScalingTracker.get_widget_scaling(root)
    style.layout("Treeview", [("Treeview.treearea", {"sticky":"nswe"})])
    style.configure("Treeview", font=("Segoe UI",-round(14*s)), rowheight=round(38*s),
                    background=SURFACE, fieldbackground=SURFACE, foreground=INK, borderwidth=0)
    style.configure("Treeview.Heading", font=("Segoe UI Semibold",-round(13*s)),
                    foreground=MUTED,background="#F1F3EB",borderwidth=0,relief="flat",padding=(6,8))
    style.map("Treeview",background=[("selected",WASH)],foreground=[("selected",INK)])
    style.map("Treeview.Heading",background=[("active","#DAE5D8")])




def keyboard_target(widget, command=None, ring=RUST):
    """Give a custom button or navigation row native Tab traversal and a focus ring."""
    width, color = widget.cget("border_width"), widget.cget("border_color")
    Frame.configure(widget, takefocus=1)

    def activate(event):
        if command is not None:
            command()
        elif widget.cget("state") != "disabled":
            widget.invoke()
        return "break"

    # CustomTkinter.bind delegates to child canvases. Keyboard events arrive
    # on the outer Tk frame which owns traversal.
    Misc.bind(widget, "<FocusIn>", lambda e: widget.configure(border_width=3, border_color=ring))
    Misc.bind(widget, "<FocusOut>", lambda e: widget.configure(border_width=width, border_color=color))
    for key in ("<Return>", "<space>"):
        Misc.bind(widget, key, activate)
    return widget


def sidebar(app):
    rail = ctk.CTkFrame(app, width=188, corner_radius=21, fg_color=RAIL)
    rail.grid(row=0, column=0, sticky="nsew",padx=(12,10),pady=12)
    rail.grid_propagate(False)
    rail.columnconfigure(0,weight=1)
    rail.rowconfigure(8,weight=1)
    app.sidebar_frame = rail
    brand = ctk.CTkFrame(rail,fg_color="transparent")
    brand.grid(row=0,column=0,sticky="ew",padx=15,pady=(20,20))
    logo = ctk.CTkFrame(brand, width=32, height=32,corner_radius=11, fg_color=GOLD)
    logo.pack(side="left",padx=(0,9))
    ctk.CTkLabel(logo,text="\ue73e",font=font(19,family="Segoe MDL2 Assets"),
                 text_color=RAIL,height=20).place(relx=.5,rely=.5,anchor="center")
    ctk.CTkLabel(brand,text="ClassSense",font=font(19,True),text_color=SURFACE).pack(side="left")
    for row,group in [(3,"People"),(6,"Records")]:
        ctk.CTkLabel(rail,text=group.upper(),font=font(11,True),text_color="#AECABC",
                     anchor="w",height=22).grid(row=row,column=0,sticky="ew",padx=23,pady=(18,3))
    items = [
        (1,"dashboard","Lectures","\ue787",app.show_dashboard),
        (2,"live_capture","Live capture","\ue714",app.show_live_capture),
        (4,"students","Students","\ue716",app.show_student_database),
        (5,"enrollment","Enrollment","\ue8fa",app.show_enrollment),
        (7,"reports","Reports","\ue8a5",app.show_reports),
        (9,"cleanup","Retention","\ue823",app.show_cleanup),
        (10,"settings","Settings","\ue713",app.show_settings)]
    app.board_button = ctk.CTkButton(rail,text="Full screen",command=app.toggle_board,height=44,
                                     fg_color=RAIL_HOVER,hover_color="#386357",text_color=SURFACE,font=font(14,True))
    app.board_button.grid(row=8,column=0,sticky="sew",padx=12,pady=5)
    keyboard_target(app.board_button, ring=GOLD)
    app.nav_buttons = {}
    app.nav_hover = None
    app.nav_timer = None
    app.nav_styles = {}
    for row,key,caption,glyph,cmd in items:
        button = ctk.CTkFrame(rail,height=44,fg_color=RAIL,corner_radius=12,cursor="hand2")
        button.grid(row=row,column=0,sticky="ew",padx=11,pady=(1,14 if row==10 else 1))
        button.grid_propagate(False)
        button.rowconfigure(0,weight=1)
        icon = ctk.CTkLabel(button,text=glyph,font=font(17,family="Segoe MDL2 Assets"),width=22,cursor="hand2")
        icon.grid(row=0,column=0,padx=(10,9))
        label=ctk.CTkLabel(button,text=caption,font=font(15,family="Segoe UI Semibold"),cursor="hand2")
        label.grid(row=0,column=1,sticky="w")
        app.nav_buttons[key]=(button,icon,label)
        keyboard_target(button, lambda k=key,go=cmd: app.navigate(k,go), SURFACE)
        for child in (button,icon,label):
            child.bind("<Button-1>",lambda e,k=key,go=cmd:app.navigate(k,go))
            child.bind("<Enter>",lambda e,k=key:hover_nav(app,k))
            child.bind("<Leave>",lambda e:hover_nav(app,None))
        app.bind(f"<Alt-Key-{len(app.nav_buttons)}>",lambda e,k=key,go=cmd:app.navigate(k,go))


def hover_nav(app,key):
    # The cursor crosses child labels inside each button. Paint once per row.
    if app.nav_timer is not None:
        app.after_cancel(app.nav_timer)
        app.nav_timer = None
    if key == app.nav_hover:
        return

    def paint():
        app.nav_timer = None
        app.nav_hover = key
        nav_state(app)
    app.nav_timer = app.after(24,paint)


def nav_state(app,pressed=None):
    for key,(button,icon,label) in app.nav_buttons.items():
        active = (pressed or app.current_page)==key
        bg = GOLD if active else RAIL_HOVER if key==app.nav_hover else RAIL
        if app.nav_styles.get(key)==bg:
            continue
        app.nav_styles[key] = bg
        button.configure(fg_color=bg)
        icon.configure(text_color=RAIL if active else "#B5D1C2")
        label.configure(text_color=RAIL if active else "#F2F6EF")


def maintenance_job(app, task, complete, failed):
    """Keep disk work off Tk. Only poll and deliver results on the event loop."""
    future = app.maintenance.submit(task)

    def poll():
        if not future.done():
            app.after(80, poll)
            return
        try:
            value = future.result()
        except Exception as exc:
            failed(exc)
        else:
            complete(value)

    poll()
