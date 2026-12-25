# Redrawn pictures: the tools

These tools make the patches in [`remaster/`](../../remaster), which the game uses for
**Enhanced** graphics with **Sharper pictures** on. No picture is stored anywhere in the repo.
Each patch holds only the difference between a redrawn picture and the original enlarged four
times, filed under a fingerprint of the original. It's useless without a copy of the game
(the format is described at the top of [`kgb/remaster.py`](../../kgb/remaster.py)).

The patches in the repo were made with exactly these tools and settings. The pictures they come
from never leave your machine: anyone with a game copy can make them again.

## The process

```
py -3 -m kgb remaster export work/src       # the game's pictures, 1x, from your copies
python tools/remaster/redraw.py work/src work/up    # redrawn, 4x (ComfyUI must be running)
py -3 -m kgb remaster make work/src work/up         # the patches, into remaster/
```

`export` writes every picture the remaster covers, from every game copy found (rooms without
their characters, the characters' sprites, portraits in each talking frame, full-screen
pictures, inventory objects, the chapter titles, the panel and the opening's logo and title), named
`<picture>__<fingerprint>.png`. `make` pairs them with the redrawn pictures of the same names.
Remaking a picture the same way gives the same patch file, so only the patches of pictures
that changed show up in git.

## Changing a few pictures

No AI tools are needed for this:

```
py -3 -m kgb remaster export work/src
py -3 -m kgb remaster unpack work/up        # the redrawn pictures, as the game shows them
(edit some of the pictures in work/up, keeping their names and sizes)
py -3 -m kgb remaster make work/src work/up
```

`unpack` rebuilds the redrawn pictures from the patches and your game copy. They differ from the
originals that made the patches by about 3 levels out of 255 on average (the JPEG compression of
the patches), which doesn't show. Pictures you leave alone give back almost the same patches,
but not byte for byte: to keep the git history small, commit only the patches you meant to change.

`make` rewrites `remaster/talking.txt` from the pictures it is given, so give it all of them, or
put that file back afterwards.

## Redrawing: what each picture gets

[`recipe.py`](recipe.py) sets which picture gets which treatment; [`redraw.py`](redraw.py) runs
it and [`steps.py`](steps.py) holds the steps that need no AI model:

- **Rooms, full-screen pictures and the panel:** 4x-UltraSharp. The ship's deck in chapter 3
  has its random dithering calmed first, at 1x.
- **Portraits and the characters' sprites:** the colour is spread past the edge, then 30%
  4x-UltraSharp and 70% 4x-AnimeSharp. The outline is the original's, enlarged smoothly and
  tightened.
- **Faces in sprites:** the original's own pixels, smoothed with Scale2x twice, because the
  upscalers invent faces.
- **Cryo's logo:** the portraits' mix. **The Virgin Games logo:** no model; its flat shapes are cut again
  with smooth outlines (`steps.flat_logo`).
- **Greenberg's striped nose:** redrawn by SDXL from the mix, the same in all his talking frames.
- **Inventory objects, scenery sprites and the chapter titles:** 4x-UltraSharp alone. The
  titles' dark outline is redrawn as a smooth line.

`redraw.py` keeps the pictures already in its output folder, so a stopped run resumes. Delete
an output, or use `--only room3_,face_GREE_`, to redo some.

## Setup for redrawing

1. Python 3 with `numpy`, `Pillow` and `scipy` (`pip install -r tools/remaster/requirements.txt`).
2. [ComfyUI](https://github.com/comfyanonymous/ComfyUI), running (by default at
   `http://127.0.0.1:8188`; pass another with `--server`). An NVIDIA graphics card helps a lot:
   all 766 pictures take about 20 minutes on an RTX 3060 Ti.
3. The models, under the names [`recipe.py`](recipe.py) gives them, in ComfyUI's `models` folder:
   - `upscale_models/4x-UltraSharp.pth` and `upscale_models/4x-AnimeSharp.pth`, both by Kim2091
     (on [OpenModelDB](https://openmodeldb.info/));
   - `checkpoints/sd_xl_base_1.0.safetensors` (Stability AI's SDXL base 1.0), only for Greenberg;
   - `controlnet/controlnet-union-sdxl-promax.safetensors` (xinsir's ControlNet Union for SDXL,
     the "promax" file), only for Greenberg.

   These models aren't part of this project and have their own licences; check them before you
   use them. The repo holds none of them.

The same models and settings on another graphics card give nearly, not exactly, the same
pictures: SDXL especially can differ in the last few levels.
