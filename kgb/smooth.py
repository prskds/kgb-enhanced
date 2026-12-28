"""Enhanced graphics: the transitions made smooth.

The original changes pictures in steps of its own pixels: squares in every 8x8 cell for a
portrait, 16-pixel columns for a door, dots for someone coming in. Redrawn at a high resolution
each of those steps meant making the whole sharp picture again, so few of them were seen. Here
the pictures before and after are made once, at the size of the screen, and every frame only
blends or slides between them. Classic graphics keep the original's steps (Display.effect,
Display.zoom)."""

import pygame

SCREEN_W, SCREEN_H, VIEW_H = 320, 200, 149
PORTRAIT_MS = 150                  # into a portrait, out of it, from one to another
WIPE_MS, DIAG_MS = 300, 600        # through a door; moved with no door used
DOOR_MS, FIGURE_MS = 170, 330      # the outline from the door; the figure
GLIDE = 9                          # how far (game pixels) a figure comes from its door's side
FEATHER = 40                       # the soft edge of a wipe, in game pixels
OUTLINE = (214, 232, 232)
LEAVE_MS = 600                     # a chapter's last picture going to black before the next opens
ARRIVE_MS = 800                    # a new place coming up from black
FRAME_MS = 16
ROOMS = ("in", "out", "swap", "wipe", "diag")


def ease(f):
    """0..1 to 0..1, starting and stopping gently."""
    f = max(0.0, min(1.0, f))
    return f * f * (3 - 2 * f)


def enhanced(options):
    """Enhanced graphics' sharp text, transitions and touches (the Redrawn look has them all)."""
    return options.get("graphics") in ("enhanced", "redrawn")


