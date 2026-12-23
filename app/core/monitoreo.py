"""
Errores del servidor a Sentry. Sin SENTRY_DSN queda apagado.

Se manda el error y dónde ocurrió, no los datos: el cuerpo de un pedido puede traer una clave o un
PIN, y las variables del código, tokens y datos de clientes.
"""
import os

import sentry_sdk


def iniciar(dsn: str, **opciones) -> bool:
  if not dsn:
    return False
  sentry_sdk.init(
      dsn=dsn,
      environment=os.getenv("RAILWAY_ENVIRONMENT_NAME", "local"),
      release=os.getenv("RAILWAY_GIT_COMMIT_SHA"),
      send_default_pii=False,  # sin IP, usuario, cookies ni cabecera Authorization
      max_request_body_size="never",
      include_local_variables=False,
      traces_sample_rate=0,  # solo errores: medir rendimiento consume cuota
      **opciones,
  )
  return True


def marcar_empresa(tenant_id) -> None:
  """Para saber a qué empresa le falló, sin decir quién es la persona."""
  sentry_sdk.set_tag("tenant_id", str(tenant_id))
