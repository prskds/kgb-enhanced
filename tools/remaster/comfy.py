"""The AI steps, through a running ComfyUI's web API (pictures are uploaded and fetched, so
ComfyUI can be installed anywhere)."""
import io
import json
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

import recipe

URL = "http://127.0.0.1:8188"


def _get(path, raw=False):
    with urllib.request.urlopen(URL + path, timeout=60) as r:
        return r.read() if raw else json.load(r)


def wait_server(seconds=180):
    for _ in range(seconds):
        try:
            return _get("/system_stats")
        except Exception:
            time.sleep(1)
    raise SystemExit("ComfyUI isn't answering at %s (start it first, or pass --server)" % URL)


def _upload(img, name):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    b = uuid.uuid4().hex
    body = (("--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n"
             "--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\n"
             "Content-Type: image/png\r\n\r\n") % (b, b, name)).encode() + buf.getvalue() + \
        ("\r\n--%s--\r\n" % b).encode()
    req = urllib.request.Request(URL + "/upload/image", body,
                                 {"Content-Type": "multipart/form-data; boundary=" + b})
    return json.load(urllib.request.urlopen(req, timeout=60))["name"]


def _run(nodes):
    req = urllib.request.Request(URL + "/prompt", json.dumps({"prompt": nodes}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        pid = json.load(urllib.request.urlopen(req, timeout=60))["prompt_id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()[-2000:])
    while True:
        h = _get("/history/" + pid)
        if pid in h:
            if h[pid]["status"]["status_str"] != "success":
                raise RuntimeError(json.dumps(h[pid]["status"]["messages"])[-2000:])
            im = [im for n in h[pid]["outputs"].values() for im in n.get("images", [])][0]
            q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im["subfolder"],
                                        "type": im["type"]})
            return Image.open(io.BytesIO(_get("/view?" + q, raw=True))).convert("RGB")
        time.sleep(0.5)


def upscale(img, name, model):
    """img (RGB) enlarged 4 times by an upscaling model."""
    name = _upload(img, name)
    return _run({"1": {"class_type": "LoadImage", "inputs": {"image": name}},
                 "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model}},
                 "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
                 "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": "kgb_" + name[:-4]}}})


def sdxl(img, name, denoise):
    """img redrawn by SDXL, the tile ControlNet holding it close to the input; same size."""
    w, h = img.size
    w8, h8 = (w + 7) // 8 * 8, (h + 7) // 8 * 8
    name = _upload(img, name)
    out = _run({
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": recipe.SDXL_CHECKPOINT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": recipe.SDXL_PROMPT}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": recipe.SDXL_NEGATIVE}},
        "4": {"class_type": "LoadImage", "inputs": {"image": name}},
        "5": {"class_type": "ImageScale", "inputs": {"image": ["4", 0], "upscale_method": "lanczos",
              "width": w8, "height": h8, "crop": "disabled"}},
        "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": recipe.SDXL_CONTROLNET}},
        "8": {"class_type": "SetUnionControlNetType", "inputs": {"control_net": ["7", 0], "type": "tile"}},
        "9": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["2", 0], "negative": ["3", 0],
              "control_net": ["8", 0], "image": ["5", 0], "strength": 0.8, "start_percent": 0.0,
              "end_percent": 1.0, "vae": ["1", 2]}},
        "10": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["9", 0], "negative": ["9", 1],
               "latent_image": ["6", 0], "seed": recipe.SDXL_SEED, "steps": 30, "cfg": 5.0,
               "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": denoise}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["1", 2]}},
        "12": {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "kgb_sd_" + name[:-4]}},
    })
    return out.resize((w, h), Image.LANCZOS)
