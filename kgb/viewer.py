"""Tk viewer for the decoded game data. Needs only the tkinter that ships with Python on Windows."""
import os

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import image
from .cryo import DecodeError
from .gamefiles import GameDir, GameNotFound, SCREEN_W, SCREEN_H

LANGS = {"A": "English", "U": "English (U)", "F": "French", "D": "German", "S": "Spanish"}


class ImageView(ttk.Frame):
    """A scrollable canvas that shows an RGB image at an integer zoom."""

    def __init__(self, master):
        ttk.Frame.__init__(self, master)
        self.canvas = tk.Canvas(self, bg="#202020", highlightthickness=0)
        sx = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        sy = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self._photo = None

    def show(self, rgb, w, h, zoom):
        photo = tk.PhotoImage(data=image.rgb_to_ppm(rgb, w, h), format="PPM")
        if zoom > 1:
            photo = photo.zoom(zoom, zoom)
        self._photo = photo  # keep a reference or Tk garbage-collects the image
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=photo, anchor="nw")
        self.canvas.configure(scrollregion=(0, 0, w * zoom, h * zoom))


def _zoom_box(parent, command, start=2, to=6):
    var = tk.IntVar(value=start)
    box = tk.Spinbox(parent, from_=1, to=to, width=3, textvariable=var, command=command)
    box.bind("<Return>", lambda e: command())
    return var, box


class BackgroundsTab(ttk.Frame):
    def __init__(self, master, game):
        ttk.Frame.__init__(self, master)
        self.game = game
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=4, pady=4)
        self.names = game.backgrounds()
        self.list = tk.Listbox(left, exportselection=False, width=16)
        for n in self.names:
            self.list.insert("end", n)
        self.list.pack(fill="y", expand=True)
        row = ttk.Frame(left)
        row.pack(pady=4)
        ttk.Label(row, text="Zoom").pack(side="left")
        self.zoom, box = _zoom_box(row, self.refresh, start=3, to=4)
        box.pack(side="left")
        self.view = ImageView(self)
        self.view.pack(side="left", fill="both", expand=True)
        self.list.bind("<<ListboxSelect>>", lambda e: self.refresh())
        if self.names:
            self.list.selection_set(0)
            self.refresh()

    def refresh(self):
        sel = self.list.curselection()
        if not sel:
            return
        try:
            pix, pal = self.game.load_background(self.names[sel[0]])
        except DecodeError as e:
            messagebox.showerror("Decode error", str(e))
            return
        self.view.show(image.indexed_to_rgb(pix, pal), SCREEN_W, SCREEN_H, self._zoom())

    def _zoom(self):
        try:
            return max(1, min(4, int(self.zoom.get())))
        except (tk.TclError, ValueError):
            return 3


class SpritesTab(ttk.Frame):
    def __init__(self, master, game):
        ttk.Frame.__init__(self, master)
        self.game = game
        self.frames = []
        left = ttk.Frame(self)
        left.pack(side="left", fill="y", padx=4, pady=4)
        self.banks = game.sprite_banks()
        self.bank = ttk.Combobox(left, values=self.banks, state="readonly", width=14)
        self.bank.pack()
        self.list = tk.Listbox(left, exportselection=False, width=16)
        self.list.pack(fill="y", expand=True, pady=4)
        self.atlas = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Show whole bank", variable=self.atlas,
                        command=self.refresh).pack(anchor="w")
        row = ttk.Frame(left)
        row.pack(pady=4)
        ttk.Label(row, text="Zoom").pack(side="left")
        self.zoom, box = _zoom_box(row, self.refresh, start=2, to=8)
        box.pack(side="left")
        self.view = ImageView(self)
        self.view.pack(side="left", fill="both", expand=True)
        self.bank.bind("<<ComboboxSelected>>", lambda e: self.load_bank())
        self.list.bind("<<ListboxSelect>>", lambda e: self.refresh(from_list=True))
        if self.banks:
            self.bank.current(0)
            self.load_bank()

    def load_bank(self):
        self.frames = self.game.load_bank(self.bank.get())
        self.list.delete(0, "end")
        for f in self.frames:
            self.list.insert("end", "%3d  %dx%d%s" % (f.index, f.w, f.h, "" if f.pixels else "  (n/a)"))
        self.atlas.set(True)
        self.refresh()

    def refresh(self, from_list=False):
        pal = self.game.ui_palette()
        try:
            z = max(1, min(8, int(self.zoom.get())))
        except (tk.TclError, ValueError):
            z = 2
        sel = self.list.curselection()
        if from_list and sel:
            self.atlas.set(False)
        if self.atlas.get() or not sel:
            pix, w, h = image.atlas(self.frames, max_width=480)
        else:
            f = self.frames[sel[0]]
            if not f.pixels:
                return
            pix, w, h = image.atlas([f], max_width=max(f.w, 1))
        self.view.show(image.indexed_to_rgb(pix, pal, transparent=0), w, h, z)


