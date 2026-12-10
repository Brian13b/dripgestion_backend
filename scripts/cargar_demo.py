"""
Carga datos de fantasía de una distribuidora mediana a través de la API.

Crea/completa: equipo, envases, productos, ~60 clientes (renombra los "Cliente N" de
prueba), rutas por zona, turnos para los próximos 3 meses y entregas/cobros de HOY.

Se puede volver a ejecutar: lo que ya existe se reutiliza y no se duplica.
OJO: las entregas y cobros NO se pueden borrar (queda el historial). Para omitirlos
usá --sin-movimientos.

Las contraseñas se piden por teclado y no se guardan ni se muestran.
"""
import argparse
import getpass
import json
import os
import random
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

API_POR_DEFECTO = "https://dripgestionbackend-production.up.railway.app/api/v1"

EQUIPO = [
    # usuario, nombre, rol
    ("maria.fernandez", "María Fernández", "admin"),
    ("carlos.benitez", "Carlos Benítez", "repartidor"),
    ("diego.rios", "Diego Ríos", "repartidor"),
    ("lucas.medina", "Lucas Medina", "repartidor"),
    ("sofia.aguirre", "Sofía Aguirre", "repartidor"),
    ("matias.sosa", "Matías Sosa", "repartidor"),
    ("nahuel.ortiz", "Nahuel Ortiz", "repartidor"),
]

ENVASES = [
    # codigo, nombre, valor de reposición
    ("BIDON_20L", "Bidon 20L", 9500),
    ("BIDON_12L", "Bidón 12L", 7200),
    ("SIFON_15", "Sifón 1,5L", 4800),
    ("CAJON_SODA", "Cajón plástico x6", 8500),
    ("DISPENSER", "Dispenser frío/calor", 145000),
]

PRODUCTOS = [
    # codigo, nombre, precio, unidad, envase (None = descartable)
    ("BIDON_20L", "Bidon 20L", 4500, "unidad", "BIDON_20L"),
    ("AGUA_12L", "Agua 12L", 3200, "unidad", "BIDON_12L"),
    ("SODA_SIFON", "Soda en sifón 1,5L", 1100, "unidad", "SIFON_15"),
    ("SODA_CAJON", "Cajón de soda x6", 5900, "cajon", "CAJON_SODA"),
    ("DISP_ALQ", "Alquiler dispenser frío/calor (mes)", 16000, "unidad", "DISPENSER"),
    ("AGUA_2L_P6", "Agua mineral 2L x6", 5400, "pack", None),
    ("AGUA_500_P12", "Agua mineral 500ml x12", 6200, "pack", None),
    ("AGUA_GAS_P6", "Agua con gas 1,5L x6", 5600, "pack", None),
    ("COLA_225_P6", "Gaseosa cola 2,25L x6", 14500, "pack", None),
    ("JUGO_1L", "Jugo concentrado 1L", 3800, "unidad", None),
    ("HIELO_4KG", "Hielo en bolsa 4kg", 2600, "unidad", None),
    ("VASOS_100", "Vasos descartables x100", 2100, "pack", None),
    ("BOMBA", "Bomba manual para bidón", 6900, "unidad", None),
    ("DISP_PLAST", "Dispenser plástico de mesa", 8500, "unidad", None),
]

