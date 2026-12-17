"""Validacion de imagenes subidas y URLs de miniatura (Cloudinary)."""
from typing import Optional

from fastapi import UploadFile

MAX_IMAGEN = 5 * 1024 * 1024  # 5 MB (el frontend las reduce antes de subirlas)
FIRMAS = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")  # PNG, JPEG


class ImagenInvalida(ValueError):
  """El archivo no es una imagen aceptable (HTTP 400/413 en el controller)."""

  def __init__(self, mensaje: str, status: int = 400):
    super().__init__(mensaje)
    self.status = status


def _es_webp(cabecera: bytes) -> bool:
  return cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WEBP"


def validar_imagen(archivo: UploadFile) -> None:
  """Comprueba tamano, firma real del archivo (no solo la extension) y content-type."""
  archivo.file.seek(0, 2)
  tamano = archivo.file.tell()
  archivo.file.seek(0)
  if tamano > MAX_IMAGEN:
    raise ImagenInvalida("El archivo es demasiado grande. Máximo 5MB.", 413)
  cabecera = archivo.file.read(20)
  archivo.file.seek(0)
  if not (any(cabecera.startswith(f) for f in FIRMAS) or _es_webp(cabecera)):
    raise ImagenInvalida("Formato de imagen no válido o archivo corrupto. Solo JPG, PNG o WEBP.")
  if not (archivo.content_type or "").startswith("image/"):
    raise ImagenInvalida("El archivo debe ser una imagen (PNG, JPG, etc.)")


def miniatura(url: Optional[str], lado: int = 160) -> Optional[str]:
  """Version recortada y liviana de la imagen: Cloudinary la genera al pedirla con la transformacion en la URL."""
  if not url or "/upload/" not in url:
    return url
  return url.replace("/upload/", f"/upload/c_fill,w_{lado},h_{lado},q_auto,f_auto/", 1)
