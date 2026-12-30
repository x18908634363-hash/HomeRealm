#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the browser-only GitHub Pages edition of HomeRealm.

The original local edition serves JSON and project state from server.py.
For static hosting this script:
  * copies site/ into the output directory;
  * snapshots the read-only catalog (layouts, effects, settings) as JSON;
  * copies the 386 effect images with real extensions and rewrites image URLs;
  * leaves project storage to the browser bridge (static-api.js);
  * injects the bridge into index.html and writes 404.html for SPA deep links.

Only the Python standard library is required.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = ROOT / "data"
BRIDGE = ROOT / "scripts" / "static-api.js"
IMAGE_RE = re.compile(r"/api/facade-effect-images/([A-Za-z0-9-]+)")

# Load the local backend only for its pure data helpers. No HTTP server starts.
_spec = importlib.util.spec_from_file_location("homerealm_backend", ROOT / "server.py")
backend = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backend)


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def detect_ext(path: Path) -> str:
    head = path.read_bytes()[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:2] == b"\xff\xd8":
        return "jpg"
    if head[:4] == b"GIF8":
        return "gif"
    return "png"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site", help="output directory (default: _site)")
    ap.add_argument("--optimize-images", action="store_true",
                    help="re-encode the 386 effect images as WebP for a much smaller public site")
    ap.add_argument("--image-max-width", type=int, default=1600,
                    help="longest edge used with --optimize-images (default: 1600)")
    ap.add_argument("--image-quality", type=int, default=82,
                    help="WebP quality used with --optimize-images (default: 82)")
    ap.add_argument("--image-workers", type=int, default=4,
                    help="parallel image encoders used with --optimize-images (default: 4)")
    args = ap.parse_args()
    out = (ROOT / args.out).resolve()
    if out in (ROOT, SITE, DATA) or ROOT not in out.parents:
        print("refusing to clean output path outside the project: %s" % out, file=sys.stderr)
        return 2
    if out.exists():
        shutil.rmtree(out)
    print("copying site/ -> %s" % out)
    shutil.copytree(SITE, out)

    image_dir = DATA / "images"
    ext_map = {}
    if args.optimize_images:
        try:
            from PIL import Image, ImageOps
        except ImportError:
            print("--optimize-images needs Pillow (pip install -r requirements-pages.txt)", file=sys.stderr)
            return 4
        for image in sorted(image_dir.iterdir()) if image_dir.is_dir() else []:
            if image.is_file():
                ext_map[image.name] = "webp"
    else:
        for image in sorted(image_dir.iterdir()) if image_dir.is_dir() else []:
            if image.is_file():
                ext_map[image.name] = detect_ext(image)

    def rewrite_text(text: str) -> str:
        def repl(match: re.Match) -> str:
            ident = match.group(1)
            ext = ext_map.get(ident)
            return "/facade-images/%s.%s" % (ident, ext) if ext else match.group(0)
        return IMAGE_RE.sub(repl, text)

    def rewrite(value):
        if isinstance(value, str):
            return rewrite_text(value)
        if isinstance(value, list):
            return [rewrite(v) for v in value]
        if isinstance(value, dict):
            return {k: rewrite(v) for k, v in value.items()}
        return value

    def write_json(path: Path, value, pretty=False):
        path.parent.mkdir(parents=True, exist_ok=True)
        rewritten = rewrite(value)
        if pretty:
            text = json.dumps(rewritten, ensure_ascii=False, indent=2)
        else:
            text = json.dumps(rewritten, ensure_ascii=False, separators=(",", ":"))
        path.write_text(text, encoding="utf-8")

    api_out = out / "static-api"
    api_out.mkdir(parents=True, exist_ok=True)

    print("copying effect images and building the image map")
    facade_out = out / "facade-images"
    facade_out.mkdir(parents=True, exist_ok=True)
    if args.optimize_images:
        def encode_image(ident: str):
            source = image_dir / ident
            target = facade_out / (ident + ".webp")
            with Image.open(source) as opened:
                im = ImageOps.exif_transpose(opened)
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGBA" if ("transparency" in im.info or im.mode == "P") else "RGB")
                if max(im.size) > args.image_max_width:
                    im.thumbnail((args.image_max_width, args.image_max_width), Image.Resampling.LANCZOS)
                im.save(target, "WEBP", quality=args.image_quality, method=4)
            return target.stat().st_size

        total_bytes = 0
        with ThreadPoolExecutor(max_workers=max(1, args.image_workers)) as pool:
            for index, size in enumerate(pool.map(encode_image, ext_map.keys()), 1):
                total_bytes += size
                if index % 100 == 0:
                    print("  optimized %d / %d images" % (index, len(ext_map)))
        print("  effect images: %.1f MB (WebP)" % (total_bytes / 1048576))
    else:
        for ident, ext in ext_map.items():
            shutil.copyfile(image_dir / ident, facade_out / ("%s.%s" % (ident, ext)))
    write_json(api_out / "image-ext.json", ext_map)
    seo_src = DATA / "seo-images"
    if seo_src.is_dir():
        seo_out = out / "api" / "site-seo" / "images"
        seo_out.mkdir(parents=True, exist_ok=True)
        for image in sorted(seo_src.iterdir()):
            if image.is_file():
                shutil.copyfile(image, seo_out / image.name)

    print("snapshotting settings and session")
    simple_out = api_out / "api"
    simple_out.mkdir(parents=True, exist_ok=True)
    for source in sorted((DATA / "api").glob("*.json")):
        value = load_json(source, {})
        if source.name == "session.json":
            value = backend._unlocked_session(value)
            user = value.get("user") if isinstance(value, dict) else None
            if isinstance(user, dict):
                # The public site has no login and should not publish the snapshot phone.
                user["name"] = "HomeRealm 用户"
                user["phone"] = ""
        elif source.name == "me-service.json":
            value = backend._unlocked_me_service(value)
        write_json(simple_out / source.name, value)

    # site-seo.json references an image under /api/site-seo/images; it is copied above.

    print("snapshotting layouts, effects and per-layout details")
    catalog_out = api_out / "catalog"
    catalog_out.mkdir(parents=True, exist_ok=True)

    layout_list = load_json(DATA / "layouts" / "list.json", [])
    effects_list = load_json(DATA / "effects" / "list.json", [])
    layout_ids = {str(item.get("id")) for item in layout_list if isinstance(item, dict) and item.get("id")}
    layout_ids.update(p.stem for p in (DATA / "layouts" / "details").glob("*.json"))

    effect_files = sorted((DATA / "effects" / "layouts").glob("*.json"))
    effect_layout_items = {}
    for effect_file in effect_files:
        payload = load_json(effect_file, {}) or {}
        items = payload.get("items", []) if isinstance(payload, dict) else []
        effect_layout_items[effect_file.stem] = items
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                layout_ids.add(str(item["id"]))

    details = {}
    for lid in sorted(layout_ids):
        direct = load_json(DATA / "layouts" / "details" / (lid + ".json"))
        if direct:
            details[lid] = direct
            continue
        effect_id = backend._find_effect_for_layout(lid)
        if effect_id:
            extra = backend._effect_layout_detail(effect_id, lid)
            if extra:
                details[lid] = extra

    detail_dir = catalog_out / "facade-layout-details"
    detail_dir.mkdir(parents=True, exist_ok=True)
    layout_image_map = {}
    for lid, detail in sorted(details.items()):
        write_json(detail_dir / (lid + ".json"), detail)
        image = detail.get("image") if isinstance(detail, dict) else None
        url = image.get("url") if isinstance(image, dict) else None
        if not url:
            raw_template = detail.get("templateJson") if isinstance(detail, dict) else None
            try:
                parsed = json.loads(raw_template) if isinstance(raw_template, str) else None
                thumbs = ((parsed or {}).get("meta") or {}).get("thumbnails") or []
                if thumbs:
                    url = thumbs[0]
            except Exception:
                pass
        layout_image_map[lid] = rewrite_text(url) if isinstance(url, str) and url else "/assets/brand-og.webp"
    write_json(catalog_out / "layout-image-map.json", layout_image_map)
    write_json(catalog_out / "facade-layouts.json", layout_list)

    write_json(catalog_out / "facade-effects.json", effects_list)
    effects_detail_out = catalog_out / "facade-effects"
    effects_detail_out.mkdir(parents=True, exist_ok=True)
    for path in sorted((DATA / "effects" / "details").glob("*.json")):
        write_json(effects_detail_out / path.name, load_json(path, {}))
    effect_layouts_out = catalog_out / "effect-layouts"
    effect_layouts_out.mkdir(parents=True, exist_ok=True)
    effect_detail_out = catalog_out / "effect-layout-details"
    effect_detail_out.mkdir(parents=True, exist_ok=True)
    for eid, items in effect_layout_items.items():
        write_json(effect_layouts_out / (eid + ".json"), {"items": items})
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            lid = str(item["id"])
            merged = backend._effect_layout_detail(eid, lid)
            if merged:
                write_json(effect_detail_out / eid / (lid + ".json"), merged)

    # Inject the browser bridge before the app module; keep deep links on GitHub Pages working.
    index_path = out / "index.html"
    html = index_path.read_text(encoding="utf-8")
    marker = '<script type="module"'
    if marker not in html:
        print("index.html has no module script marker", file=sys.stderr)
        return 3
    injection = '<script src="/static-api.js"></script>\n    ' + marker
    html = html.replace(marker, injection, 1)
    index_path.write_text(html, encoding="utf-8")
    (out / "404.html").write_text(html, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copyfile(BRIDGE, out / "static-api.js")

    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print("built %s: %d files, %.1f MB" % (out, sum(1 for p in out.rglob("*") if p.is_file()), total / 1048576))
    print("layout details: %d, effect layouts: %d" % (len(details), len(effect_layout_items)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
