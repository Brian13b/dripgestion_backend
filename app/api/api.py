from fastapi import APIRouter
from app.api.controllers import auth, clientes, logistica, dashboard, productos, portal, tenants, users, equipos, pedidos, push, stock, suscripciones

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(clientes.router, prefix="/clientes", tags=["clientes"])
api_router.include_router(logistica.router, prefix="/logistica", tags=["logistica"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(productos.router, prefix="/productos", tags=["productos"])
api_router.include_router(portal.router, prefix="/portal", tags=["portal"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["Branding / Tenants"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(equipos.router, prefix="/equipos", tags=["equipos"])
api_router.include_router(pedidos.router, prefix="/pedidos", tags=["pedidos"])
api_router.include_router(push.router, prefix="/push", tags=["push"])
api_router.include_router(stock.router, prefix="/stock", tags=["stock"])
api_router.include_router(suscripciones.router_planes, prefix="/planes", tags=["planes"])
api_router.include_router(suscripciones.router, prefix="/suscripciones", tags=["suscripciones"])