class DialogueTab(ttk.Frame):
    def __init__(self, master, game):
        ttk.Frame.__init__(self, master)
        self.game = game
        self.rows = []
        self.chapters = game.chapters()
        top = ttk.Frame(self)
        top.pack(fill="x", padx=4, pady=4)
        labels = ["Chapter %d - %s" % (c, LANGS.get(l, l)) for c, l in self.chapters]
        self.combo = ttk.Combobox(top, values=labels, state="readonly", width=24)
        self.combo.pack(side="left")
        ttk.Label(top, text="  Search:").pack(side="left")
        self.query = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query, width=30)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", lambda e: self.fill())
        self.count = ttk.Label(top, text="")
        self.count.pack(side="left", padx=8)
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=4)
        self.list = tk.Listbox(frame, exportselection=False, font=("Consolas", 10))
        sb = ttk.Scrollbar(frame, command=self.list.yview)
        self.list.configure(yscrollcommand=sb.set)
        self.list.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.load())
        if self.chapters:
            self.combo.current(0)
            self.load()

    def load(self):
        chap, lang = self.chapters[self.combo.current()]
        book = self.game.phrases(chap, lang)
        self.rows = [(i, t.replace("\n", " / ")) for i, t in book.all() if t.strip()]
        self.fill()

    def fill(self):
        q = self.query.get().lower()
        self.list.delete(0, "end")
        shown = 0
        for i, t in self.rows:
            if q in t.lower():
                self.list.insert("end", "%4d  %s" % (i, t))
                shown += 1
        self.count.configure(text="%d / %d phrases" % (shown, len(self.rows)))


class App:
    def __init__(self, root, game):
        self.root = root
        root.title("KGB data viewer - %s (%s)" % (game.root, game.edition))
        menu = tk.Menu(root)
        filem = tk.Menu(menu, tearoff=0)
        filem.add_command(label="Open game folder...", command=self.open_folder)
        filem.add_separator()
        filem.add_command(label="Quit", command=root.destroy)
        menu.add_cascade(label="File", menu=filem)
        root.config(menu=menu)
        nb = ttk.Notebook(root)
        nb.add(BackgroundsTab(nb, game), text="Backgrounds")
        nb.add(SpritesTab(nb, game), text="Sprites && fonts".replace("&&", "&"))
        nb.add(DialogueTab(nb, game), text="Dialogue")
        nb.pack(fill="both", expand=True)
        root.geometry("1100x720")

    def open_folder(self):
        path = filedialog.askdirectory(title="Select the KGB / Conspiracy game folder (contains CSPPRG.EXE or KGBPRG.EXE)")
        if path:
            try:
                game = GameDir(path)
            except GameNotFound as e:
                messagebox.showerror("Not found", str(e))
                return
            for w in self.root.winfo_children():
                w.destroy()
            App(self.root, game)


def run(game_path=None):
    root = tk.Tk()
    game = None
    if game_path:
        try:
            game = GameDir(game_path)
        except GameNotFound as e:
            messagebox.showerror("KGB", str(e))
    while game is None:
        path = filedialog.askdirectory(title="Select the KGB / Conspiracy game folder (contains CSPPRG.EXE or KGBPRG.EXE)")
        if not path:
            return 1
        try:
            game = GameDir(path)
        except GameNotFound as e:
            if not messagebox.askretrycancel("Not found", str(e)):
                return 1
    App(root, game)
    root.mainloop()
    return 0
