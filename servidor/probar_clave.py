"""Prueba la clave de la API (seguridad.py) sin servidor real ni robot.

Uso:   python3 probar_clave.py
Usa una base de datos temporal y una clave de prueba; no toca sweepsense.db.
"""
import os
import sys
import tempfile

CARPETA_TEMP = tempfile.mkdtemp()
os.environ["SWEEPSENSE_DB"] = os.path.join(CARPETA_TEMP, "prueba.db")
os.environ["API_CLAVE"] = "clave-de-prueba"

import app as servidor  # noqa: E402  (se importa después de poner las variables)
import db  # noqa: E402

db.crear()
cliente = servidor.app.test_client()
TUNEL = {"X-Forwarded-For": "1.2.3.4"}

resultados = []


def probar(nombre, codigos_buenos, respuesta):
    paso = respuesta.status_code in codigos_buenos
    resultados.append(paso)
    print(("PASA   " if paso else "FALLA  ") + nombre + f"  (HTTP {respuesta.status_code}, se esperaba {sorted(codigos_buenos)})")


ORDEN = {"accion": "detener", "origen": "alexa"}

# 1 y 2: la red local sigue igual que antes (la app de Carlos)
probar("1. GET /api/estado desde la red local, sin clave", {200}, cliente.get("/api/estado"))
probar("2. POST /api/comando desde la red local, sin clave", {200}, cliente.post("/api/comando", json=ORDEN))

# 3 a 5: por el túnel hace falta la clave
probar("3. GET /api/estado por el túnel, sin clave", {401}, cliente.get("/api/estado", headers=TUNEL))
probar("4. GET /api/estado por el túnel, clave incorrecta", {401},
       cliente.get("/api/estado", headers={**TUNEL, "X-API-Key": "otra"}))
probar("5. GET /api/estado por el túnel, clave correcta", {200},
       cliente.get("/api/estado", headers={**TUNEL, "X-API-Key": "clave-de-prueba"}))

# 6: la orden de Alexa con la clave nunca debe dar 401
probar("6. POST /api/comando con Cf-Connecting-Ip y clave correcta", {200, 409},
       cliente.post("/api/comando", json=ORDEN, headers={"Cf-Connecting-Ip": "1.2.3.4", "X-API-Key": "clave-de-prueba"}))

# 7: sin API_CLAVE configurada, el túnel queda cerrado
del os.environ["API_CLAVE"]
probar("7. Por el túnel y sin API_CLAVE configurada", {503}, cliente.get("/api/estado", headers=TUNEL))
os.environ["API_CLAVE"] = "clave-de-prueba"

# 8: la petición previa del navegador (OPTIONS) no se bloquea
probar("8. OPTIONS /api/comando por el túnel", {200, 204, 404, 405}, cliente.options("/api/comando", headers=TUNEL))

print(f"\n{sum(resultados)} de {len(resultados)} pruebas pasaron.")
sys.exit(0 if all(resultados) else 1)
