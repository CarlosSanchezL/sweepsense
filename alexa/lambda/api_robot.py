"""Habla con la API del robot (la Flask que corre en la Raspberry Pi).

Solo usa la biblioteca estándar de Python, así no hay nada que instalar.
Una sola petición por orden y SIN reintentos: si se reintentara «iniciar»,
la orden podría llegar dos veces.
"""
import json
import time
import urllib.error
import urllib.request

# Solo para las pruebas locales: cabeceras extra (por ejemplo, simular el túnel).
# En la skill real se queda vacío.
CABECERAS_EXTRA = {}


def llamar_api(metodo, ruta, cuerpo, url_base, clave, tiempo_limite):
    """Manda la petición y devuelve (codigo_http, datos, milisegundos).

    codigo_http = 0 significa que no hubo respuesta (sin internet, URL mal escrita,
    el túnel está apagado o se acabó el tiempo).
    datos es un diccionario (vacío si la respuesta no era JSON).
    """
    url = url_base.rstrip("/") + ruta
    datos_envio = None
    if cuerpo is not None:
        datos_envio = json.dumps(cuerpo).encode("utf-8")

    peticion = urllib.request.Request(url, data=datos_envio, method=metodo)
    peticion.add_header("Content-Type", "application/json")
    peticion.add_header("X-API-Key", clave)
    # ngrok muestra una página de advertencia a los navegadores; con esto no estorba
    peticion.add_header("ngrok-skip-browser-warning", "1")
    for nombre, valor in CABECERAS_EXTRA.items():
        peticion.add_header(nombre, valor)

    inicio = time.time()
    try:
        with urllib.request.urlopen(peticion, timeout=tiempo_limite) as respuesta:
            codigo = respuesta.status
            texto = respuesta.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        # La API contestó con un error (400, 401, 409, 503...): su mensaje sí nos sirve
        codigo = e.code
        texto = e.read().decode("utf-8", errors="ignore")
    except Exception as e:
        # URLError, tiempo agotado, DNS, etc. No se imprime la URL completa
        print("api_robot: sin respuesta (" + type(e).__name__ + ")")
        return 0, {}, int((time.time() - inicio) * 1000)

    milisegundos = int((time.time() - inicio) * 1000)
    try:
        datos = json.loads(texto)
        if not isinstance(datos, dict):
            datos = {}
    except ValueError:
        datos = {}
    return codigo, datos, milisegundos
