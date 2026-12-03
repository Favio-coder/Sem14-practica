"""Carga idempotente de categorías y productos de demostración.

Uso: python manage.py seed_catalogo [--reset-stock]
- Crea lo que falte y actualiza nombre/precio/descripcion por slug.
- El stock solo se fija al crear el producto (o con --reset-stock), para no pisar ventas de demo.
"""
import json
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from catalogo.models import Categoria, Producto

DATA = Path(__file__).resolve().parents[2] / "data" / "semilla.json"


class Command(BaseCommand):
    help = "Carga datos de demostración del catálogo (idempotente)."

    def add_arguments(self, parser):
        parser.add_argument("--reset-stock", action="store_true", help="Restablece el stock inicial")

    @transaction.atomic
    def handle(self, *args, **opts):
        data = json.loads(DATA.read_text(encoding="utf-8"))
        cats = {}
        for c in data["categorias"]:
            obj, _ = Categoria.objects.update_or_create(
                slug=c["slug"],
                defaults={k: c[k] for k in ("nombre", "descripcion", "icono", "orden")},
            )
            cats[c["slug"]] = obj
        creados = actualizados = 0
        for p in data["productos"]:
            defaults = {
                "categoria": cats[p["categoria"]],
                "nombre": p["nombre"],
                "descripcion": p.get("descripcion", ""),
                "presentacion": p["presentacion"],
                "precio": Decimal(p["precio"]),
                "precio_anterior": Decimal(p["precio_anterior"]) if p.get("precio_anterior") else None,
                "imagen": f"/img/productos/{p['slug']}.webp",
                "destacado": p.get("destacado", False),
                "activo": True,
            }
            if opts["reset_stock"]:
                defaults["stock"] = p["stock"]
            obj, created = Producto.objects.update_or_create(
                slug=p["slug"], defaults=defaults, create_defaults={**defaults, "stock": p["stock"]},
            )
            creados += created
            actualizados += not created
        self.stdout.write(self.style.SUCCESS(
            f"Catálogo listo: {len(cats)} categorías, {creados} productos creados, {actualizados} actualizados."))
