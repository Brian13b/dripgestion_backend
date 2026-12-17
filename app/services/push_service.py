"""Avisos push (Web Push con claves VAPID) a los dispositivos de los repartidores.

Sin `VAPID_PUBLIC_KEY` y `VAPID_PRIVATE_KEY` el servicio queda apagado: no falla, no envia nada y
`GET /push/clave` responde que no esta configurado. Los avisos son "mejor esfuerzo": un error al
enviar nunca rompe la operacion que los origino (crear o mover un turno).
"""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Iterable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.push import SuscripcionPush
from app.models.user import User

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")


def configurado() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def clave_publica() -> str | None:
    return settings.VAPID_PUBLIC_KEY if configurado() else None


def suscribir(db: Session, user: User, endpoint: str, p256dh: str, auth: str) -> None:
    """Registra (o reasigna) un dispositivo. Un mismo dispositivo con otra cuenta pasa a la nueva."""
    sus = db.query(SuscripcionPush).filter(SuscripcionPush.endpoint == endpoint).first()
    if sus:
        sus.tenant_id, sus.user_id, sus.p256dh, sus.auth = user.tenant_id, user.id, p256dh, auth
    else:
        db.add(SuscripcionPush(tenant_id=user.tenant_id, user_id=user.id, endpoint=endpoint, p256dh=p256dh, auth=auth))
    db.commit()


def desuscribir(db: Session, user: User, endpoint: str) -> None:
    db.query(SuscripcionPush).filter(
        SuscripcionPush.endpoint == endpoint, SuscripcionPush.user_id == user.id
    ).delete()
    db.commit()


def _enviar(destinos: list[dict], payload: str) -> None:
    """Corre en un hilo aparte. Borra los dispositivos que el servicio push da por muertos (404/410)."""
    from pywebpush import WebPushException, webpush

    muertos = []
    for d in destinos:
        try:
            webpush(
                subscription_info={"endpoint": d["endpoint"], "keys": {"p256dh": d["p256dh"], "auth": d["auth"]}},
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
                ttl=60 * 60 * 12,
                timeout=10,
            )
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                muertos.append(d["endpoint"])
            else:
                log.warning("Push no enviado: %s", e)
        except Exception:  # noqa: BLE001  mejor esfuerzo
            log.exception("Push no enviado")
    if muertos:
        db = SessionLocal()
        try:
            db.query(SuscripcionPush).filter(SuscripcionPush.endpoint.in_(muertos)).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


def avisar(db: Session, tenant_id: int, user_ids: Iterable[int], titulo: str, cuerpo: str, url: str = "/") -> int:
    """Encola un aviso para todos los dispositivos de esos usuarios. Devuelve cuantos dispositivos."""
    ids = set(user_ids)
    if not ids or not configurado():
        return 0
    try:
        subs = db.query(SuscripcionPush).filter(
            SuscripcionPush.tenant_id == tenant_id, SuscripcionPush.user_id.in_(ids)
        ).all()
        destinos = [{"endpoint": s.endpoint, "p256dh": s.p256dh, "auth": s.auth} for s in subs]
        if destinos:
            _pool.submit(_enviar, destinos, json.dumps({"title": titulo, "body": cuerpo, "url": url}))
        return len(destinos)
    except Exception:  # noqa: BLE001  nunca romper la operacion que origino el aviso
        log.exception("No se pudo encolar el aviso push")
        return 0
