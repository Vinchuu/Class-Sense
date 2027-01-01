"""Small read-only plots for labelled trials and lecture history."""
import customtkinter as ctk
from core.attendance import Policy, cautious_cutoff
from ui import ACCENT, RUST, MUTED, font, quiet


def meter(parent, title, color):
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=4)
    ctk.CTkLabel(row, text=title, width=145, anchor="w").pack(side="left")
    value = ctk.CTkLabel(row, text="", width=150, anchor="e")
    value.pack(side="right")
    bar = ctk.CTkProgressBar(row, progress_color=color, height=10, width=100)
    bar.pack(side="left", fill="x", expand=True, padx=10)
    def set_value(amount, label):
        bar.set(amount)
        value.configure(text=label)
    return set_value


class Calibration(ctk.CTkToplevel):
    def __init__(self, parent, entries, curve, suggested, evaluation=None, reliability=None, comparison=None):
        super().__init__(parent)
        self.title("ClassSense   /   Threshold trials")
        self.geometry("650x575" if comparison else "620x500" if reliability else "620x430")
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda event: self.destroy())
        panel = ctk.CTkFrame(self, corner_radius=18, fg_color="#FFFEF9")
        panel.pack(fill="both", expand=True, padx=18, pady=18)
        body = ctk.CTkFrame(panel, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=22, pady=16)
        title = ctk.CTkLabel(body, text="", font=font(21, True))
        title.pack(anchor="w")
        ctk.CTkLabel(body, text=f"Current entry  {entries['match'].get()}     /     Lowest balanced error  {suggested:.2f}",
                     text_color=MUTED).pack(anchor="w")
        if evaluation:
            t, fp, negatives, fn, positives = evaluation
            ctk.CTkLabel(body, text=f"Held out at {t:.2f}   ·   False matches {fp}/{negatives}   ·   "
                         f"Misses {fn}/{positives}", text_color=ACCENT).pack(anchor="w")
        if reliability:
            _, fitted, constant, n = reliability
            ctk.CTkLabel(body, text=f"Held-out Brier error on {n:,} pairs (lower is better)\n"
                         f"Calibrated {fitted:.3f}   ·   Constant {constant:.3f}   ·   Trial pairs only",
                         justify="left", text_color=MUTED).pack(anchor="w")
        if comparison:
            base, candidate = comparison
            t, fp, neg, fn, pos = candidate
            line = ctk.CTkFrame(body, fg_color="transparent")
            line.pack(fill="x", pady=3)
            ctk.CTkLabel(line, justify="left", text=(
                f"Held out at {base[0]:.3f} → {t:.3f}   ·   False {base[1]} → {fp}   ·   Misses {base[3]} → {fn}\n"
                f"Candidate pairs   TP {pos-fn}    FP {fp}    TN {neg-fp}    FN {fn}")).pack(side="left")
            if fp < base[1] and fn <= base[3]:
                quiet(line, "Preview candidate", lambda value=t: show(value*100), height=36).pack(side="right")
        self.slider = ctk.CTkSlider(body, from_=1, to=99, number_of_steps=98)
        self.slider.pack(fill="x", pady=16)
        false = meter(body, "False matches", RUST)
        missed = meter(body, "Missed matches", ACCENT)
        hint = ctk.CTkLabel(body, text="", wraplength=485, justify="left", anchor="w")
        hint.pack(fill="x", pady=10)
        self.apply_button = ctk.CTkButton(body, text="Use in settings", height=40)
        from ui import keyboard_target
        keyboard_target(self.apply_button).pack(side="right")
        quiet(body, "Reset to estimate", lambda: show(suggested*100), height=40).pack(side="left")
        def cautious():
            try:
                value = cautious_cutoff(curve, float(entries["review"].get()), float(entries["strong"].get()))
            except ValueError:
                hint.configure(text="Check the Review and Strong bounds. No tested cutoff fits.", text_color=RUST)
                return
            show(value*100)
        quiet(body, "Fewest false matches", cautious, height=40).pack(side="left", padx=8)
        def show(value):
            index = round(value)
            self.slider.set(index)
            t, fp, negatives, fn, positives = curve[index-1]
            title.configure(text=f"Match threshold   {t:.2f}")
            for update, count, total in ((false, fp, negatives), (missed, fn, positives)):
                update(count/total, f"{count} / {total}   ({count/total:.1%})")
            try:
                Policy(**{k: t if k == "match" else float(e.get()) for k, e in entries.items()})
            except ValueError:
                hint.configure(text="Choose a value between Review and Strong. Check the margin too.", text_color=RUST)
                self.apply_button.configure(state="disabled")
            else:
                hint.configure(text="These rates use the calibration file. Evaluate on separate trials before deployment. Save Settings to make changes permanent.", text_color=MUTED)
                self.apply_button.configure(state="normal")
        def apply():
            entry = entries["match"]
            entry.delete(0, "end")
            entry.insert(0, f"{self.slider.get()/100:.2f}")
            self.destroy()
        self.apply_button.configure(command=apply)
        self.slider.configure(command=show)
        show(suggested*100)
        self.bind("<Escape>", lambda event: self.destroy())
