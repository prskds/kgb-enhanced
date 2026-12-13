"""Runs the viewer code against a stand-in 'tkinter' so mistakes (typos, bad attribute names,
wrong call shapes in OUR code) are caught on machines without a display. It cannot prove that
real Tk draws correctly. Needs KGB_DIR."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kgb_original")
PATH = os.environ.get("KGB_DIR") or (_DEFAULT if os.path.isdir(_DEFAULT) else None)


class W(object):
    """Generic fake widget: remembers options, swallows layout/bind calls."""
    registry = []

    def __init__(self, master=None, *a, **k):
        self.k = dict(k)
        self.items = []
        self.sel = ()
        self.idx = 0
        self.master = master
        self.children = []
        if master is not None and hasattr(master, "children"):
            master.children.append(self)
        W.registry.append(self)

    def __getattr__(self, name):
        if name in ("pack", "grid", "bind", "rowconfigure", "columnconfigure", "configure", "config",
                    "create_image", "delete", "geometry", "title", "mainloop", "add", "add_command",
                    "add_separator", "add_cascade", "selection_set", "yview", "xview", "set",
                    "pack_forget", "destroy"):
            return lambda *a, **k: None
        raise AttributeError(name)

    # Listbox / Combobox behaviour we rely on
    def insert(self, where, text): self.items.append(text)
    def curselection(self): return self.sel or ((0,) if self.items else ())
    def current(self, i=None):
        if i is None: return self.idx
        self.idx = i
    def get(self): return self.items[self.idx] if self.k.get("values") is None else list(self.k["values"])[self.idx]
    def winfo_children(self): return list(self.children)


class Var(object):
    def __init__(self, value=None): self.v = value
    def get(self): return self.v
    def set(self, v): self.v = v


class Photo(object):
    made = []
    def __init__(self, data=None, format=None):
        assert data[:2] == b"P6" and format == "PPM"
        Photo.made.append(data)
    def zoom(self, x, y): return self


def install_fake_tk():
    tk = types.ModuleType("tkinter")
    for n in ("Tk", "Frame", "Canvas", "Listbox", "Spinbox", "Menu"):
        setattr(tk, n, type(n, (W,), {}))
    class StrVar(Var):
        def __init__(self, value=''): Var.__init__(self, value)   # real StringVar defaults to ''
    tk.IntVar = tk.BooleanVar = Var
    tk.StringVar = StrVar
    tk.PhotoImage = Photo
    tk.TclError = type("TclError", (Exception,), {})
    ttk = types.ModuleType("tkinter.ttk")
    for n in ("Frame", "Notebook", "Combobox", "Scrollbar", "Label", "Checkbutton", "Entry"):
        setattr(ttk, n, type(n, (W,), {}))
    fd = types.ModuleType("tkinter.filedialog")
    fd.askdirectory = lambda **k: ""
    mb = types.ModuleType("tkinter.messagebox")
    mb.showerror = lambda *a, **k: None
    mb.askretrycancel = lambda *a, **k: False
    tk.ttk, tk.filedialog, tk.messagebox = ttk, fd, mb
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd,
                        "tkinter.messagebox": mb})


@unittest.skipUnless(PATH, "set KGB_DIR")
class ViewerSmoke(unittest.TestCase):
    def test_builds_and_renders(self):
        install_fake_tk()
        from kgb import viewer
        rc = viewer.run(PATH)
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(Photo.made), 2)     # background + sprite atlas were rendered
        sizes = sorted(len(d) for d in Photo.made)
        self.assertTrue(any(len(d) > 64000 * 3 for d in Photo.made))  # a full 320x200 frame
        listboxes = [w for w in W.registry if type(w).__name__ == "Listbox"]
        self.assertTrue(any(len(l.items) > 3000 for l in listboxes))   # dialogue list filled


if __name__ == "__main__":
    unittest.main()
