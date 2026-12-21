"""Exercise board controls on an isolated Windows sample window."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys,json
import customtkinter as ctk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import config,ui
from tabs.board_check import BoardCheck

with TemporaryDirectory() as folder:
    config.DATA_DIR=Path(folder)
    ctk.set_appearance_mode("Light")
    app=ctk.CTk()
    ui.setup(app)
    app.update()
    if "--scale" in sys.argv:
        factor=float(sys.argv[sys.argv.index("--scale")+1])/app._get_window_scaling()
        ctk.set_window_scaling(factor)
        ctk.set_widget_scaling(factor)
    check=BoardCheck(app)
    if "--scale" in sys.argv:
        check.geometry("850x530")
    app.update()
    with patch("tabs.board_check.messagebox.showerror") as error:
        check.save()
        assert not error.called,error.call_args
        original=check.saved
        for target in check.targets:
            target.invoke()
        check.touch.set("Mouse only")
        check.glare[1].set("Some")
        check.ratings["Student row"][1].set("Unreadable")
        app.update()
        check.save()
        assert not error.called,error.call_args
        assert original!=check.saved and (original/"board.png").exists()
        result=json.loads((check.saved/"check.json").read_text())
        assert result["review"]==["Student row (last_row)"]
        assert result["targets_activated"]==[1,2,3] and result["touch"]=="Mouse only"
        assert result["ratings"]["Student row"]["desk"]=="Untested"
        notes=(check.saved/"summary.txt").read_text(encoding="utf8")
        assert "Student row (last_row)" in notes and "Physical touch remains unverified" in notes
        app.update()
        for control in [*check.targets,check.touch,*check.open_btn.master.winfo_children(),*check.glare]:
            assert control.winfo_ismapped() and control.winfo_width()+2>=control.winfo_reqwidth(),control
            assert control.winfo_height()+2>=control.winfo_reqheight(),control
        print("Board check passed",result["display"],result["image_pixels"])
        if "--preview" in sys.argv:
            import shutil
            Path("previews").mkdir(exist_ok=True)
            shutil.copyfile(original/"board.png","previews/board.png")
    app.destroy()