class Smooth:
    """What Display does with them; `soft` is set by the game's window (Engine's play)."""
    soft = False
    _fade = _blend = _outline = _beneath = None
    _dim = 1.0

    def _soft_on(self, eng, now):
        note = getattr(eng, "port_notice", None)      # (a notice lies on the picture itself)
        return bool(self.soft and now is not None and getattr(self, "hires_k", 0) >= 2 and
                    enhanced(eng.options) and
                    not (note and now < note[2]) and now >= eng.quit_prompt)

    # ---- a portrait comes or goes: the whole picture fades into the next ----
    def _start_fade(self, ms=PORTRAIT_MS):
        self._fade = {"old": None, "start": None, "ms": ms}

    def _ready_picture(self, eng, e):
        """A chapter's picture made at the size of the screen while the last one still stands:
        made when it is due, it held up its own coming in, which then began half lit."""
        pic, _ = self.picture(e.picture)
        hires = self._patches().hires(pic) if self._rm_active else None
        if hires is None:
            return
        k = self.hires_k
        kept = self._underlays, self._shades, self._frame, self.__dict__.get("_row_layer")
        self._underlays, self._shades, self._row_layer = [], [], None
        self._frame = frame = pic.copy()
        self._under(pic, hires, 0, 0)
        self.draw_remaster(pygame.Surface((SCREEN_W * k, SCREEN_H * k)), frame, k, 0, 0)
        self._underlays, self._shades, self._frame, self._row_layer = kept

    def keep_shown(self, window, k, ox, oy):
        """Before the new picture goes on the window: what is on it, without the pointer."""
        if not self._fade or self._fade["old"] is not None:
            return
        old = window.subsurface((ox, oy, SCREEN_W * k, SCREEN_H * k)).copy()
        if self._beneath:
            patch, (x, y) = self._beneath
            old.blit(patch, (x - ox, y - oy))
        self._fade["old"] = old

    def _draw_fade(self, window, k, ox, oy):
        fade, now = self._fade, getattr(self, "_clock_now", None)
        if not fade:
            return
        if fade["old"] is None or now is None or fade["old"].get_size() != (SCREEN_W * k, SCREEN_H * k):
            self._fade = None
            return
        # The first frame may take long (the new picture is made in it): time runs from the
        # next one, so that nothing is skipped.
        if fade["start"] is None:
            fade["start"], t = "next", FRAME_MS
        else:
            if fade["start"] == "next":
                fade["start"] = now - 2 * FRAME_MS
            t = now - fade["start"]
        if t >= fade["ms"]:
            self._fade = None
            return
        fade["old"].set_alpha(round(255 * (1 - ease(t / fade["ms"]))))
        window.blit(fade["old"], (ox, oy))

    # ---- rooms and people ----
    def _big_scene(self, eng, scene, sign):
        """The view of a scene at the size of the screen, redrawn; `sign`: with the sign of the
        place you hide in."""
        k = self.hires_k
        kept = self._underlays, self._shades, self._frame, self.__dict__.get("_row_layer")
        self._underlays, self._shades, self._row_layer = [], [], None
        frame = self._frame = self.rgb(eng, eng.screen_for(scene))
        if self._rm_active:
            self._under_scene(eng, scene)
        if sign:
            self.hiding_sign(frame, eng, scene)
        big = pygame.transform.scale(frame, (SCREEN_W * k, SCREEN_H * k))
        if pygame.display.get_surface():
            big = big.convert()
        self.draw_remaster(big, frame, k, 0, 0)
        self._underlays, self._shades, self._frame, self._row_layer = kept
        return big.subsurface((0, 0, SCREEN_W * k, VIEW_H * k)).copy(), frame

    REST_MS = 500                 # the pointer has rested this long: time for make_ready

    def make_ready(self, eng, mouse, now):
        """While nothing plays and the pointer rests: the action square is drawn, and the redrawn
        pictures of the rooms next to this one are loaded, one room at a time. Doing it when they
        are needed held up the pointer."""
        room = eng.room.number if eng.room else None
        kept = self.__dict__.setdefault("_ready_rooms", [None, None, 0, []])
        if kept[0] != (room, eng.chapter, mouse) or eng.messages or eng.menu or eng.mode or \
                eng.tail_effects or self._blend or self._fade:
            if kept[0] is None or kept[0][:2] != (room, eng.chapter):
                kept[3] = None                        # another room: its neighbours, looked up anew
            kept[0], kept[2] = (room, eng.chapter, mouse), now
            return
        if now - kept[2] < self.REST_MS or self.hires_k < 2 or not self._rm_active or not room:
            return
        px = round(self.hires_k * eng.menu_ratio)     # (_pointer_px while the square is open)
        if self.__dict__.get("_square_ready") != (id(eng.cursors), px):
            self._square_ready = id(eng.cursors), px
            self._pointer_clean(eng, eng.square_frame(), 0, px)
            kept[2] = now
            return
        if kept[3] is None:
            ways = [eng.state.through(z.link, room) for z in eng.room.zones if z.link is not None]
            kept[3] = [r for r in dict.fromkeys(ways) if r and r != room and r <= eng.pack.room_count]
        done = self.__dict__.setdefault("_rooms_loaded", set())
        while kept[3]:
            at = eng.chapter, kept[3].pop(0), eng.options["graphics"]
            if at not in done:
                done.add(at)
                self._load_scene(eng, eng._scene(at[1], eng.vm.characters_in(at[1])))
                kept[2] = now                         # (the next one after another rest)
                return

    def _load_scene(self, eng, scene):
        held = self._underlays, self._shades, self._frame, self.__dict__.get("_row_layer")
        self._underlays, self._shades, self._row_layer = [], [], None
        try:
            self._frame = self.rgb(eng, eng.screen_for(scene))
            self._under_scene(eng, scene)
        finally:
            self._underlays, self._shades, self._frame, self._row_layer = held

    def _soft_effect(self, eng, e, now):
        """The frame of a wipe or of someone coming or going: the game's own picture for the
        panel, the view left to _draw_rooms."""
        k = self.hires_k
        s = e.cache.get("soft")
        if s is None or s["k"] != k:
            if e.kind in ("in", "out"):
                room, here = e.scene
                first = eng.like(e.scene, {c: v for c, v in here.items() if c != e.who})
                second = e.scene
            else:
                first, second = e.scene, e.to
            people = e.kind in ("in", "out", "swap")
            a, fa = self._big_scene(eng, first, people)
            shadow = None
            if e.kind in ("in", "out") and self._rm_active and self.__dict__.get("_look_new"):
                shadow = self._ground_shadow(eng, second, only=e.who)
            self._floating = e.who if shadow else None    # their shadow moves by itself, below them
            try:
                b, fb = self._big_scene(eng, second, people)
            finally:
                self._floating = None
            s = e.cache["soft"] = {"k": k, "a": a, "b": b, "fa": fa, "fb": fb, "fresh": True}
            if shadow:
                pic, r = shadow
                r = pygame.Rect(r.x * k // 4, r.y * k // 4, max(2, r.w * k // 4), max(2, r.h * k // 4))
                s["shadow"] = pygame.transform.smoothscale(pic, r.size), r
            if e.kind in ("in", "out"):
                self._cut_figure(s, a, b, k, eng.options.get("graphics") == "redrawn")
                s["door"] = DOOR_MS if e.door and s["cut"] else 0
                e.duration = FIGURE_MS + s["door"]
            else:
                e.duration = {"wipe": WIPE_MS, "diag": DIAG_MS, "swap": FIGURE_MS}[e.kind]
            e.start = now
        elif s["fresh"]:                              # making them took a while: from the start
            s["fresh"], e.start = False, now - FRAME_MS
        t = max(0, now - e.start)
        self._blend = (e, s, t)
        return (s["fa"] if (t < e.duration / 2) != (e.kind == "out") else s["fb"]).copy()

    @staticmethod
    def _figure_mask(fa, fb):
        """The figure's own game pixels: what differs between the two frames of the game's own
        picture, and what that closes in (a brown coat on a brown wall has pixels of its colour)."""
        m = pygame.mask.from_threshold(fb, (0, 0, 0, 0), (1, 1, 1, 255), fa)
        m.invert()
        m.erase(pygame.mask.Mask((SCREEN_W, SCREEN_H - VIEW_H), fill=True), (0, VIEW_H))   # the panel
        rest = m.copy()
        rest.invert()
        for part in rest.connected_components():
            box = part.get_bounding_rects()[0]
            if box.x > 0 and box.y > 0 and box.right < SCREEN_W and box.bottom < VIEW_H:
                m.draw(part, (0, 0))
        return m

    @classmethod
    def _cut_figure(cls, s, a, b, k, anew=False):
        """What differs between the room with and without them, in two pieces: the figure, which
        moves, and all of it as it stands ("ring"), which only fades. A redrawn figure has a strip
        of the room painted around it: moved along, that showed as blocks of wall beside them.
        `anew`: the figure has an outline of its own, not the original's."""
        m = pygame.mask.from_threshold(b, (0, 0, 0, 0), (1, 1, 1, 255), a)
        m.invert()
        s["cut"] = s["ring"] = None
        rects = m.get_bounding_rects()
        if not rects:
            return
        box = rects[0].unionall(rects[1:])
        only = pygame.mask.Mask(box.size)
        only.draw(m, (-box.x, -box.y))
        ring = b.subsurface(box).convert_alpha()
        cut = ring.copy()
        ring.blit(only.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)), (0, 0),
                  special_flags=pygame.BLEND_RGBA_MULT)
        own = cls._figure_mask(s["fa"], s["fb"]).to_surface(setcolor=(255, 255, 255, 255),
                                                            unsetcolor=(255, 255, 255, 0))
        own = pygame.transform.smoothscale(own, (SCREEN_W * k, SCREEN_H * k)).subsurface(box)
        if anew:
            own = cls._own_edge(own, a.subsurface(box), b.subsurface(box), k)
        cut.blit(own, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s["cut"], s["ring"], s["box"] = cut, ring, box

    @staticmethod
    def _own_edge(own, a, b, k):
        """The shape of a figure drawn anew: where it is clearly not the room, with the middle of
        the original's (a coat may have the wall's colour), without holes."""
        w, h = own.get_size()
        core = pygame.mask.from_surface(own, 250)
        for d in ((-k, 0), (k, 0), (0, -k), (0, k)):  # the original's, a pixel and more smaller
            core = core.overlap_mask(core, d)
        m = pygame.mask.from_threshold(b, (0, 0, 0, 0), (26, 26, 26, 255), a)
        m.invert()
        m.draw(core, (0, 0))
        shape = pygame.mask.Mask((w, h))
        for part in m.connected_components(4 * k):    # specks of the painted strip are not
            if part.overlap(core, (0, 0)):
                shape.draw(part, (0, 0))
        out = pygame.mask.Mask((w + 2, h + 2), fill=True)
        out.erase(shape, (1, 1))
        out = out.connected_component((0, 0))         # all that the outside runs into
        shape.fill()
        shape.erase(out, (-1, -1))
        img = shape.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(255, 255, 255, 0))
        if w < 4 or h < 4:
            return img
        return pygame.transform.smoothscale(          # a soft edge
            pygame.transform.smoothscale(img, (max(1, w // 2), max(1, h // 2))), (w, h))

    def _draw_rooms(self, window, k, ox, oy, level=1.0):
        """After the frame is on the window at k times, before the redraws: the view of the
        transition playing."""
        if not self._blend:
            return
        e, s, t = self._blend
        view = window.subsurface((ox, oy, SCREEN_W * k, VIEW_H * k))
        w, h = view.get_size()
        if e.kind == "wipe":
            f = FEATHER * k
            x = round(ease(t / e.duration) * (w + f))  # the front; behind it the soft edge
            view.blit(s["a"], (0, 0))
            solid, left = max(0, x - f), max(0, x - f)
            right = min(w, x)
            flip = e.side != 0
            if solid:
                r = (w - solid if flip else 0, 0, solid, h)
                view.blit(s["b"], r[:2], r)
            if right > left:
                r = (w - right if flip else left, 0, right - left, h)
                piece = s["b"].subsurface(r).convert_alpha()
                ramp = self._ramp(f, h, flip)
                piece.blit(ramp, (0, 0), (w - right - (w - x) if flip else left - (x - f), 0, right - left, h),
                           special_flags=pygame.BLEND_RGBA_MULT)
                view.blit(piece, r[:2])
        elif e.kind in ("diag", "swap"):
            view.blit(s["a"], (0, 0))
            s["b"].set_alpha(round(255 * ease(t / e.duration)))
            view.blit(s["b"], (0, 0))
        else:
            view.blit(s["a"], (0, 0))
            if s["cut"]:
                self._draw_figure(view, k, e, s, t if e.kind == "in" else e.duration - t)
        if level < 1:
            self._darken(view, level)

    def _draw_figure(self, view, k, e, s, t):
        """Someone at time t of coming in (going out runs it backwards): an outline goes from
        the door to where they stand, and they come up in it, from the door's side."""
        box, door = s["box"], s["door"]
        there = ease((t - door * 0.6) / (e.duration - door * 0.6))
        if door:
            f = ease(t / (door * 1.5))
            dx, dy = e.door[0] * k, e.door[1] * k
            r = [dx + (v - dx) * f if i % 2 == 0 else dy + (v - dy) * f
                 for i, v in enumerate((box.left, box.top, box.right, box.bottom))]
            self._draw_outline(view, k, r, 0.75 * (1 - there))
        if there > 0:
            shift = 0
            if door:
                far = e.door[0] - box.centerx / k
                shift = round(max(-GLIDE, min(GLIDE, far)) * k * (1 - there))
            if shift:                                 # (else the ring has the figure in it)
                ring = s["around"] if "around" in s else self._around(s, k)
                ring.set_alpha(round(255 * there))
                view.blit(ring, box)
            if s.get("shadow"):                       # under them, as strong as they are there
                pic, r = s["shadow"]
                pic = pic.copy()
                v = round(255 * (1 - there))
                pic.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
                view.blit(pic, (r.x + shift, r.y), special_flags=pygame.BLEND_RGB_MULT)
            piece = s["cut"] if shift else s["ring"]
            piece.set_alpha(round(255 * there))
            view.blit(piece, (box.x + shift, box.y))

    @staticmethod
    def _around(s, k):
        """The strip around the figure, without the figure and its painted edge."""
        out = s["ring"].copy()
        core = pygame.mask.from_surface(s["cut"], 1)
        own = core.copy()
        for x in (-k, 0, k):
            for y in (-k, 0, k):
                own.draw(core, (x, y))
        own.invert()
        out.blit(own.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)), (0, 0),
                 special_flags=pygame.BLEND_RGBA_MULT)
        s["around"] = out
        return out

    @staticmethod
    def _draw_outline(surf, k, r, strength):
        x1, y1, x2, y2 = (round(v) for v in r)
        w, h, n = x2 - x1, y2 - y1, max(1, k // 3)
        a = round(255 * strength)
        if a <= 0 or w <= 2 * n or h <= 2 * n:
            return
        for x, y, ww, hh in ((x1, y1, w, n), (x1, y2 - n, w, n),
                             (x1, y1 + n, n, h - 2 * n), (x2 - n, y1 + n, n, h - 2 * n)):
            bar = pygame.Surface((ww, hh))
            bar.fill(OUTLINE)
            bar.set_alpha(a)
            surf.blit(bar, (x, y))

    def _ramp(self, f, h, flip):
        """White, from solid to clear across `f` pixels (`flip`: from clear to solid)."""
        key = (f, h, flip)
        ramps = self.__dict__.setdefault("_ramps", {})
        if key not in ramps:
            line = pygame.Surface((f, 1), pygame.SRCALPHA)
            for x in range(f):
                v = (x + 0.5) / f
                line.set_at((x, 0), (255, 255, 255, round(255 * ease(v if flip else 1 - v))))
            ramps[key] = pygame.transform.scale(line, (f, h))
        return ramps[key]

    # ---- a journey, the chapter's opening: the screen darkens as a whole ----
    def _level(self, level):
        """The brightness a sequence's frame is to be made at: full when the window does it."""
        if not self._softly:
            return level
        self._dim = max(0.0, min(1.0, level))
        return 1.0

    @staticmethod
    def _arrive_softly(e, t):
        """A journey and a chapter's opening end with the new place fading in from black, in
        place of the original's empty panel and clock-hand wipe (which Classic keeps)."""
        names = [n for n, _ in e.parts]
        if "tab_in" in names and t < e.part_start("tab_in"):
            e.parts = e.parts[:names.index("tab_in")] + [("arrive", ARRIVE_MS)]
            e.duration = sum(ms for _, ms in e.parts)

    def _darken(self, surf, level):
        black = self.__dict__.get("_black")           # (kept: a new one every frame takes long)
        if black is None or black.get_size() != surf.get_size():
            black = self._black = pygame.Surface(surf.get_size())
        black.set_alpha(round(255 * (1 - max(0.0, level))))
        surf.blit(black, (0, 0))

    def _finish_soft(self, window, k, ox, oy):
        """When all but the pointer is on the window."""
        if self._outline:
            self._draw_outline(window, k, [ox + v * k if i % 2 == 0 else oy + v * k
                                           for i, v in enumerate(self._outline)], 0.85)
        if self._dim < 1:
            self._darken(window.subsurface((ox, oy, SCREEN_W * k, SCREEN_H * k)), self._dim)
        self._draw_fade(window, k, ox, oy)
