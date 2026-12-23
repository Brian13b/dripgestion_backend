"""Cabeceras de seguridad en todas las respuestas de la API."""

CABECERAS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"strict-transport-security", b"max-age=31536000"),
]


class CabecerasDeSeguridad:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def enviar(mensaje):
            if mensaje["type"] == "http.response.start":
                mensaje["headers"] = [*mensaje.get("headers", []), *CABECERAS]
            await send(mensaje)

        await self.app(scope, receive, enviar)
