"""The game on Android: touches as the mouse, choosing the folder with the player's copy of the
game, and the process that renders the music.

Tap: click. Hold still for half a second: right click. Drag: move the pointer without clicking, a
little above the finger so that it can be seen, with what it is on lit up (in a menu or a list,
scroll it). Two fingers: everything that can be used lights up. The phone's back button: Esc.

The program is unpacked by the APK into its own folder (kgb.ROOT, with the pictures' patches),
which an update replaces; the player's copy, the saved games and the settings are in kgb.HOME,
which it leaves alone."""
import os
import queue
import select
import struct
import time

HOLD_MS = 450                             # a finger still for this long: right click
SLOP = 40                                 # it moved: more than 1/40 of the screen's height
LIFT = 0.11                               # dragging: the pointer this far above the finger (x height)
STEP = 14                                 # dragging 1/14 of the height: one step of the wheel
SKIP = (".BGF",)                          # Conspiracy's full-motion video: large, and not played
os.environ.setdefault("SDL_ANDROID_TRAP_BACK_BUTTON", "1")   # the back button comes as a key
HIGH = 800                                # the picture is made this high (4 x 200) at most


class Touch:
    """pygame's events with the finger turned into the mouse's two buttons and wheel."""

    def __init__(self):
        self.at = None                    # where the finger came down, None when it is up
        self.since, self.moved, self.held, self.step_y = 0, False, False, 0
        self.fingers, self.both, self.pointing = set(), False, False

    def __call__(self, events, now, height):
        import pygame
        E, out = pygame.event.Event, []
        for ev in events:
            if ev.type == pygame.FINGERDOWN:
                self.fingers.add(ev.finger_id)
                if len(self.fingers) == 2 and not self.held:
                    self.at, self.both, self.pointing = None, True, False      # neither is a tap
                    out.append(E(pygame.KEYDOWN, key=pygame.K_F2, mod=0, unicode=""))
            elif ev.type in (pygame.FINGERUP, pygame.WINDOWFOCUSLOST):
                self.fingers.discard(getattr(ev, "finger_id", None))
                if ev.type == pygame.WINDOWFOCUSLOST:
                    self.fingers.clear()
                    out.append(ev)
                self.both = self.both and bool(self.fingers)
            elif self.both and ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP):
                pass                                  # until both have left
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.at, self.since, self.moved, self.held = ev.pos, now, False, False
                self.pointing = False
                self.step_y = ev.pos[1]
                out.append(E(pygame.MOUSEMOTION, pos=ev.pos, rel=(0, 0), buttons=(0, 0, 0)))
            elif ev.type == pygame.MOUSEMOTION:
                if self.at and max(abs(ev.pos[0] - self.at[0]), abs(ev.pos[1] - self.at[1])) > height / SLOP:
                    self.moved = self.pointing = not self.held
                if self.at and self.moved:
                    ev = E(pygame.MOUSEMOTION, pos=(ev.pos[0], max(0, round(ev.pos[1] - height * LIFT))),
                           rel=ev.rel, buttons=ev.buttons, finger=ev.pos)
                out.append(ev)
                step = max(1, height // STEP)
                y = getattr(ev, "finger", ev.pos)[1]
                while self.at and self.moved and abs(y - self.step_y) >= step:
                    down = y > self.step_y           # what is under it goes along
                    self.step_y += step if down else -step
                    out.append(E(pygame.MOUSEWHEEL, x=0, y=1 if down else -1, flipped=False))
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                if self.at and not self.moved and not self.held:
                    out.append(E(pygame.MOUSEBUTTONDOWN, pos=self.at, button=1))
                    out.append(E(pygame.MOUSEBUTTONUP, pos=self.at, button=1))
                self.at = None
            elif ev.type == pygame.KEYDOWN and ev.key == getattr(pygame, "K_AC_BACK", None):
                out.append(E(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode=""))
            else:
                out.append(ev)
        if self.at and not self.moved and not self.held and now - self.since >= HOLD_MS:
            self.held = True
            out.append(E(pygame.MOUSEBUTTONDOWN, pos=self.at, button=3))
        return out


_touch = Touch()


def events():
    """pygame.event.get(), for a finger."""
    import pygame
    return _touch(pygame.event.get(), pygame.time.get_ticks(), pygame.display.get_surface().get_height())


def pointing():
    """The finger moves the pointer, or did last: what it is on stays lit until the next touch."""
    return _touch.pointing


def open_screen():
    """The whole screen; drawn at most HIGH pixels high, which the phone's graphics chip enlarges."""
    import pygame
    os.environ["PYGAME_FORCE_SCALE"] = "photo"               # smooth, and not only by whole numbers
    size = pygame.display.get_desktop_sizes()[0]
    w, h = max(size), min(size)                              # the phone may still be upright
    flags = pygame.FULLSCREEN
    if h > HIGH:
        w, h, flags = round(w * HIGH / h), HIGH, flags | pygame.SCALED
    now = pygame.display.get_surface()                       # choose_copy's: a scaled screen cannot
    if now and now.get_size() == (w, h):                     # always be opened a second time
        return now
    return pygame.display.set_mode((w, h), flags)


# ---- the music's process ----
class Pipe:
    """The chunks a forked process sends (as multiprocessing's Queue, which Android has not)."""

    def __init__(self, fd):
        self.fd = fd

    def get(self, timeout=None):
        if not select.select([self.fd], [], [], timeout)[0]:
            raise queue.Empty
        n = struct.unpack("<i", self._read(4))[0]
        return None if n < 0 else self._read(n)

    def _read(self, n):
        parts = []
        while n:
            part = os.read(self.fd, min(n, 1 << 16))
            if not part:
                time.sleep(0.05)                             # the process was stopped
                raise EOFError
            parts.append(part)
            n -= len(part)
        return b"".join(parts)

    def cancel_join_thread(self):
        pass

    def __del__(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


class _Sender:
    def __init__(self, fd):
        self.fd = fd

    def put(self, data):
        data = struct.pack("<i", -1) if data is None else struct.pack("<i", len(data)) + data
        view = memoryview(data)
        while view:
            view = view[os.write(self.fd, view[:1 << 16]):]


class Process:
    def __init__(self, pid):
        self.pid = pid

    def terminate(self):
        import signal
        try:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
        except OSError:
            pass


def forked(render, *args):
    """render(*args[:-1], chunks, args[-1]) in a forked process: (its chunks, the process)."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(r)
            try:
                os.nice(5)
            except OSError:
                pass
            render(*args[:-1], _Sender(w), args[-1])
        finally:
            os._exit(0)
    os.close(w)
    return Pipe(r), Process(pid)


# ---- the player's copy of the game ----
def _children(resolver, tree, doc):
    """[(id, name, is a folder)] of what a chosen folder holds."""
    from jnius import autoclass
    Contract = autoclass("android.provider.DocumentsContract")
    uri = Contract.buildChildDocumentsUriUsingTree(tree, doc)
    cursor = resolver.query(uri, ["document_id", "_display_name", "mime_type"], None, None, None)
    out = []
    try:
        while cursor.moveToNext():
            out.append((cursor.getString(0), cursor.getString(1),
                        cursor.getString(2) == "vnd.android.document/directory"))
    finally:
        cursor.close()
    return out


def copy_chosen(tree, target, tell):
    """Copy the game found in the chosen folder (or up to two folders down) to `target`, and
    `tell` what is wrong, if anything. A generator: gives (files done, files) as it goes."""
    from jnius import autoclass
    from .gamefiles import edition_of
    Contract = autoclass("android.provider.DocumentsContract")
    resolver = autoclass("org.kivy.android.PythonActivity").mActivity.getContentResolver()
    look, files = [(Contract.getTreeDocumentId(tree), 0)], None
    while look and files is None:
        doc, deep = look.pop(0)
        inside = _children(resolver, tree, doc)
        if edition_of({n.upper() for _, n, folder in inside if not folder}):
            files = [(i, n) for i, n, folder in inside if not folder and not n.upper().endswith(SKIP)]
        elif deep < 2:
            look += [(i, deep + 1) for i, _, folder in inside if folder]
    if files is None:
        tell("No game in that folder. Choose the one with CSPPRG.EXE or KGBPRG.EXE in it.")
        return
    part = target + ".part"
    os.makedirs(part, exist_ok=True)
    for done, (doc, name) in enumerate(files):
        yield done, len(files)
        uri = Contract.buildDocumentUriUsingTree(tree, doc)
        fd = resolver.openFileDescriptor(uri, "r").detachFd()
        with os.fdopen(fd, "rb") as src, open(os.path.join(part, os.path.basename(name)), "wb") as dst:
            while True:
                piece = src.read(1 << 20)
                if not piece:
                    break
                dst.write(piece)
    os.rename(part, target)                                  # whole, or not there at all


LINES = ("You need your own copy of KGB or Conspiracy", "(Cryo Interactive, 1992) on this phone, unzipped.", "",
         "Tap to choose its folder:", "the one with CSPPRG.EXE or KGBPRG.EXE in it.", "",
         "It is copied into the app once. Nothing is sent anywhere.")


def choose_copy():
    """The first start on a phone: ask for the folder with the player's own copy of the game and
    copy it. Returns the copy's folder, or None if the player leaves."""
    import pygame
    from . import HOME
    pygame.init()
    window = open_screen()
    target = os.path.join(HOME, "game")
    note, copying, progress = [""], None, None
    try:
        from jnius import autoclass                          # tools/release/android/java
        picker = autoclass("io.github.prskds.ChosenFolder")
    except ImportError:
        picker = None
    clock = pygame.time.Clock()
    while True:
        for ev in events():
            if ev.type == pygame.QUIT or ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                return None
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and not copying and picker:
                picker.ask()
        chosen = picker.take() if picker and not copying else None
        if chosen:
            note[0] = ""
            copying = copy_chosen(chosen, target, lambda text: note.__setitem__(0, text))
        if copying:
            try:
                progress = next(copying)
            except StopIteration:
                copying = progress = None
                if not note[0]:
                    return target
            except Exception as e:                           # a full phone, a folder taken away...
                copying = progress = None
                note[0] = "Could not copy it: %s" % str(e)[:80]
        w, h = window.get_size()
        font = pygame.font.Font(None, max(18, h // 18))
        window.fill((12, 12, 16))
        show = list(LINES) + ["", note[0]]
        if progress:
            show = ["Copying your game...", "", "%d of %d files" % progress]
        y = (h - len(show) * font.get_linesize()) // 2
        for text in show:
            img = font.render(text, True, (240, 110, 90) if text and text == note[0] else (232, 200, 144))
            window.blit(img, ((w - img.get_width()) // 2, y))
            y += font.get_linesize()
        pygame.display.flip()
        clock.tick(60)
