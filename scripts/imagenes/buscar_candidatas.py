#!/usr/bin/env python3
"""Busca imágenes candidatas con licencia libre en Wikimedia Commons (herramienta de desarrollo).

Uso: python buscar_candidatas.py consultas.json salida_dir
Genera salida_dir/candidatas.json y miniaturas para revisarlas manualmente.
Requiere: requests, Pillow.
"""
import json
import sys
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "TiendaDemoEducativa/1.0 (proyecto academico; sin datos personales)"}
LIBRES = ("CC0", "CC BY", "CC BY-SA", "Public domain", "PD")
N = 5


def buscar(q):
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrlimit": 20, "gsrsearch": f"{q} filetype:bitmap", "prop": "imageinfo",
        "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 900,
        "iiextmetadatafilter": "LicenseShortName|Artist|LicenseUrl",
    }
    r = requests.get(API, params=params, headers=UA, timeout=20)
    r.raise_for_status()
    pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = p["imageinfo"][0]
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        if not lic.startswith(LIBRES) or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if ii["width"] < 700 or ii["height"] < 500:
            continue
        out.append({"title": p["title"], "thumb": ii["thumburl"], "page": ii["descriptionurl"],
                    "license": lic, "license_url": meta.get("LicenseUrl", {}).get("value", ""),
                    "artist": meta.get("Artist", {}).get("value", "")})
        if len(out) == N:
            break
    return out


def main():
    consultas = json.loads(Path(sys.argv[1]).read_text())
    outdir = Path(sys.argv[2]); outdir.mkdir(parents=True, exist_ok=True)
    result = {}
    for slug, q in consultas.items():
        try:
            cands = buscar(q)
        except Exception as exc:  # noqa: BLE001
            print("ERROR", slug, exc); cands = []
        result[slug] = cands
        tiles = []
        for i, c in enumerate(cands):
            try:
                img = Image.open(BytesIO(requests.get(c["thumb"], headers=UA, timeout=30).content)).convert("RGB")
                img.thumbnail((260, 200)); tiles.append(img)
            except Exception:  # noqa: BLE001
                tiles.append(Image.new("RGB", (260, 200), "gray"))
            time.sleep(0.2)
        sheet = Image.new("RGB", (270 * N + 10, 230), "white")
        d = ImageDraw.Draw(sheet)
        d.text((5, 2), slug, fill="black")
        for i, t in enumerate(tiles):
            sheet.paste(t, (5 + i * 270, 22)); d.text((8 + i * 270, 24), str(i), fill="red")
        sheet.save(outdir / f"{slug}.jpg", quality=80)
        print(slug, len(cands))
    (outdir / "candidatas.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
