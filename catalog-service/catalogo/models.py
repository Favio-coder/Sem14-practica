from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    descripcion = models.CharField(max_length=200, blank=True)
    icono = models.CharField(max_length=40, blank=True, help_text="Nombre del icono en el frontend")
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre

    def to_dict(self, total_productos=None):
        d = {"id": self.pk, "nombre": self.nombre, "slug": self.slug,
             "descripcion": self.descripcion, "icono": self.icono}
        if total_productos is not None:
            d["total_productos"] = total_productos
        return d


class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    nombre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    descripcion = models.TextField(blank=True)
    presentacion = models.CharField(max_length=60, help_text="Ej.: bolsa 5 kg, 1 L, x15 unidades")
    precio = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.10"))])
    precio_anterior = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)
    imagen = models.CharField(max_length=200, help_text="Ruta servida por el frontend (/img/productos/...)")
    destacado = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        indexes = [
            models.Index(fields=["activo", "destacado"]),
            models.Index(fields=["categoria", "activo"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(precio__gt=0), name="producto_precio_positivo"),
        ]

    def __str__(self):
        return self.nombre

    def to_dict(self):
        return {
            "id": self.pk,
            "nombre": self.nombre,
            "slug": self.slug,
            "descripcion": self.descripcion,
            "presentacion": self.presentacion,
            "precio": str(self.precio),
            "precio_anterior": str(self.precio_anterior) if self.precio_anterior else None,
            "moneda": "PEN",
            "stock": self.stock,
            "disponible": self.stock > 0,
            "imagen": self.imagen,
            "destacado": self.destacado,
            "categoria": {"slug": self.categoria.slug, "nombre": self.categoria.nombre},
        }


class Pedido(models.Model):
    """Pedido de DEMOSTRACIÓN: no hay pago real. El cliente vive en auth-service,
    por eso se guarda solo su id (sin FK entre bases) y una copia de nombre/email."""

    ESTADO_DEMO = "demostracion"

    numero = models.CharField(max_length=24, unique=True)
    cliente_id = models.CharField(max_length=40, db_index=True)
    cliente_nombre = models.CharField(max_length=120)
    cliente_email = models.EmailField()
    total = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=20, default=ESTADO_DEMO)
    idempotency_key = models.CharField(max_length=64, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        constraints = [
            models.UniqueConstraint(fields=["cliente_id", "idempotency_key"],
                                    condition=~models.Q(idempotency_key=""),
                                    name="pedido_idempotencia_por_cliente"),
        ]

    def to_dict(self):
        return {
            "numero": self.numero,
            "estado": self.estado,
            "total": str(self.total),
            "moneda": "PEN",
            "creado": self.creado.isoformat(),
            "cliente": {"nombre": self.cliente_nombre, "email": self.cliente_email},
            "items": [i.to_dict() for i in self.items.all()],
            "nota": "Pedido de demostración: no se realizó ningún cobro.",
        }


class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    nombre = models.CharField(max_length=120)
    precio_unitario = models.DecimalField(max_digits=8, decimal_places=2)
    cantidad = models.PositiveIntegerField()

    def to_dict(self):
        return {"producto_id": self.producto_id, "nombre": self.nombre,
                "precio_unitario": str(self.precio_unitario), "cantidad": self.cantidad,
                "subtotal": str(self.precio_unitario * self.cantidad)}
