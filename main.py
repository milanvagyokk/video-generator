#!/usr/bin/env python3
"""
main.py - graphical launcher for everything in ./generators/

Run:   py main.py

Every .py file in ./generators/ (not starting with "_") is a generator.
A generator only needs three things:

    NAME = "My Generator"
    SETTINGS = { "key": {"label": "...", "type": "str", "default": "..."}, ... }
    def run(settings): ...

Setting types : str, path, color, int, float, bool, choice (with "choices": [...])
Optional keys : "help", "group", "min", "max", "step",
                and for paths: "mode" ("open" | "save" | "folder"), "filetypes"

Your changes are saved automatically to settings.json.
"""
import contextlib
import importlib.util
import json
import os
import queue
import re
import subprocess
import sys
import threading
import traceback
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import colorchooser, filedialog, messagebox, ttk
except ImportError:
    print("tkinter is missing. On Windows, re-run the Python installer and tick "
          "'tcl/tk and IDLE'. On Linux: sudo apt install python3-tk")
    sys.exit(1)

BASE = Path(__file__).resolve().parent
GEN_DIR = BASE / "generators"
SETTINGS_FILE = BASE / "settings.json"
os.chdir(BASE)  # relative paths in settings are relative to main.py

# ----------------------------------------------------------------- colors ---
BG = "#1e1f22"
PANEL = "#2b2d31"
FIELD = "#383a40"
FG = "#e6e6e6"
MUTED = "#9aa0a6"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2f6fdb"
ERR_BG = "#5a2a2a"
OK = "#4ade80"
ERR = "#f87171"


# ------------------------------------------------------- value validation ---
_ROOT = None  # the Tk root, used to check color names
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def valid_color(text):
    text = str(text).strip()
    if not text:
        return False
    if text.startswith("#"):
        return bool(HEX_RE.match(text))
    try:
        _ROOT.winfo_rgb(text)
        return True
    except Exception:  # noqa
        return False


def parse_value(spec, raw):
    """Return (ok, value_or_error_message)."""
    t = spec.get("type", "str")
    if t in ("str", "path"):
        return True, raw
    if t == "color":
        if valid_color(raw):
            return True, str(raw).strip()
        return False, "use a color name (e.g. green) or a hex code like #00FF00"
    if t == "bool":
        return True, bool(raw)
    if t in ("int", "float"):
        try:
            v = int(str(raw).strip()) if t == "int" else float(str(raw).strip().replace(",", "."))
        except ValueError:
            return False, f"must be a valid {'whole number' if t == 'int' else 'number'}"
        if "min" in spec and v < spec["min"]:
            return False, f"must be at least {spec['min']}"
        if "max" in spec and v > spec["max"]:
            return False, f"must be at most {spec['max']}"
        return True, v
    if t == "choice":
        for c in spec["choices"]:
            if str(c) == str(raw):
                return True, c
        return False, "pick one of the listed choices"
    return False, f"unknown setting type '{t}'"


# -------------------------------------------------------------- generators ---
class Generator:
    def __init__(self, path: Path):
        self.id = path.stem
        self.path = path
        self.name = path.stem
        self.description = ""
        self.spec = {}
        self.module = None
        self.error = None
        try:
            s = importlib.util.spec_from_file_location(f"generators.{self.id}", path)
            mod = importlib.util.module_from_spec(s)
            s.loader.exec_module(mod)
            self.name = getattr(mod, "NAME", self.id)
            self.description = getattr(mod, "DESCRIPTION", "")
            self.spec = getattr(mod, "SETTINGS", None)
            if not isinstance(self.spec, dict):
                raise ValueError("generator has no SETTINGS dict")
            if not callable(getattr(mod, "run", None)):
                raise ValueError("generator has no run(settings) function")
            self.module = mod
        except ModuleNotFoundError as e:
            self.error = (f"A required library is missing: '{e.name}'.\n\n"
                          f"Install it in a terminal with:\n    py -m pip install {e.name}")
        except Exception as e:  # noqa
            self.error = f"{type(e).__name__}: {e}"


def load_generators():
    GEN_DIR.mkdir(exist_ok=True)
    return [Generator(p) for p in sorted(GEN_DIR.glob("*.py")) if not p.name.startswith("_")]