# zona -> [(nombre, dirección, condición IVA)]
CF, MO, RI, EX = "Consumidor Final", "Monotributista", "Responsable Inscripto", "Exento"
CLIENTES = {
    "Centro": [
        ("Kiosco La Esquina", "25 de Mayo 210", MO), ("Estudio Contable Ledesma", "Buenos Aires 342", RI),
        ("Panadería San Cayetano", "Urquiza 1145", MO), ("Farmacia del Águila", "San Martín 860", RI),
        ("Café Plaza", "Monte Caseros 95", MO), ("Consultorios Santa Clara", "Italia 415", RI),
        ("Librería El Ateneo", "Peatonal San Martín 1020", MO), ("Familia Godoy", "Corrientes 455", CF),
        ("Inmobiliaria Paraná Hogar", "Córdoba 389", RI), ("Peluquería Estilo", "La Paz 261", MO),
        ("Colegio San Martín", "España 150", EX),
    ],
    "Parque Urquiza": [
        ("Gimnasio Cuerpo Activo", "Alameda de la Federación 530", MO), ("Hotel Mirador del Río", "Güemes 975", RI),
        ("Parador La Costanera", "Av. Laurencena 1400", RI), ("Familia Villanueva", "Liniers 342", CF),
        ("Familia Acosta", "Los Vascos 118", CF), ("Club Náutico Barranca", "Av. Estrada 2100", EX),
        ("Heladería Polar", "Salta 620", MO), ("Familia Quiroga", "Mitre 233", CF),
        ("Jardín Rayito de Sol", "Villaguay 410", EX), ("Rotisería Don Pepe", "Santa Fe 540", MO),
    ],
    "Thompson": [
        ("Autoservicio El Trébol", "Av. Zanni 1850", RI), ("Taller Mecánico Ferreyra", "Av. Almafuerte 1320", MO),
        ("Carnicería Los Hermanos", "Gdor. Maya 640", MO), ("Familia Cabrera", "Pronunciamiento 785", CF),
        ("Corralón Del Sur", "Av. Ramírez 3900", RI), ("Despensa Doña Rosa", "Larramendi 1210", MO),
        ("Familia Benavídez", "Blas Parera 455", CF), ("Vivero Las Lilas", "Av. Zanni 2480", MO),
        ("Lubricentro Ruta 12", "Av. Almafuerte 2750", MO), ("Comedor Manos Unidas", "Soldado Bordón 330", EX),
    ],
    "San Agustín": [
        ("Minimercado La Familia", "Av. Don Bosco 1520", MO), ("Familia Maidana", "Crisólogo Larralde 640", CF),
        ("Forrajería El Gaucho", "Ameghino 2250", MO), ("Familia Escobar", "Selva de Montiel 890", CF),
        ("Escuela N° 188", "Miguel David 1100", EX), ("Kiosco 24 Horas", "Av. de las Américas 2900", MO),
        ("Familia Leguizamón", "Courreges 515", CF), ("Ferretería Avenida", "Av. de las Américas 3350", RI),
        ("Pizzería La Nonna", "Don Bosco 1990", MO), ("Familia Romero", "Tibiletti 470", CF),
    ],
    "Oro Verde": [
        ("Supermercado Oro Verde", "Los Zorzales 155", RI), ("Residencia Universitaria UNER", "Ruta 11 km 10", EX),
        ("Familia Schneider", "Los Cardenales 320", CF), ("Complejo Cabañas del Monte", "Los Ceibos 780", RI),
        ("Veterinaria Huellas", "Av. Los Pinos 410", MO), ("Familia Kloster", "Las Calandrias 95", CF),
        ("Laboratorio Biotec", "Los Jacarandáes 1250", RI), ("Familia Heinze", "Los Aromos 530", CF),
        ("Parrilla El Quincho", "Ruta 11 km 11", MO),
    ],
    "San Benito": [
        ("Distribuidora de Pan Don Luis", "Av. Friuli 1420", MO), ("Familia Franco", "San Martín 2210", CF),
        ("Metalúrgica San Benito", "Parque Industrial lote 14", RI), ("Familia Ojeda", "Belgrano 760", CF),
        ("Centro de Salud La Loma", "Entre Ríos 340", EX), ("Almacén Los Primos", "Av. Friuli 2380", MO),
        ("Familia Zapata", "Sarmiento 1180", CF), ("Estación de Servicio Km 8", "Ruta 18 km 8", RI),
        ("Gomería El Rápido", "Av. Friuli 3100", MO),
    ],
}

OBSERVACIONES = [
    "Tocar timbre, portón negro", "Entregar por la puerta lateral", "Solo por la mañana",
    "Dejar en recepción", "Paga los viernes", "Cuidado con el perro", "Pedir factura A",
    "Llamar antes de pasar",
]

# nombre, zona, día (0 = lunes), conductor, ayudante, desde, hasta
RUTAS = [
    ("Centro - Lunes", "Centro", 0, "carlos.benitez", "nahuel.ortiz", "08:00", "13:00"),
    ("Parque Urquiza - Martes", "Parque Urquiza", 1, "diego.rios", "matias.sosa", "08:00", "12:30"),
    ("Thompson - Miércoles", "Thompson", 2, "lucas.medina", "nahuel.ortiz", "08:30", "13:30"),
    ("San Agustín - Jueves", "San Agustín", 3, "sofia.aguirre", "matias.sosa", "08:00", "13:00"),
    ("Oro Verde - Viernes", "Oro Verde", 4, "carlos.benitez", "nahuel.ortiz", "14:00", "18:30"),
    ("San Benito - Sábado", "San Benito", 5, "diego.rios", "lucas.medina", "08:00", "12:00"),
]


