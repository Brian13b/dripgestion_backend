"""
Validadores de formato compartidos por schemas y servicios.

Se aplican a lo que ENTRA. Los schemas de respuesta no los usan, para que un dato
viejo que no cumpla el formato se pueda seguir leyendo y corrigiendo.
"""
import re

# Etiqueta DNS: minúsculas, números y guiones internos, hasta 63 caracteres.
_SUBDOMINIO = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_COLOR_HEX = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
# Lista de familias tipográficas CSS, con o sin comillas: "'Inter', sans-serif".
_FAMILIA = r"""(?:'[A-Za-z0-9 _-]+'|"[A-Za-z0-9 _-]+"|[A-Za-z][A-Za-z0-9 _-]*)"""
_FUENTE = re.compile(rf"{_FAMILIA}(?:\s*,\s*{_FAMILIA})*")
_PIN = re.compile(r"[0-9]{4,8}")
_PESOS_CUIT = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def validar_subdominio(valor: str) -> str:
  """`valor` ya normalizado (minúsculas y sin espacios en los extremos)."""
  if not _SUBDOMINIO.fullmatch(valor):
    raise ValueError(
        "Subdominio inválido: usá hasta 63 letras, números o guiones, "
        "sin empezar ni terminar con guion"
    )
  return valor


def validar_color(valor: str) -> str:
  if not _COLOR_HEX.fullmatch(valor):
    raise ValueError("Color inválido: usá el formato #RRGGBB")
  return valor


def validar_fuente(valor: str) -> str:
  if len(valor) > 100 or not _FUENTE.fullmatch(valor):
    raise ValueError("Tipografía inválida")
  return valor


def validar_pin(valor: str) -> str:
  if not _PIN.fullmatch(valor):
    raise ValueError("El PIN debe tener de 4 a 8 dígitos")
  return valor


def normalizar_cuit(valor: str) -> str:
  """Quita guiones y espacios y verifica largo y dígito verificador."""
  cuit = re.sub(r"[\s-]", "", valor)
  if not re.fullmatch(r"[0-9]{11}", cuit):
    raise ValueError("El CUIT debe tener 11 dígitos")
  resto = 11 - sum(int(d) * p for d, p in zip(cuit, _PESOS_CUIT)) % 11
  verificador = 0 if resto == 11 else resto
  # resto 10 no es un verificador posible: ese CUIT no existe.
  if verificador != int(cuit[10]):
    raise ValueError("CUIT inválido: el dígito verificador no coincide")
  return cuit


def validar_password(valor: str) -> str:
  """BUG-13. El tope es el de bcrypt, que solo mira los primeros 72 bytes."""
  if len(valor) < 8 or not valor.strip():
    raise ValueError("La contraseña debe tener al menos 8 caracteres")
  if len(valor.encode("utf-8")) > 72:
    raise ValueError("La contraseña es demasiado larga (máximo 72 caracteres)")
  return valor
