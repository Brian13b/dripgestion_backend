"""Genera el par de claves VAPID para los avisos push.

Uso:  python scripts/generar_claves_vapid.py

Imprime las dos lineas para cargar como variables de entorno en el servidor (Railway) y en el
`.env` local. La clave privada es un secreto: no se sube al repositorio ni se comparte. Si se
cambia, todos los dispositivos suscriptos tienen que volver a activar los avisos.
"""
import base64

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01


def _b64url(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


vapid = Vapid01()
vapid.generate_keys()
publica = vapid.public_key.public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
)
privada = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")

print(f"VAPID_PUBLIC_KEY={_b64url(publica)}")
print(f"VAPID_PRIVATE_KEY={_b64url(privada)}")
print("VAPID_SUBJECT=mailto:TU_MAIL_DE_CONTACTO")
