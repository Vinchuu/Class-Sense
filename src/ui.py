"""Common typography, navigation and controls for the Windows desktop."""
from tkinter import ttk
import customtkinter as ctk

PAPER = "#F1F3F7"
INK = "#20232C"
MUTED = "#646D7E"
LINE = "#E6E9F0"
BLUE = "#335EDC"
HOVER = "#254EC6"
WASH = "#E8EEFF"
RUST = "#A55B11"
SURFACE = "#FFFFFF"
SOFT = "#F5F6F9"
CAMERA = "#20232B"


def font(size=14, bold=False, family="Segoe UI"):
    return ctk.CTkFont(family=family, size=size, weight="bold" if bold else "normal")


def heading(parent, text, **kw):
    return ctk.CTkLabel(parent, text=text, font=font(26,True), text_color=INK,
                        anchor="w", **kw)


def quiet(parent, text, command, **kw):
    return ctk.CTkButton(parent, text=text, command=command, fg_color=SOFT, text_color=INK,
                         hover_color="#E7EAF2", border_width=0,
                         font=font(14,True), **kw)


def line(parent, color=LINE):
    ctk.CTkFrame(parent, height=2, corner_radius=0, fg_color=color).pack(fill="x")


def setup(root):
    theme = ctk.ThemeManager.theme
    root.configure(fg_color=PAPER)
    theme["CTkFrame"].update(corner_radius=16,fg_color=SURFACE,top_fg_color=SOFT)
    theme["CTkFont"].update(family="Segoe UI", size=14)
    theme["CTkLabel"].update(text_color=INK)
    theme["CTkButton"].update(fg_color=BLUE, hover_color=HOVER, text_color="white", corner_radius=13)
    theme["CTkOptionMenu"].update(fg_color=SOFT, button_color=SOFT, button_hover_color=WASH, corner_radius=12,
                                 text_color=INK)
    theme["CTkSegmentedButton"].update(fg_color="#EFF1F5", selected_color="white",corner_radius=12,
        border_width=3,selected_hover_color="#FBFBFF", unselected_color="#EFF1F5", unselected_hover_color="#E5E9F2", text_color=INK)
    for kind in ("CTkEntry","CTkTextbox"):
        theme[kind].update(fg_color=SOFT,border_color="#E1E5EC",border_width=1,text_color=INK,corner_radius=11)
    theme["CTkCheckBox"].update(fg_color=BLUE,hover_color=HOVER,border_color=MUTED)
    theme["CTkSwitch"].update(progress_color=BLUE)
    theme["CTkProgressBar"].update(progress_color=BLUE)
    theme["CTkToplevel"].update(fg_color=PAPER)
    theme["CTkScrollbar"].update(button_color="#DEE2EA", button_hover_color="#B3BAC8")
    style = ttk.Style(root)
    style.theme_use("clam")
    s = ctk.ScalingTracker.get_widget_scaling(root)
    style.layout("Treeview", [("Treeview.treearea", {"sticky":"nswe"})])
    style.configure("Treeview", font=("Segoe UI",-round(14*s)), rowheight=round(38*s),
                    background="white", fieldbackground="white", foreground=INK, borderwidth=0)
    style.configure("Treeview.Heading", font=("Segoe UI Semibold",-round(13*s)),
                    foreground=MUTED,background="#F5F6F9",borderwidth=0,relief="flat",padding=(6,8))
    style.map("Treeview",background=[("selected",WASH)],foreground=[("selected",INK)])
    style.map("Treeview.Heading",background=[("active","#E5E9F2")])




def sidebar(app):
    rail = ctk.CTkFrame(app, width=196, corner_radius=0, fg_color="transparent")
    rail.grid(row=0, column=0, sticky="nsew")
    rail.grid_propagate(False)
    rail.columnconfigure(0,weight=1)
    rail.rowconfigure(8,weight=1)
    app.sidebar_frame = rail
    brand = ctk.CTkFrame(rail,fg_color="transparent")
    brand.grid(row=0,column=0,sticky="ew",padx=19,pady=(21,21))
    logo = ctk.CTkFrame(brand, width=32, height=32,corner_radius=11, fg_color=BLUE)
    logo.pack(side="left",padx=(0,9))
    ctk.CTkLabel(logo,text="\ue73e",font=font(19,family="Segoe MDL2 Assets"),
                 text_color="white",height=20).place(relx=.5,rely=.5,anchor="center")
    ctk.CTkLabel(brand,text="ClassSense",font=font(20,True),text_color=INK).pack(side="left")
    for row,group in [(3,"People"),(6,"Records")]:
        ctk.CTkLabel(rail,text=group,font=font(12,True),text_color=MUTED,
                     anchor="w",height=22).grid(row=row,column=0,sticky="ew",padx=23,pady=(18,3))
    items = [
        (1,"dashboard","Lectures","\ue787",app.show_dashboard),
        (2,"live_capture","Live capture","\ue714",app.show_live_capture),
        (4,"students","Students","\ue716",app.show_student_database),
        (5,"enrollment","Enrollment","\ue8fa",app.show_enrollment),
        (7,"reports","Reports","\ue8a5",app.show_reports),
        (9,"cleanup","Retention","\ue823",app.show_cleanup),
        (10,"settings","Settings","\ue713",app.show_settings)]
    app.board_button = quiet(rail,"Full screen",app.toggle_board,height=44)
    app.board_button.grid(row=8,column=0,sticky="sew",padx=12,pady=5)
    app.nav_buttons = {}
    for row,key,caption,glyph,cmd in items:
        button = ctk.CTkFrame(rail,height=42,fg_color=PAPER,corner_radius=12,cursor="hand2")
        button.grid(row=row,column=0,sticky="ew",padx=11,pady=(1,19 if row==10 else 1))
        button.grid_propagate(False)
        button.rowconfigure(0,weight=1)
        icon = ctk.CTkLabel(button,text=glyph,font=font(17,family="Segoe MDL2 Assets"),width=22,cursor="hand2")
        icon.grid(row=0,column=0,padx=(10,9))
        label=ctk.CTkLabel(button,text=caption,font=font(15,family="Segoe UI Semibold"),cursor="hand2")
        label.grid(row=0,column=1,sticky="w")
        app.nav_buttons[key]=(button,icon,label)
        for child in (button,icon,label):
            child.bind("<Button-1>",lambda e,go=cmd:go())
            child.bind("<Enter>",lambda e,k=key:nav_state(app,k))
            child.bind("<Leave>",lambda e:nav_state(app))
        app.bind(f"<Alt-Key-{len(app.nav_buttons)}>",lambda e,go=cmd:go())


def nav_state(app,hover=None):
    for key,(button,icon,label) in app.nav_buttons.items():
        active = app.current_page==key
        bg = "#DFE7FF" if active else "#E6E9F0" if key==hover else PAPER
        if button.cget("fg_color") != bg:
            button.configure(fg_color=bg)
        icon.configure(text_color=BLUE if active else "#6F7788")
        label.configure(text_color="#244EC9" if active else "#3B4252")
