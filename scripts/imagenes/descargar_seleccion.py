#!/usr/bin/env python3
"""Descarga las imágenes seleccionadas (Wikimedia Commons), las recorta a 4:3, las convierte a WebP
optimizado y genera web/public/img/CREDITOS.md con autor y licencia de cada una.

Uso: python descargar_seleccion.py seleccion.json
Requiere: requests, Pillow.
"""
import html
import json
import re
import sys
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "public" / "img"
UA = {"User-Agent": "TiendaDemoEducativa/1.0 (proyecto academico; sin datos personales)"}


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip() or "Autor desconocido"


def get(url, **kw):
    """GET con reintentos limitados y backoff (Commons limita peticiones automáticas)."""
    for intento in range(5):
        r = requests.get(url, headers=UA, timeout=60, **kw)
        if r.status_code == 200:
            return r
        time.sleep(2 ** intento * 2)
    r.raise_for_status()
    return r


def fit(img, w, h):
    return ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.5))


def main():
    sel = json.loads(Path(sys.argv[1]).read_text())
    (OUT / "productos").mkdir(parents=True, exist_ok=True)
    creditos = ["# Créditos de imágenes", "",
                "Fotografías obtenidas de Wikimedia Commons bajo licencias libres, redimensionadas, recortadas",
                "y convertidas a WebP para este proyecto académico.", "",
                "| Archivo | Obra original | Autor | Licencia |", "|---|---|---|---|"]
    for slug, c in sel.items():
        r = get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "titles": c["title"], "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1600 if slug.startswith("hero") else 900,
            "iiextmetadatafilter": "LicenseShortName|Artist"})
        page = next(iter(r.json()["query"]["pages"].values()))
        ii = page["imageinfo"][0]
        hero = slug.startswith("hero")
        dest = OUT / f"{slug}.webp" if hero else OUT / "productos" / f"{slug}.webp"
        if not dest.exists():
            img = Image.open(BytesIO(get(ii["thumburl"]).content))
            fit(img, *((1600, 900) if hero else (800, 600))).save(
                dest, "WEBP", quality=72 if hero else 76, method=6)
            time.sleep(1.0)
        meta = ii.get("extmetadata", {})
        creditos.append(f"| `{dest.relative_to(OUT)}` | [{page['title']}]({ii['descriptionurl']}) | "
                        f"{strip_tags(meta.get('Artist', {}).get('value')).replace('|', '/')} | "
                        f"{meta.get('LicenseShortName', {}).get('value', '?')} |")
        print(f"{slug}: {dest.stat().st_size // 1024} KB")
        time.sleep(0.5)
    (OUT / "CREDITOS.md").write_text("\n".join(creditos) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
