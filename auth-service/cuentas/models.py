from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("El email es obligatorio")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)


class Usuario(AbstractUser):
    """Cliente de la tienda. El email es el identificador de acceso."""

    username = None
    email = models.EmailField("email", unique=True)
    nombre = models.CharField("nombre completo", max_length=120)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nombre"]

    objects = UsuarioManager()

    class Meta:
        db_table = "cuentas_usuario"
        verbose_name = "usuario"

    def to_public_dict(self):
        return {
            "id": self.pk,
            "email": self.email,
            "nombre": self.nombre,
            "fecha_registro": self.date_joined.isoformat(),
        }
