"""Run independently of the classroom window and face models."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from core.offline_restore import recover,target_for
from core.register_backup import snapshots
from core.terms import Terms
from ui import setup,heading,MUTED


def main(root):
    ctk.set_appearance_mode("Light")
    app = ctk.CTk()
    app.title("ClassSense recovery")
    setup(app)
    app.geometry("570x405")
    body = ctk.CTkFrame(app,fg_color="white")
    body.pack(fill="both",expand=True,padx=14,pady=14)
    heading(body,"Recover a register").pack(anchor="w",padx=25,pady=18)
    ctk.CTkLabel(body,text="Close ClassSense first. Use this only when the app cannot open. The selected backup replaces this register. A copy of the old database stays in its folder.",
                 wraplength=465,text_color=MUTED,justify="left").pack(anchor="w",padx=25)
    def reload(name):
        options = [p.name for p in snapshots(target_for(root,name))]
        files.configure(values=options or ["No backups available"])
        files.set(options[0] if options else "No backups available")
        button.configure(state="normal" if options else "disabled")
    def restore():
        name = term.get()
        if not messagebox.askyesno("Confirm restore",f"Replace {name} with {files.get()}?",default="no"):
            return
        try:
            backup = target_for(root,name).path.parent/"register_backups"/files.get()
            with_worker(backup,name)
        except Exception as exc:
            messagebox.showerror("Recovery stopped",str(exc))

    def with_worker(backup,name):
        worker = ThreadPoolExecutor(max_workers=1)
        task = worker.submit(recover,root,name,backup)
        worker.shutdown(wait=False)
        app.protocol("WM_DELETE_WINDOW",lambda: None)
        for control in (term,files,button):
            control.configure(state="disabled")
        button.configure(text="Checking and restoring…")
        finish(task)

    def finish(task):
        if not task.done():
            app.after(100,finish,task)
            return
        app.protocol("WM_DELETE_WINDOW",app.destroy)
        for control in (term,files,button):
            control.configure(state="normal")
        button.configure(text="Validate and restore")
        try:
            saved = task.result()
        except Exception as exc:
            messagebox.showerror("Recovery stopped",str(exc))
            return
        messagebox.showinfo("Recovery complete","Reopen ClassSense and review saved rosters."+
                            (f"\nPrevious database saved at {saved}" if saved else ""))
        app.destroy()
    term = ctk.CTkOptionMenu(body,values=Terms(root).names(recovery=True),command=reload,height=42)
    term.pack(fill="x",padx=25,pady=(18,10))
    files = ctk.CTkOptionMenu(body,height=42)
    files.pack(fill="x",padx=25)
    button = ctk.CTkButton(body,text="Validate and restore",command=restore,height=42)
    button.pack(anchor="e",padx=25,pady=20)
    reload(term.get())
    app.mainloop()


if __name__=="__main__":
    main(ROOT/"data")