def load_store():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_store(store):
    try:
        SETTINGS_FILE.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def open_folder(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:  # noqa
        messagebox.showerror("Can't open folder", str(e))


# ------------------------------------------------------------ small widgets ---
class QueueWriter:
    """File-like object that sends everything printed to the GUI log."""

    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(("log", s))
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


class ScrollFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", self._wheel, add="+")
        self.bind_all("<Button-5>", self._wheel, add="+")

    def _wheel(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        if w is None or not str(w).startswith(str(self)):
            return
        if self.inner.winfo_height() <= self.canvas.winfo_height():
            return
        if e.num == 4:
            step = -2
        elif e.num == 5:
            step = 2
        else:
            step = -int(e.delta / 120) * 2 if abs(e.delta) >= 120 else -e.delta
        self.canvas.yview_scroll(step, "units")

    def scroll_top(self):
        self.canvas.yview_moveto(0)


# ------------------------------------------------------------------- the app ---
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        global _ROOT
        _ROOT = self
        self.title("Generators")
        self.geometry("1020x780")
        self.minsize(860, 600)
        self.configure(bg=BG)

        self.store = load_store()
        self.gens = []
        self.current = None
        self.fields = {}          # key -> dict(var, spec, widget)
        self.running = False
        self.q = queue.Queue()

        self._styles()
        self._build()
        self.reload()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    # ---- styling ----------------------------------------------------------
    def _styles(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, fieldbackground=FIELD,
                     bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL,
                     troughcolor=BG, focuscolor=BG, insertcolor=FG,
                     font=("Segoe UI", 10))
        st.configure("TFrame", background=BG)
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI", 9))
        st.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
        st.configure("Side.TLabel", background=PANEL, foreground=MUTED,
                     font=("Segoe UI", 9, "bold"))
        st.configure("TLabelframe", background=BG, bordercolor="#3a3c42")
        st.configure("TLabelframe.Label", background=BG, foreground=ACCENT,
                     font=("Segoe UI", 10, "bold"))
        for w in ("TEntry", "TSpinbox", "TCombobox"):
            st.configure(w, fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                         bordercolor="#4a4d55", padding=4, arrowcolor=FG, background=FIELD)
            st.configure("Bad." + w, fieldbackground=ERR_BG, foreground=FG, insertcolor=FG,
                         bordercolor=ERR, padding=4, arrowcolor=FG, background=FIELD)
        st.map("TCombobox", fieldbackground=[("readonly", FIELD)],
               foreground=[("readonly", FG)], selectbackground=[("readonly", FIELD)],
               selectforeground=[("readonly", FG)])
        st.configure("TCheckbutton", background=BG, foreground=FG)
        st.map("TCheckbutton", background=[("active", BG)],
               indicatorcolor=[("selected", ACCENT), ("!selected", FIELD)],
               indicatorbackground=[("selected", ACCENT), ("!selected", FIELD)],
               indicatorforeground=[("selected", "white"), ("!selected", FIELD)])
        st.configure("TButton", background=FIELD, foreground=FG, padding=(12, 6),
                     bordercolor="#4a4d55", borderwidth=1)
        st.map("TButton", background=[("active", "#44474f"), ("disabled", PANEL)],
               foreground=[("disabled", MUTED)])
        st.configure("Accent.TButton", background=ACCENT, foreground="white",
                     font=("Segoe UI", 11, "bold"), padding=(18, 9), bordercolor=ACCENT)
        st.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#2a3f63")],
               foreground=[("disabled", "#8aa0c4")])
        st.configure("Vertical.TScrollbar", background="#4a4d55", troughcolor=BG,
                     bordercolor=BG, lightcolor="#4a4d55", darkcolor="#4a4d55", arrowcolor=FG)
        st.map("Vertical.TScrollbar",
               background=[("disabled", PANEL), ("active", "#5f636d")],
               lightcolor=[("disabled", PANEL), ("active", "#5f636d")],
               darkcolor=[("disabled", PANEL), ("active", "#5f636d")])
        st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL,
                     bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT)
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "white")
        # stop the mouse wheel from changing dropdown values while scrolling the form
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.unbind_class("TCombobox", seq)

    # ---- layout -----------------------------------------------------------
    def _build(self):
        # sidebar
        side = ttk.Frame(self, style="Panel.TFrame", width=260)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="GENERATORS", style="Side.TLabel").pack(
            anchor="w", padx=16, pady=(18, 8))
        self.listbox = tk.Listbox(side, bg=PANEL, fg=FG, selectbackground=ACCENT,
                                  selectforeground="white", bd=0, highlightthickness=0,
                                  activestyle="none", font=("Segoe UI", 11), exportselection=False)
        self.listbox.pack(fill="both", expand=True, padx=8)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        side_btns = ttk.Frame(side, style="Panel.TFrame")
        side_btns.pack(fill="x", padx=12, pady=12)
        ttk.Button(side_btns, text="Reload", padding=(10, 4),
                   command=self.reload).pack(side="left", padx=(0, 6))
        ttk.Button(side_btns, text="Open folder", padding=(10, 4),
                   command=lambda: open_folder(str(GEN_DIR))).pack(side="left")

        # main area
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True, padx=20, pady=16)

        self.title_lbl = ttk.Label(main, text="", style="Title.TLabel")
        self.title_lbl.pack(anchor="w")
        self.desc_lbl = ttk.Label(main, text="", style="Muted.TLabel", justify="left")
        self.desc_lbl.pack(anchor="w", pady=(2, 10))

        # bottom first so it never gets squeezed out
        bottom = ttk.Frame(main)
        bottom.pack(side="bottom", fill="x")
        log_frame = ttk.Frame(bottom)
        log_frame.pack(fill="x", pady=(10, 0))
        self.log_box = tk.Text(log_frame, height=7, bg="#16171a", fg="#c9d1d9", bd=0,
                               highlightthickness=1, highlightbackground="#3a3c42",
                               font=("Consolas", 9), wrap="word", state="disabled",
                               padx=8, pady=6)
        self.log_box.pack(side="left", fill="x", expand=True)
        log_sb = ttk.Scrollbar(log_frame, command=self.log_box.yview)
        log_sb.pack(side="right", fill="y")
        self.log_box.configure(yscrollcommand=log_sb.set)
        self.log_box.tag_configure("ok", foreground=OK)
        self.log_box.tag_configure("err", foreground=ERR)

        self.progress = ttk.Progressbar(bottom, mode="determinate", value=0)
        self.progress.pack(fill="x", pady=(10, 0))

        bar = ttk.Frame(bottom)
        bar.pack(fill="x", pady=(10, 0))
        self.btn_run = ttk.Button(bar, text="▶  Run / Export", style="Accent.TButton",
                                  command=self.run)
        self.btn_run.pack(side="left")
        self.btn_reset = ttk.Button(bar, text="Reset to defaults", command=self.reset_defaults)
        self.btn_reset.pack(side="left", padx=8)
        self.btn_out = ttk.Button(bar, text="Open output folder", command=self.open_output)
        self.btn_out.pack(side="left")
        ttk.Button(bar, text="Clear log", command=self.clear_log).pack(side="right")
        self.status = ttk.Label(bar, text="", style="Muted.TLabel")
        self.status.pack(side="right", padx=12)

        # scrolling settings form
        self.scroll = ScrollFrame(main)
        self.scroll.pack(fill="both", expand=True)
        self.form = self.scroll.inner

    # ---- generators list --------------------------------------------------
    def reload(self):
        keep = self.current.id if self.current else None
        self.gens = load_generators()
        self.listbox.delete(0, "end")
        for g in self.gens:
            self.listbox.insert("end", ("⚠  " if g.error else "   ") + g.name)
        if not self.gens:
            self.current = None
            self._clear_form()
            self.title_lbl.config(text="No generators found")
            self.desc_lbl.config(text=f"Put generator .py files into:\n{GEN_DIR}")
            return
        idx = next((i for i, g in enumerate(self.gens) if g.id == keep), 0)
        self.listbox.selection_set(idx)
        self.show(self.gens[idx])

    def _on_select(self, _e):
        sel = self.listbox.curselection()
        if sel:
            self.show(self.gens[sel[0]])

    # ---- settings form ----------------------------------------------------
    def _clear_form(self):
        for w in self.form.winfo_children():
            w.destroy()
        self.fields = {}

    def show(self, gen):
        self.current = gen
        self.title_lbl.config(text=gen.name)
        self.desc_lbl.config(text=gen.description or "")
        self._clear_form()
        self.scroll.scroll_top()
        self.status.config(text="")
        if gen.error:
            ttk.Label(self.form, text="This generator can't be loaded:", foreground=ERR).pack(
                anchor="w", pady=(10, 4))
            ttk.Label(self.form, text=gen.error, justify="left").pack(anchor="w")
            self._set_buttons()
            return

        saved = self.store.get(gen.id, {})
        groups = {}
        for key, spec in gen.spec.items():
            groups.setdefault(spec.get("group") or "Settings", []).append((key, spec))

        for gname, items in groups.items():
            box = ttk.LabelFrame(self.form, text=f" {gname} ", padding=(14, 8, 14, 10))
            box.pack(fill="x", pady=(0, 12), padx=(0, 6))
            box.columnconfigure(0, minsize=200)
            box.columnconfigure(1, weight=1)
            row = 0
            for key, spec in items:
                value = saved.get(key, spec.get("default"))
                self._make_field(box, row, key, spec, value)
                row += 2 if spec.get("help") else 1
        self._set_buttons()

    def _make_field(self, parent, row, key, spec, value):
        t = spec.get("type", "str")
        ttk.Label(parent, text=spec.get("label", key)).grid(
            row=row, column=0, sticky="w", padx=(0, 16), pady=(5, 0))

        if t == "bool":
            var = tk.BooleanVar(value=bool(value))
            widget = ttk.Checkbutton(parent, variable=var)
            widget.grid(row=row, column=1, sticky="w", pady=(5, 0))
        elif t == "choice":
            var = tk.StringVar(value=str(value))
            widget = ttk.Combobox(parent, textvariable=var, state="readonly",
                                  values=[str(c) for c in spec["choices"]])
            widget.grid(row=row, column=1, sticky="ew", pady=(5, 0))
        elif t in ("int", "float"):
            var = tk.StringVar(value=str(value))
            lo = spec.get("min", -1e9)
            hi = spec.get("max", 1e9)
            step = spec.get("step", 1 if t == "int" else 0.5)
            widget = ttk.Spinbox(parent, textvariable=var, from_=lo, to=hi, increment=step)
            widget.grid(row=row, column=1, sticky="ew", pady=(5, 0))
        elif t == "color":
            var = tk.StringVar(value=str(value or ""))
            holder = ttk.Frame(parent)
            holder.grid(row=row, column=1, sticky="ew", pady=(5, 0))
            holder.columnconfigure(0, weight=1)
            widget = ttk.Entry(holder, textvariable=var)
            widget.grid(row=0, column=0, sticky="ew")
            swatch = tk.Label(holder, width=5, bd=1, relief="solid", bg=BG)
            swatch.grid(row=0, column=1, padx=(6, 0), sticky="ns")
            ttk.Button(holder, text="Pick…", padding=(10, 3),
                       command=lambda v=var: self.pick_color(v)).grid(row=0, column=2, padx=(6, 0))
        elif t == "path":
            var = tk.StringVar(value=str(value or ""))
            holder = ttk.Frame(parent)
            holder.grid(row=row, column=1, sticky="ew", pady=(5, 0))
            holder.columnconfigure(0, weight=1)
            widget = ttk.Entry(holder, textvariable=var)
            widget.grid(row=0, column=0, sticky="ew")
            ttk.Button(holder, text="Browse…", padding=(10, 3),
                       command=lambda k=key, s=spec, v=var: self.browse(k, s, v)
                       ).grid(row=0, column=1, padx=(6, 0))
        else:
            var = tk.StringVar(value=str(value or ""))
            widget = ttk.Entry(parent, textvariable=var)
            widget.grid(row=row, column=1, sticky="ew", pady=(5, 0))

        if spec.get("help"):
            ttk.Label(parent, text=spec["help"], style="Muted.TLabel", wraplength=560,
                      justify="left").grid(row=row + 1, column=1, sticky="w", pady=(1, 0))

        self.fields[key] = {"var": var, "spec": spec, "widget": widget,
                            "swatch": locals().get("swatch")}
        var.trace_add("write", lambda *_a, k=key: self._changed(k))
        self._validate_style(key)

    def _validate_style(self, key):
        f = self.fields[key]
        ok, _ = parse_value(f["spec"], f["var"].get())
        base = {"int": "TSpinbox", "float": "TSpinbox", "choice": "TCombobox",
                "path": "TEntry", "str": "TEntry", "color": "TEntry"}.get(f["spec"].get("type", "str"))
        if f.get("swatch") is not None:
            try:
                f["swatch"].configure(bg=f["var"].get().strip() if ok else ERR_BG)
            except tk.TclError:
                pass
        if base:
            try:
                f["widget"].configure(style=base if ok else "Bad." + base)
            except tk.TclError:
                pass
        return ok

    def _changed(self, key):
        if key not in self.fields or not self.current:
            return
        ok = self._validate_style(key)
        if ok:
            f = self.fields[key]
            _, value = parse_value(f["spec"], f["var"].get())
            self.store.setdefault(self.current.id, {})[key] = value
            save_store(self.store)
            self._set_buttons()

    def pick_color(self, var):
        cur = var.get().strip()
        if not valid_color(cur):
            cur = "#ffffff"
        _rgb, hex_code = colorchooser.askcolor(color=cur, title="Choose a color", parent=self)
        if hex_code:
            var.set(hex_code.upper())

    def browse(self, key, spec, var):
        mode = spec.get("mode") or ("save" if "output" in key else "open")
        ftypes = [tuple(x) for x in spec.get("filetypes", [])] + [("All files", "*.*")]
        cur = var.get()
        start = os.path.dirname(os.path.abspath(cur)) if cur else str(BASE)
        if not os.path.isdir(start):
            start = str(BASE)
        if mode == "folder":
            p = filedialog.askdirectory(initialdir=start)
        elif mode == "save":
            ext = ""
            if spec.get("filetypes"):
                ext = spec["filetypes"][0][1].replace("*", "").split(";")[0]
            p = filedialog.asksaveasfilename(initialdir=start, initialfile=os.path.basename(cur),
                                             filetypes=ftypes, defaultextension=ext)
        else:
            p = filedialog.askopenfilename(initialdir=start, filetypes=ftypes)
        if p:
            p = os.path.normpath(p)
            try:  # keep paths short when they live inside the project folder
                if os.path.commonpath([str(BASE), p]) == str(BASE):
                    p = os.path.relpath(p, str(BASE))
            except ValueError:
                pass
            var.set(p)

    def collect(self):
        values, errors = {}, []
        for key, f in self.fields.items():
            ok, v = parse_value(f["spec"], f["var"].get())
            if ok:
                values[key] = v
            else:
                errors.append(f"• {f['spec'].get('label', key)}: {v}")
        return values, errors

    def reset_defaults(self):
        if not self.current or self.current.error:
            return
        if messagebox.askyesno("Reset", "Reset ALL settings of this generator to defaults?"):
            self.store.pop(self.current.id, None)
            save_store(self.store)
            self.show(self.current)

    # ---- running ----------------------------------------------------------
    def _set_buttons(self):
        ready = bool(self.current and not self.current.error)
        self.btn_run.config(state="normal" if ready and not self.running else "disabled")
        self.btn_reset.config(state="normal" if ready else "disabled")
        self.btn_out.config(state="normal" if ready and self._output_dir() else "disabled")

    def _output_dir(self):
        if not self.current or self.current.error:
            return None
        for key, spec in self.current.spec.items():
            if "output" in key and spec.get("type") == "path":
                f = self.fields.get(key)
                val = f["var"].get() if f else self.store.get(self.current.id, {}).get(key)
                if val:
                    p = os.path.abspath(val)
                    return p if os.path.isdir(p) else os.path.dirname(p)
        return None

    def open_output(self):
        d = self._output_dir()
        if d:
            os.makedirs(d, exist_ok=True)
            open_folder(d)

    def run(self):
        if self.running or not self.current or self.current.error:
            return
        values, errors = self.collect()
        if errors:
            messagebox.showerror("Invalid settings",
                                 "Please fix these settings first:\n\n" + "\n".join(errors))
            return
        gen = self.current
        self.running = True
        self._set_buttons()
        self.btn_run.config(text="Working…")
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)
        self.status.config(text="")
        self.log(f"\n──── {gen.name} ────\n")
        threading.Thread(target=self._worker, args=(gen, values), daemon=True).start()
        self.after(60, self._poll)

    def _worker(self, gen, values):
        w = QueueWriter(self.q)
        try:
            with contextlib.redirect_stdout(w), contextlib.redirect_stderr(w):
                gen.module.run(values)
            self.q.put(("done", None))
        except Exception:  # noqa
            self.q.put(("error", traceback.format_exc()))

    def _poll(self):
        finished = False
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "done":
                    self.log("Finished ✔\n", "ok")
                    self.status.config(text="Done ✔", foreground=OK)
                    finished = True
                elif kind == "error":
                    self.log("\nThe generator crashed:\n" + payload, "err")
                    self.status.config(text="Failed ✘", foreground=ERR)
                    finished = True
        except queue.Empty:
            pass
        if finished:
            self.running = False
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)
            self.btn_run.config(text="▶  Run / Export")
            self._set_buttons()
        else:
            self.after(60, self._poll)

    # ---- log --------------------------------------------------------------
    def log(self, text, tag=None):
        self.log_box.config(state="normal")
        self.log_box.insert("end", text, tag)
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def clear_log(self):
        self.log_box.config(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.config(state="disabled")


def main():
    if sys.platform.startswith("win"):
        try:  # crisp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa
            pass
    App().mainloop()


if __name__ == "__main__":
    main()