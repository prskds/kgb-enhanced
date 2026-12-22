"""Redraw the game's pictures at 4x, as the patches in remaster/ were made.

usage:  python tools/remaster/redraw.py SRC OUT [--only STEM,...] [--server URL]

SRC holds the pictures from `py -3 -m kgb remaster export SRC`; OUT gets the redrawn pictures,
same file names, exactly 4 times the size. Pictures already in OUT are kept, so a stopped run
resumes; delete an output to redo it. `py -3 -m kgb remaster make SRC OUT` then makes the
patches. What each picture gets is set in recipe.py; see README.md for the setup."""
import argparse
import glob
import os
import sys
import time

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy      # noqa: E402
import recipe     # noqa: E402
import steps      # noqa: E402


def stem(path):
    return os.path.basename(path).split("__")[0]


def redraw(path, tmp=""):
    """One picture, redrawn; for Greenberg-like pictures before their SDXL area is locked."""
    s = stem(path)
    src = Image.open(path)
    W, H = src.width * 4, src.height * 4
    tmp = tmp or "rm_" + s + ".png"
    if src.mode != "RGBA" or not s.startswith(("face_", "spr", "obj", "title")):
        im = src.convert("RGB")
        if recipe.matches(s, recipe.FLAT_LOGO):
            return steps.flat_logo(im)
        if recipe.matches(s, recipe.UNDITHER):
            im = steps.undither(im, recipe.UNDITHER_STRENGTH)
        out = comfy.upscale(im, tmp, recipe.ULTRASHARP).convert("RGB")
        out = out if out.size == (W, H) else out.resize((W, H), Image.LANCZOS)
        if recipe.matches(s, recipe.MIXED):
            an = comfy.upscale(im, tmp[:-4] + "_as.png", recipe.ANIMESHARP).convert("RGB").resize((W, H), Image.LANCZOS)
            out = Image.blend(an, out, 1 - recipe.ANIME_SHARE)
        return out
    im = src.convert("RGBA")
    if recipe.matches(s, recipe.UNDITHER):
        im = steps.undither(im, recipe.UNDITHER_STRENGTH)
    flat = steps.spread(im)
    us = comfy.upscale(flat, tmp[:-4] + "_us.png", recipe.ULTRASHARP).convert("RGB").resize((W, H), Image.LANCZOS)
    if recipe.matches(s, recipe.ULTRASHARP_ONLY):
        mix = us
    else:
        an = comfy.upscale(flat, tmp[:-4] + "_as.png", recipe.ANIMESHARP).convert("RGB").resize((W, H), Image.LANCZOS)
        mix = Image.blend(an, us, 1 - recipe.ANIME_SHARE)
    for prefix, box in recipe.SDXL_AREAS.items():
        if s.startswith(prefix):
            sd = comfy.sdxl(mix, tmp[:-4] + "_sd.png", recipe.SDXL_DENOISE).convert("RGB")
            mix = Image.composite(sd, mix, steps.area_mask((W, H), box))
    out = mix.convert("RGBA")
    out.putalpha(steps.tighten(im.getchannel("A").resize((W, H), Image.BICUBIC)))
    if s.startswith("title"):
        out = steps.smooth_outline(src, out, recipe.TITLE_INK)
    elif recipe.matches(s, recipe.HEAD_FIX) and not recipe.matches(s, recipe.HEAD_FIX_SKIP) \
            and not (s.startswith("obj") and src.height < recipe.OBJECT_MIN_HEIGHT):
        boxes = steps.heads(src.convert("RGBA"))
        if boxes:
            out = steps.fix_heads(src, out, boxes)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--only", help="only pictures whose names start with these (comma-separated)")
    p.add_argument("--server", default=comfy.URL, help="ComfyUI's address (default %(default)s)")
    a = p.parse_args(argv)
    comfy.URL = a.server.rstrip("/")
    os.makedirs(a.out, exist_ok=True)
    files = sorted(glob.glob(os.path.join(a.src, "*__*.png")))
    if a.only:
        files = [f for f in files if recipe.matches(stem(f), a.only.split(","))]
    comfy.wait_server()
    todo = [f for f in files if not os.path.exists(os.path.join(a.out, os.path.basename(f)))]
    # A picture with an SDXL area is redrawn with its whole family (its talking frames), whose
    # area is then locked to frame 00's.
    groups = {}
    for f in todo:
        prefix = next((pf for pf in recipe.SDXL_AREAS if stem(f).startswith(pf)), None)
        if prefix:
            groups[prefix] = sorted(glob.glob(os.path.join(a.src, prefix + "*__*.png")))
    print("%d to redraw (%d already in %s)" % (len(todo), len(files) - len(todo), a.out), flush=True)
    todo = [f for f in todo if not any(stem(f).startswith(pf) for pf in groups)]
    t0, failed = time.time(), 0
    for i, f in enumerate(todo, 1):
        try:
            redraw(f).save(os.path.join(a.out, os.path.basename(f)))
        except Exception as e:
            failed += 1
            print("FAILED", os.path.basename(f), str(e)[:300], flush=True)
        if i % 20 == 0:
            print("%d/%d  %.0fs" % (i, len(todo), time.time() - t0), flush=True)
    for prefix, family in groups.items():
        box = recipe.SDXL_AREAS[prefix]
        ups = [redraw(f) for f in family]
        src0 = Image.open(family[0])
        for f, up in zip(family, ups):
            if f != family[0]:
                up = steps.lock_to_first(src0, ups[0], Image.open(f), up, box)
            up.save(os.path.join(a.out, os.path.basename(f)))
        print("%s: %d frames" % (prefix, len(family)), flush=True)
    print("done in %.0fs, %d failed" % (time.time() - t0, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
