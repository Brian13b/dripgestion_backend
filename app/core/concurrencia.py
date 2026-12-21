"""
No atender a la vez más solicitudes que conexiones tiene el pool.

Cada solicitud toma una conexión al validar al usuario y la retiene mientras espera un hilo para
el endpoint. Si entran más solicitudes que conexiones, los hilos quedan esperando una conexión y
quienes las tienen esperan un hilo: el servidor se traba entero. Las que sobran esperan acá, sin
ocupar ni hilo ni conexión.
"""
import asyncio

from starlette.responses import JSONResponse

# No pasan por la fila: el monitor de Railway tiene que poder ver si el servidor responde.
SIN_LIMITE = {"/", "/health"}


class LimiteConcurrencia:
  def __init__(self, app, limite: int, espera: float):
    self.app = app
    self.espera = espera
    self.lugares = asyncio.Semaphore(limite)

  async def __call__(self, scope, receive, send):
    if scope["type"] != "http" or scope["path"] in SIN_LIMITE:
      return await self.app(scope, receive, send)
    try:
      await asyncio.wait_for(self.lugares.acquire(), self.espera)
    except asyncio.TimeoutError:
      ocupado = JSONResponse(
          {"detail": "El servidor está muy ocupado. Probá de nuevo en unos segundos."},
          status_code=503, headers={"Retry-After": "5"},
      )
      return await ocupado(scope, receive, send)
    try:
      await self.app(scope, receive, send)
    finally:
      self.lugares.release()