class ErrorApi(Exception):
    def __init__(self, status, detalle):
        super().__init__(f"HTTP {status}: {detalle}")
        self.status = status


class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.headers = {}
        self.errores = []

    def pedir(self, metodo, ruta, cuerpo=None, form=None, headers=None, reintentos=3):
        data, h = None, {**self.headers, **(headers or {})}
        if cuerpo is not None:
            data, h["Content-Type"] = json.dumps(cuerpo).encode(), "application/json"
        if form is not None:
            data, h["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
        req = urllib.request.Request(self.base + ruta, data=data, headers=h, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=40) as res:
                return json.loads(res.read() or "null")
        except urllib.error.HTTPError as e:
            if e.code == 429 and reintentos:
                print("  límite de pedidos: espero 60 s…")
                time.sleep(60)
                return self.pedir(metodo, ruta, cuerpo, form, headers, reintentos - 1)
            raise ErrorApi(e.code, e.read().decode(errors="replace")[:300]) from None

    def intentar(self, que, *args, **kwargs):
        """Un error en un ítem se informa y no corta la carga."""
        try:
            return self.pedir(*args, **kwargs)
        except ErrorApi as e:
            self.errores.append(f"{que}: {e}")
            print(f"  ! {que}: {e}")
            return None

    def clientes(self):
        items, skip = [], 0
        while True:
            pagina = self.pedir("GET", f"/clientes?skip={skip}&limit=100")
            items += pagina["items"]
            skip += 100
            if skip >= pagina["total"]:
                return items


def cuit_ficticio(rng, prefijo):
    while True:
        base = f"{prefijo}{rng.randrange(10**7, 10**8)}"
        resto = 11 - sum(int(d) * p for d, p in zip(base, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
        if resto != 10:
            return base + str(0 if resto == 11 else resto)


def cargar_equipo(api, password):
    existentes = {u["username"]: u for u in api.pedir("GET", "/users")}
    nuevos = 0
    for usuario, nombre, rol in EQUIPO:
        if usuario in existentes:
            continue
        creado = api.intentar(f"usuario {usuario}", "POST", "/users",
                              {"username": usuario, "full_name": nombre, "role": rol, "password": password})
        if creado:
            existentes[usuario] = creado
            nuevos += 1
    print(f"Equipo: {nuevos} usuarios nuevos")
    return existentes


def cargar_catalogo(api):
    def indice(lista):
        return {x["codigo"].upper(): x for x in lista} | {"nombre:" + x["nombre"].lower(): x for x in lista}

    envases = indice(api.pedir("GET", "/productos/tipos-envase"))
    ids_envase = {}
    for codigo, nombre, valor in ENVASES:
        envase = envases.get(codigo) or envases.get("nombre:" + nombre.lower()) or api.intentar(
            f"envase {codigo}", "POST", "/productos/tipos-envase",
            {"codigo": codigo, "nombre": nombre, "valor_reposicion": valor})
        if envase:
            ids_envase[codigo] = envase["id"]

    productos = indice(api.pedir("GET", "/productos"))
    cargados = []
    for codigo, nombre, precio, unidad, envase in PRODUCTOS:
        producto = productos.get(codigo) or productos.get("nombre:" + nombre.lower())
        if not producto:
            if envase and envase not in ids_envase:
                continue
            producto = api.intentar(f"producto {codigo}", "POST", "/productos", {
                "codigo": codigo, "nombre": nombre, "precio_actual": precio, "unidad_medida": unidad,
                "es_retornable": envase is not None, "tipo_envase_id": ids_envase.get(envase)})
        if producto:
            cargados.append(producto)
    print(f"Catálogo: {len(ids_envase)} envases y {len(cargados)} productos disponibles")
    return {p["codigo"].upper(): p for p in cargados}


def cargar_clientes(api, rng):
    existentes = api.clientes()
    por_nombre = {c["nombre_negocio"]: c for c in existentes}
    telefonos = {c.get("telefono") for c in existentes}
    # Los clientes de prueba "Cliente 1", "Cliente 2"… se renombran (conservan teléfono, PIN y saldo).
    de_prueba = sorted(
        (c for c in existentes if c["nombre_negocio"].startswith("Cliente ") and c["nombre_negocio"][8:].isdigit()),
        key=lambda c: int(c["nombre_negocio"][8:]))

    por_zona, nuevos, renombrados, n = {z: [] for z in CLIENTES}, 0, 0, 0
    zonas = list(CLIENTES)
    # Se intercalan las zonas para repartir los renombrados entre todas.
    for i in range(max(len(v) for v in CLIENTES.values())):
        for zona in zonas:
            if i >= len(CLIENTES[zona]):
                continue
            nombre, direccion, iva = CLIENTES[zona][i]
            n += 1
            datos = {"nombre_negocio": nombre, "direccion": direccion, "zona": zona, "condicion_iva": iva}
            if iva != CF:
                datos["cuit"] = cuit_ficticio(rng, "30" if iva in (RI, EX) else "20")
            if rng.random() < 0.3:
                datos["observaciones"] = rng.choice(OBSERVACIONES)

            cliente = por_nombre.get(nombre)
            if not cliente and de_prueba:
                viejo = de_prueba.pop(0)
                cliente = api.intentar(f"renombrar {viejo['nombre_negocio']}", "PUT", f"/clientes/{viejo['id']}", datos)
                renombrados += bool(cliente)
            elif not cliente:
                telefono = f"343400{n:04d}"
                if telefono in telefonos:
                    api.errores.append(f"{nombre}: el teléfono {telefono} ya está en uso")
                    continue
                pin = str(1000 + secrets.randbelow(9000))
                cliente = api.intentar(f"cliente {nombre}", "POST", "/clientes",
                                       {**datos, "telefono": telefono, "pin_acceso": pin})
                nuevos += bool(cliente)
            if cliente:
                por_zona[zona].append(cliente)
    print(f"Clientes: {nuevos} nuevos, {renombrados} renombrados")
    return por_zona


def cargar_rutas(api, por_zona, equipo):
    existentes = {r["nombre"]: r for r in api.pedir("GET", "/logistica/recorridos")}
    rutas, nuevas = [], 0
    for nombre, zona, dia, conductor, ayudante, desde, hasta in RUTAS:
        ruta = existentes.get(nombre)
        if not ruta:
            ruta = api.intentar(f"ruta {nombre}", "POST", "/logistica/recorridos", {
                "nombre": nombre, "dia_semana": dia,
                "repartidor_id": equipo.get(conductor, {}).get("id"),
                "clientes_orden": [c["id"] for c in por_zona[zona]]})
            nuevas += bool(ruta)
        if ruta:
            rutas.append((ruta, dia, conductor, ayudante, desde, hasta))
    print(f"Rutas: {nuevas} nuevas")
    return rutas


def programar(api, rutas, equipo):
    hoy, total = date.today(), 0
    for ruta, dia, conductor, ayudante, desde, hasta in rutas:
        if conductor not in equipo or ayudante not in equipo:
            continue
        res = api.intentar(f"turnos {ruta['nombre']}", "POST", "/logistica/turnos/programar", {
            "recorrido_id": ruta["id"], "dias_semana": [dia],
            "fecha_desde": hoy.isoformat(), "fecha_hasta": (hoy + timedelta(days=90)).isoformat(),
            "hora_desde": desde, "hora_hasta": hasta,
            "repartidores": [{"user_id": equipo[conductor]["id"], "rol": "conductor"},
                             {"user_id": equipo[ayudante]["id"], "rol": "ayudante"}]})
        total += res["creados"] if res else 0
    print(f"Calendario: {total} turnos programados (próximos 3 meses)")


def registrar_dia(api, rng, rutas, productos):
    """Entregas y cobros de hoy: sobre todo la ruta del día y algunas de las demás."""
    hoy = date.today().weekday()
    entregas = cobros = 0
    habituales = [p for c, p in productos.items() if c in
                  ("BIDON_20L", "AGUA_12L", "SODA_SIFON", "SODA_CAJON")]
    extras = [p for c, p in productos.items() if c in
              ("AGUA_2L_P6", "AGUA_500_P12", "COLA_225_P6", "HIELO_4KG", "VASOS_100")]
    if not habituales:
        return
    for ruta, dia, *_ in rutas:
        ids = ruta["clientes_orden"]
        for cliente_id in ids[: 8 if dia == hoy else 4]:
            principal = rng.choice(habituales)
            cantidad = rng.randint(2, 6)
            devuelto = rng.randint(0, cantidad - 1)
            detalles = {str(principal["id"]): {"entregado": cantidad, "devuelto": devuelto}}
            total = principal["precio_actual"] * cantidad
            if extras and rng.random() < 0.35:
                extra = rng.choice(extras)
                detalles[str(extra["id"])] = {"entregado": 1, "devuelto": 0}
                total += extra["precio_actual"]
            metodo = rng.choices(["efectivo", "transferencia", "cta_corriente"], [5, 3, 3])[0]
            if metodo == "cta_corriente":
                cobrado = 0
            else:
                cobrado = total if rng.random() < 0.8 else round(total * 0.5, -2)
            ok = api.intentar(f"entrega cliente {cliente_id}", "POST", "/logistica/movimientos", {
                "cliente_id": cliente_id, "recorrido_id": ruta["id"], "detalles": detalles,
                "monto_total": total, "monto_cobrado": cobrado, "metodo_pago": metodo,
            }, headers={"Idempotency-Key": f"demo-entrega-{cliente_id}"})
            entregas += bool(ok)
            # Algunos pagan algo a cuenta; un par queda con saldo a favor.
            if ok and rng.random() < 0.2:
                monto = max(total - cobrado, 0) / 2 or 3000
                pago = api.intentar(f"cobro cliente {cliente_id}", "POST", f"/logistica/movimientos/pago/{cliente_id}", {
                    "monto": round(monto, 2), "metodo_pago": rng.choice(["efectivo", "transferencia"]),
                    "observacion": "Pago a cuenta",
                }, headers={"Idempotency-Key": f"demo-cobro-{cliente_id}"})
                cobros += bool(pago)
    print(f"Hoy: {entregas} entregas y {cobros} cobros cargados (repetir no los duplica)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api", default=API_POR_DEFECTO)
    p.add_argument("--subdominio", default="distribuidoraelsol")
    p.add_argument("--usuario", default="admin_elsol", help="administrador de la empresa")
    p.add_argument("--sin-movimientos", action="store_true", help="no registrar entregas ni cobros")
    p.add_argument("--si", action="store_true", help="no pedir confirmación")
    args = p.parse_args()

    api = Api(args.api)
    empresa = api.pedir("GET", f"/tenants/info/{args.subdominio}")
    print(f"Destino: {empresa['nombre']} (id {empresa['id']}) en {api.base}")
    if not args.si and input("Escribí CARGAR para continuar: ").strip() != "CARGAR":
        sys.exit("Cancelado: no se modificó nada.")

    clave_admin = os.environ.get("DEMO_ADMIN_PASSWORD") or getpass.getpass(f"Contraseña de {args.usuario}: ")
    clave_equipo = os.environ.get("DEMO_TEAM_PASSWORD") or getpass.getpass(
        "Contraseña inicial para los usuarios nuevos del equipo (mín. 8): ")
    if len(clave_equipo) < 8:
        sys.exit("La contraseña del equipo debe tener al menos 8 caracteres. No se modificó nada.")

    token = api.pedir("POST", "/auth/login/access-token",
                      form={"username": args.usuario, "password": clave_admin},
                      headers={"X-Tenant-ID": str(empresa["id"])})["access_token"]
    api.headers = {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(empresa["id"])}
    yo = api.pedir("GET", "/auth/me")
    if yo["role"] != "admin" or yo["tenant_id"] != empresa["id"]:
        sys.exit("Ese usuario no es administrador de la empresa. No se modificó nada.")

    rng = random.Random(2026)
    equipo = cargar_equipo(api, clave_equipo)
    productos = cargar_catalogo(api)
    por_zona = cargar_clientes(api, rng)
    rutas = cargar_rutas(api, por_zona, equipo)
    programar(api, rutas, equipo)
    if not args.sin_movimientos:
        registrar_dia(api, rng, rutas, productos)

    print(f"\nListo. Errores: {len(api.errores)}")
    for e in api.errores:
        print("  -", e)
    sys.exit(1 if api.errores else 0)


if __name__ == "__main__":
    try:
        main()
    except ErrorApi as e:
        sys.exit(f"La API respondió un error y se detuvo la carga: {e}")
