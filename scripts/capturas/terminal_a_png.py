#!/usr/bin/env python3
"""Ejecuta comandos REALES, guarda su salida en capturas/logs/<nombre>.txt y la renderiza como PNG
(estilo terminal) con Playwright. No inventa salida: lo que se ve es exactamente lo que devolvieron
los comandos, salvo el enmascarado de posibles secretos (JWT, contraseñas).

Uso: python terminal_a_png.py <nombre> "<titulo>" "<cmd1>" ["<cmd2>" ...]
"""
import datetime
import html
import os
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CAPT = ROOT / "capturas"
LOGS = CAPT / "logs"

MASKS = [
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "eyJ…[JWT OCULTO]"),
    (re.compile(r"(?i)(password|secret|private_key[_a-z0-9]*)(\s*[=:]\s*)\S+"), r"\1\2********"),
    (re.compile(r"\x1b\[[0-9;]*[A-Za-z]"), ""),
]


def mask(text):
    for rx, rep in MASKS:
        text = rx.sub(rep, text)
    return text


def run(cmd):
    # kubectl = binario que descarga `minikube kubectl` (misma versión que el clúster)
    env = {**os.environ, "PATH": f"{Path.home()}/.minikube/cache/linux/amd64/v1.37.0:" + os.environ["PATH"]}
    p = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, cwd=ROOT, timeout=300, env=env)
    return mask((p.stdout + p.stderr).rstrip("\n"))


def main():
    nombre, titulo, cmds = sys.argv[1], sys.argv[2], sys.argv[3:]
    LOGS.mkdir(parents=True, exist_ok=True)
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    bloques = []
    texto = [f"# {titulo}", f"# Ejecutado: {ahora} en {ROOT}", ""]
    for c in cmds:
        out = run(c)
        bloques.append((c, out))
        texto += [f"$ {c}", out, ""]
    (LOGS / f"{nombre}.txt").write_text("\n".join(texto) + "\n", encoding="utf-8")

    cuerpo = "".join(
        f'<div class="cmd"><span class="p">favio@mint:~/sem14$</span> {html.escape(c)}</div>'
        f'<pre>{html.escape(o)}</pre>' for c, o in bloques)
    page = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#1b1f24;font-family:'DejaVu Sans Mono','Ubuntu Mono',monospace}}
.win{{margin:18px;border-radius:10px;overflow:hidden;box-shadow:0 10px 30px #0008;background:#0f1419;display:inline-block;min-width:1100px}}
.bar{{background:#2d333b;color:#cdd9e5;padding:9px 14px;font:13px sans-serif;display:flex;gap:8px;align-items:center}}
.dot{{width:12px;height:12px;border-radius:50%;display:inline-block}}
.t{{margin-left:10px}} .ts{{margin-left:auto;color:#8b949e}}
.c{{padding:14px 18px;color:#e6edf3;font-size:13.5px;line-height:1.45}}
.cmd{{color:#7ee787;margin-top:8px;white-space:pre-wrap}} .p{{color:#79c0ff}}
pre{{margin:4px 0 10px;white-space:pre;color:#e6edf3;font:inherit}}
</style></head><body><div class="win"><div class="bar"><span class="dot" style="background:#ff5f56"></span>
<span class="dot" style="background:#ffbd2e"></span><span class="dot" style="background:#27c93f"></span>
<span class="t">{html.escape(titulo)}</span><span class="ts">{ahora} · salida real</span></div>
<div class="c">{cuerpo}</div></div></body></html>"""
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 400}, device_scale_factor=1.5)
        pg.set_content(page)
        pg.locator(".win").screenshot(path=str(CAPT / f"{nombre}.png"))
        b.close()
    print(f"capturas/{nombre}.png y capturas/logs/{nombre}.txt generados")


if __name__ == "__main__":
    main()
