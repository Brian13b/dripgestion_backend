"""
Freno por cuenta a quien intenta adivinar una clave o un PIN.

El límite por IP no alcanza: cambiando de IP se puede seguir probando. Acá se cuentan los intentos
de cada cuenta, vengan de donde vengan. Entrar bien o cambiar la clave pone el contador en cero.
Contrapartida: quien conozca un usuario puede bloquearlo a propósito, a lo sumo por un día.
"""
import logging

from limits import parse

from app.core.limiter import limiter

logger = logging.getLogger(__name__)

# 30 por día: recorrer los 10.000 PIN de 4 dígitos lleva casi un año.
CUPOS = [parse("10 per 15 minute"), parse("30 per day")]


def permitir_intento(cuenta: str) -> bool:
  """Anota un intento y dice si todavía entra en el cupo."""
  if not limiter.enabled:
    return True
  try:
    return all(limiter.limiter.hit(cupo, "login", cuenta) for cupo in CUPOS)
  except Exception:
    # Si Redis no responde no se deja a todos afuera (igual que con el límite por IP).
    logger.exception("No se pudo contar el intento de login")
    return True


def liberar(cuenta: str) -> None:
  try:
    for cupo in CUPOS:
      limiter.limiter.clear(cupo, "login", cuenta)
  except Exception:
    logger.exception("No se pudo reiniciar el contador de intentos")


def de_usuario(user_id: int) -> str:
  return f"u{user_id}"
