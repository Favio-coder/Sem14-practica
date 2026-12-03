#!/usr/bin/env python3
"""Capturas REALES del navegador (Playwright/Chromium headless) contra la tienda desplegada.

Uso: python capturas_web.py [BASE_URL]
Genera en capturas/: 03, 04, 05, 07 (combina con la captura de terminal 07 ya generada), 13 y 14.
La contraseña del cliente de prueba es aleatoria y nunca se muestra; el JWT se enmascara.
"""
import base64
import html
import json
import secrets
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://192.168.49.2").rstrip("/")
ROOT = Path(__file__).resolve().parents[2]
CAPT = ROOT / "capturas"
TMP = CAPT / "logs" / "_tmp_web"
TMP.mkdir(parents=True, exist_ok=True)

NOMBRE = "Ana Quispe"
EMAIL = f"ana.quispe.{secrets.token_hex(3)}@ejemplo.com"
PASSWORD = secrets.token_urlsafe(14)


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def caption(img, texto):
    """Añade una barra superior con un pie descriptivo (no simula la interfaz del navegador)."""
    bar = 54
    out = Image.new("RGB", (img.width, img.height + bar), "#24292f")
    out.paste(img, (0, bar))
    ImageDraw.Draw(out).text((18, 14), texto, fill="#ffffff", font=font(22))
    return out


def stack(paths_or_imgs, dest, width=1440, gap=16, bg="#e9e6df"):
    ims = [Image.open(p).convert("RGB") if isinstance(p, (str, Path)) else p for p in paths_or_imgs]
    ims = [im.resize((width, int(im.height * width / im.width)), Image.LANCZOS) if im.width != width else im for im in ims]
    out = Image.new("RGB", (width, sum(i.height for i in ims) + gap * (len(ims) - 1)), bg)
    y = 0
    for im in ims:
        out.paste(im, (0, y)); y += im.height + gap
    out.save(dest, optimize=True)


def side(a, b, dest, height=900, gap=16, bg="#e9e6df"):
    ims = [Image.open(p).convert("RGB") for p in (a, b)]
    ims = [im.resize((int(im.width * height / im.height), height), Image.LANCZOS) for im in ims]
    out = Image.new("RGB", (sum(i.width for i in ims) + gap, height), bg)
    out.paste(ims[0], (0, 0)); out.paste(ims[1], (ims[0].width + gap, 0))
    out.save(dest, optimize=True)


def esperar_imagenes(page):
    page.wait_for_load_state("networkidle")
    # Sondeo con evaluate (la CSP de la tienda prohíbe eval, que usa wait_for_function)
    for _ in range(60):
        if page.evaluate("() => Array.from(document.images).every(i => i.complete)"):
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(400)


