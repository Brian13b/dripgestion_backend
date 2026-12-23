"""Errores de negocio compartidos por los servicios; los controllers los traducen a HTTP."""


class PermisoDenegado(ValueError):
  """El usuario no puede operar sobre ese recurso (HTTP 403)."""


class NoEncontrado(ValueError):
  """El recurso no existe en la empresa del usuario (HTTP 404)."""


class Conflicto(ValueError):
  """La operación choca con algo ya existente (HTTP 409)."""


class ErrorInterno(Exception):
  """Fallo inesperado ya registrado en el log (HTTP 500). El mensaje es apto para el cliente.

  No hereda de ValueError: no es un error de negocio ni debe responderse como tal.
  """


class DemasiadosIntentos(Exception):
    """Se agotó el cupo de intentos de una cuenta."""
