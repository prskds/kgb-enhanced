"""Which picture gets which treatment. Pictures are named as `py -3 -m kgb remaster export`
writes them: <kind><chapter>_<number>...__<fingerprint>.png, for example room1_013__....png,
face_GREE_04__....png, spr3_008_07__....png. A rule matches the part before "__".

Change a rule here and run redraw.py again (delete the outputs it should redo first)."""

# Upscalers (ComfyUI's models/upscale_models folder).
ULTRASHARP = "4x-UltraSharp.pth"
ANIMESHARP = "4x-AnimeSharp.pth"

# Pictures without transparency (rooms, full-screen pictures, the panel): UltraSharp alone.
# Everything else (portraits, sprites, objects, title letters) has transparency: its colour is
# spread past the edge first, and its outline comes from the original's, smoothed.

# Of those, these use UltraSharp alone; the rest are 30% UltraSharp, 70% AnimeSharp.
ULTRASHARP_ONLY = ("obj", "title",
                   # scenery drawn as sprites: AnimeSharp turns it to flat cartoon shapes
                   "spr2_013_28", "spr2_027_35", "spr2_027_37", "spr2_027_38", "spr2_041_48",
                   "spr3_006_54", "spr3_009_16", "spr4_007_17", "spr4_024_23",
                   # the harbour seen from the deck
                   "spr3_008_07", "spr3_008_08", "spr3_008_09", "spr3_008_10",
                   "spr3_009_11", "spr3_009_12", "spr3_009_13", "spr3_009_14")
ANIME_SHARE = 0.7

# Pictures without transparency that take that mix too: Cryo's logo.
MIXED = ("cryo_",)

# The Virgin Games logo: flat shapes, drawn again as smooth curves (steps.flat_logo). The
# upscalers kept its stairs as lumps.
FLAT_LOGO = ("scr_LOGOV",)

# Random dithering calmed at 1x before upscaling (undither(), strength "A"): the ship's deck in
# chapter 3 and the harbour seen from it.
UNDITHER = ("room3_", "spr3_008_07", "spr3_008_08", "spr3_008_09", "spr3_008_10",
            "spr3_009_11", "spr3_009_12", "spr3_009_13", "spr3_009_14")
UNDITHER_STRENGTH = "A"

# Heads in sprites (and in object pictures at least this tall) keep the original's own pixels,
# smoothed with Scale2x twice: the upscalers invent faces. Not in the scenery above.
HEAD_FIX = ("spr", "obj")
HEAD_FIX_SKIP = ULTRASHARP_ONLY[2:]
OBJECT_MIN_HEIGHT = 40

# Greenberg's striped nose: this area (1x box, in his portrait) is redrawn by SDXL from the mix,
# then kept the same in all his talking frames wherever they match frame 00.
SDXL_AREAS = {"face_GREE_": (32, 55, 114, 84)}
SDXL_DENOISE = 0.5
SDXL_SEED = 7
SDXL_CHECKPOINT = "sd_xl_base_1.0.safetensors"
SDXL_CONTROLNET = "controlnet-union-sdxl-promax.safetensors"
SDXL_PROMPT = ("detailed illustrated portrait of a person, clean skin shading, crisp facial features, "
               "sharp eyes, clean hair strands, high quality digital illustration, 1990s adventure game art")
SDXL_NEGATIVE = ("artifacts, jpeg artifacts, blocky, pixelated, dithering, noise, smudge, blurry, "
                 "deformed face, extra eyes, text, watermark, photo")

# Title letters: their dark outline colour, redrawn as a smooth line.
TITLE_INK = (24, 8, 0)


def matches(stem, rules):
    return any(stem.startswith(r) for r in rules)
