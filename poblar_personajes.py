import os
from pathlib import Path
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'juego.settings')
django.setup()

from django.contrib.auth import get_user_model
from backend.models import Personaje, PersonajeSeleccionado

BASE_DIR = Path(__file__).resolve().parent

PERSONAJES = {
    "Isaac": "Isaac.png",
    "Rei": "Rei.png",
    "Knucles": "Knucles.png",
}

for nombre, archivo in PERSONAJES.items():
    if not (BASE_DIR / "static" / archivo).exists():
        raise FileNotFoundError(f"Falta static/{archivo}")

    Personaje.objects.update_or_create(
        nombre=nombre,
        defaults={
            "x": 50,
            "y": 50,
            "velocidad": 20,
            "imagen": (Path("static") / archivo).as_posix(),
        },
    )

if not PersonajeSeleccionado.objects.exists():
    PersonajeSeleccionado.objects.create(seleccionado=Personaje.objects.first())

User = get_user_model()
usuario, _ = User.objects.get_or_create(username="admin")
usuario.is_staff = True
usuario.is_superuser = True
usuario.set_password("1234")
usuario.save()