def panel_jwt(pw_browser, dest):
    """Login real contra la API; muestra la respuesta con el token ENMASCARADO y sus claims decodificados."""
    req = urllib.request.Request(BASE + "/api/auth/login/", method="POST",
                                 data=json.dumps({"email": EMAIL, "password": PASSWORD}).encode(),
                                 headers={"Content-Type": "application/json", "X-Request-ID": "captura-05-login-jwt"})
    with urllib.request.urlopen(req, timeout=10) as r:
        status, body, rid = r.status, json.loads(r.read()), r.headers.get("X-Request-ID")
    token = body["token"]
    hdr, payload, _ = token.split(".")
    dec = lambda s: json.loads(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))  # noqa: E731
    claims = dec(payload)
    claims["email"] = claims["email"][:6] + "***@ejemplo.com"
    visible = {**body, "token": f"{token[:16]}…[{len(token) - 22} caracteres ocultos]…{token[-6:]}"}
    visible["usuario"] = {**visible["usuario"], "email": claims["email"]}
    texto = (f"$ curl -X POST {BASE}/api/auth/login/ -H 'Content-Type: application/json' "
             f"-d '{{\"email\":\"{claims['email']}\",\"password\":\"********\"}}'\n"
             f"HTTP {status}   X-Request-ID: {rid}\n{json.dumps(visible, indent=2, ensure_ascii=False)}\n\n"
             f"# Cabecera del JWT (decodificada):\n{json.dumps(dec(hdr), ensure_ascii=False)}\n"
             f"# Claims del JWT (decodificados, email enmascarado):\n{json.dumps(claims, indent=2, ensure_ascii=False)}")
    page = pw_browser.new_page(viewport={"width": 1440, "height": 400})
    page.set_content(f"""<html><body style="margin:0;background:#0f1419">
<div style="background:#2d333b;color:#cdd9e5;padding:10px 16px;font:15px sans-serif">Respuesta real del login (JWT RS256 emitido por auth-service) · token enmascarado</div>
<pre style="margin:0;padding:16px 20px;color:#e6edf3;font:15px 'DejaVu Sans Mono',monospace;white-space:pre-wrap">{html.escape(texto)}</pre></body></html>""")
    page.screenshot(path=str(dest), full_page=True)
    page.close()
    (CAPT / "logs" / "05_login_y_jwt.txt").write_text(texto + "\n", encoding="utf-8")


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="es-PE")
        p = ctx.new_page()
        errores = []
        p.on("pageerror", lambda e: errores.append(str(e)))

        # 03 · Inicio
        p.goto(BASE + "/", wait_until="networkidle"); esperar_imagenes(p)
        p.screenshot(path=str(CAPT / "03_tienda_inicio.png"), full_page=True)

        # 04 · Catálogo (todas las categorías, filtros laterales, imágenes, precios y stock)
        p.goto(BASE + "/#/catalogo", wait_until="networkidle"); esperar_imagenes(p)
        p.set_viewport_size({"width": 1440, "height": 1250})
        p.screenshot(path=str(CAPT / "04_tienda_catalogo.png"))
        p.set_viewport_size({"width": 1440, "height": 900})

        # 05 · Registro + login por la interfaz, y respuesta JWT de la API
        p.goto(BASE + "/", wait_until="networkidle")
        p.get_by_role("button", name="Ingresar").first.click()
        p.get_by_role("tab", name="Registrarme").click()
        p.get_by_label("Nombre completo").fill(NOMBRE)
        p.get_by_label("Email").fill(EMAIL)
        p.get_by_label("Contraseña").fill(PASSWORD)
        p.screenshot(path=str(TMP / "05a_formulario.png"))
        p.get_by_role("button", name="Crear cuenta").click()
        p.get_by_text("Hola, Ana").wait_for(timeout=10000)
        p.wait_for_timeout(300)
        p.screenshot(path=str(TMP / "05b_sesion.png"))
        panel_jwt(b, TMP / "05c_jwt.png")
        side(TMP / "05a_formulario.png", TMP / "05b_sesion.png", TMP / "05ab.png", height=640)
        stack([caption(Image.open(TMP / "05ab.png").convert("RGB"),
                       "Registro en la tienda (contraseña aleatoria, oculta)  →  sesión iniciada: «Hola, Ana»"),
               TMP / "05c_jwt.png"], CAPT / "05_login_y_jwt.png", width=1600)

        # 14 · Carrito interactivo y pedido de demostración (requiere JWT; catalog llama a auth)
        p.goto(BASE + "/#/catalogo?categoria=frutas-verduras", wait_until="networkidle"); esperar_imagenes(p)
        botones = p.get_by_role("button", name="Agregar", exact=True)
        for i in range(3):
            botones.nth(0).click()  # al agregar, el botón se convierte en selector de cantidad
            p.wait_for_timeout(150)
        p.get_by_role("button", name="Agregar uno").first.click()
        p.get_by_role("button", name="Agregar uno").first.click()
        p.get_by_role("button", name="Abrir carrito").click()
        p.wait_for_timeout(500)
        p.screenshot(path=str(TMP / "14a_carrito.png"))
        p.get_by_role("button", name="Confirmar pedido (demo)").click()
        p.get_by_text("¡Pedido registrado!").wait_for(timeout=15000)
        p.wait_for_timeout(300)
        p.screenshot(path=str(TMP / "14b_pedido.png"))
        side(TMP / "14a_carrito.png", TMP / "14b_pedido.png", CAPT / "14_carrito_pedido_demo.png", height=820)

        # 07 · Tienda abierta mediante el Ingress (se combina con la salida real de kubectl/curl)
        p2 = ctx.new_page()
        p2.goto(BASE + "/#/catalogo?q=palta", wait_until="networkidle"); esperar_imagenes(p2)
        p2.screenshot(path=str(TMP / "07b_navegador.png"))
        term = CAPT / "07_ingress_tienda.png"
        if term.exists():
            t_img = Image.open(term).convert("RGB")
            t_img.save(TMP / "07a_terminal.png")
            stack([TMP / "07a_terminal.png",
                   caption(Image.open(TMP / "07b_navegador.png").convert("RGB"),
                           f"Navegador (Chromium) abriendo {BASE}/#/catalogo?q=palta a través del Ingress")],
                  term, width=1600)

        # 13 · Responsive (móvil 390x844)
        m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True).new_page()
        m.goto(BASE + "/", wait_until="networkidle"); esperar_imagenes(m)
        m.screenshot(path=str(TMP / "13a.png"))
        m.goto(BASE + "/#/catalogo?categoria=lacteos-huevos", wait_until="networkidle"); esperar_imagenes(m)
        m.screenshot(path=str(TMP / "13b.png"))
        side(TMP / "13a.png", TMP / "13b.png", CAPT / "13_tienda_movil.png", height=1100)

        print("errores JS en la página:", errores or "ninguno")
        b.close()
    for f in TMP.iterdir():
        f.unlink()
    TMP.rmdir()
    print("capturas web generadas")


if __name__ == "__main__":
    main()
