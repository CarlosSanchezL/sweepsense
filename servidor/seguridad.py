"""Clave de la API para las peticiones que llegan por el túnel (Alexa).

Idea: dentro de la red del robot (la app de Carlos) no se pide clave, como siempre.
Pero si la API se abre a internet con un túnel (ngrok), cualquiera que encuentre la
URL podría mandar «iniciar». Por eso, a las peticiones que vienen del túnel se les
exige la cabecera  X-API-Key  con la clave que está en servidor/.env (API_CLAVE).

¿Cómo sabemos que una petición viene del túnel? ngrok (y Cloudflare) le agregan
cabeceras como X-Forwarded-For. Una petición de la red local no las trae.
"""
import hmac
import os

from flask import jsonify, request

# Si llega cualquiera de estas cabeceras, la petición pasó por un túnel
CABECERAS_TUNEL = ("X-Forwarded-For", "Cf-Connecting-Ip", "Cf-Ray")


def leer_env():
    """Lee servidor/.env (líneas NOMBRE=valor) sin pisar las variables que ya existan."""
    ruta = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8") as archivo:
        for linea in archivo:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            nombre, valor = linea.split("=", 1)
            os.environ.setdefault(nombre.strip(), valor.strip())


leer_env()


def viene_del_tunel():
    for cabecera in CABECERAS_TUNEL:
        if request.headers.get(cabecera):
            return True
    return False


def revisar_clave():
    """Se llama antes de cada petición. Si devuelve algo, Flask responde eso y no sigue."""
    if not request.path.startswith("/api/") or request.method == "OPTIONS":
        return None
    if not viene_del_tunel():
        return None  # red local: sin clave

    clave_correcta = os.environ.get("API_CLAVE", "")
    if not clave_correcta:
        # Mejor cerrado que abierto: sin clave configurada no se acepta tráfico del túnel
        return jsonify({"error": "La API no tiene clave configurada; no se acepta tráfico del túnel."}), 503

    clave_recibida = request.headers.get("X-API-Key", "")
    if not hmac.compare_digest(clave_recibida.encode(), clave_correcta.encode()):
        return jsonify({"error": "Clave inválida"}), 401
    return None
