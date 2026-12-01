"""Skill de Alexa para SweepSense («Alexa, abre sweep sense»).

Alexa manda un JSON con lo que entendió (el «intent» y sus «slots»). Esta función lo
lee, manda la orden a la API del robot (POST /api/comando) y responde con el texto
que Alexa dice en voz alta.

Es una función sencilla, sin el SDK de Alexa: lambda_handler(event, context).
Para Alexa-hosted el archivo se tiene que llamar lambda_function.py.
"""
import api_robot

try:
    import config
except ImportError:
    config = None  # falta crear config.py (ver config.ejemplo.py)

# Valores que entiende la API (los mismos de ZONAS y TIPOS en servidor/app.py)
ZONAS = ["completa", "izquierda", "derecha"]
TIPOS = ["aspirar", "aspirar_trapear"]
ZONA_POR_DEFECTO = "completa"
TIPO_POR_DEFECTO = "aspirar"

ZONA_HABLADA = {
    "completa": "toda la zona",
    "izquierda": "el lado izquierdo",
    "derecha": "el lado derecho",
}
TIPO_HABLADO = {
    "aspirar": "solo aspirando",
    "aspirar_trapear": "aspirando y trapeando",
}
MODO_HABLADO = {
    "en_espera": "en espera",
    "limpiando": "limpiando",
    "pausado": "en pausa",
    "regresando": "regresando al punto de inicio",
    "cargando": "cargando",
    "desconectado": "desconectado",
}

# Intent -> (acción de la API, lo que dice Alexa si todo sale bien)
ORDENES_SIMPLES = {
    "PausarIntent": ("pausar", "Listo, pausé el robot."),
    "ReanudarIntent": ("reanudar", "Listo, sigo limpiando."),
    "DetenerIntent": ("detener", "Listo, detuve el robot."),
    "RegresarIntent": ("regresar", "Listo, regreso al punto de inicio."),
}

AYUDA = "Puedes decir: inicia la limpieza, pausa, regresa a la base o cómo está el robot."


# ---------- Respuestas para Alexa ----------

def responder(texto, terminar=True):
    """Arma el JSON de respuesta. terminar=True cierra la sesión (lo más rápido para órdenes)."""
    return {
        "version": "1.0",
        "response": {
            "outputSpeech": {"type": "PlainText", "text": texto},
            "shouldEndSession": terminar,
        },
    }


def respuesta_vacia():
    return {"version": "1.0", "response": {"shouldEndSession": True}}


# ---------- Slots ----------

def leer_slot(intent, nombre, validos, por_defecto):
    """Devuelve (valor, fue_por_defecto).

    Alexa manda lo que dijo el usuario en slot["value"], pero lo útil es el «id» del
    sinónimo que coincidió (resolutions). Solo se confía si el estado es ER_SUCCESS_MATCH.
    """
    slot = (intent.get("slots") or {}).get(nombre) or {}
    resoluciones = (slot.get("resolutions") or {}).get("resolutionsPerAuthority") or []
    for autoridad in resoluciones:
        if (autoridad.get("status") or {}).get("code") != "ER_SUCCESS_MATCH":
            continue
        valores = autoridad.get("values") or []
        if valores:
            identificador = (valores[0].get("value") or {}).get("id")
            if identificador in validos:
                return identificador, False
    return por_defecto, True


# ---------- Mensajes de error en voz ----------

def primera_oracion(texto):
    corte = texto.find(". ")
    if corte != -1:
        texto = texto[:corte + 1]
    texto = texto.strip()
    if texto and texto[-1] not in ".!?":
        texto = texto + "."
    return texto


def texto_de_error(codigo, datos):
    """Convierte la respuesta de error de la API en algo que Alexa pueda decir."""
    mensaje = str(datos.get("error", ""))
    if codigo == 0:
        return "No puedo comunicarme con el robot. Revisa que esté prendido y con internet."
    if codigo in (401, 403, 503):
        return "El robot no aceptó la clave de acceso."
    if codigo == 400:
        return "No entendí esa orden."
    if codigo == 409 and mensaje:
        if "USB" in mensaje or "puente" in mensaje:
            return "El robot no está conectado."
        return primera_oracion(mensaje)
    return "Algo salió mal al hablar con el robot."


# ---------- Hablar con la API ----------

def llamar(metodo, ruta, cuerpo, intent_nombre):
    codigo, datos, milisegundos = api_robot.llamar_api(
        metodo, ruta, cuerpo,
        config.URL_API, config.API_CLAVE, getattr(config, "TIEMPO_LIMITE_S", 3),
    )
    # En el registro (CloudWatch) solo va el intent, el código y el tiempo; nunca la clave
    print("intent=" + intent_nombre + " http=" + str(codigo) + " ms=" + str(milisegundos))
    return codigo, datos


def mandar_orden(intent_nombre, cuerpo, frase_ok):
    cuerpo["origen"] = "alexa"
    codigo, datos = llamar("POST", "/api/comando", cuerpo, intent_nombre)
    if codigo == 200 and datos.get("ok"):
        return responder(frase_ok)
    return responder(texto_de_error(codigo, datos))


def iniciar_limpieza(intent):
    zona, zona_por_defecto = leer_slot(intent, "zona", ZONAS, ZONA_POR_DEFECTO)
    tipo, tipo_por_defecto = leer_slot(intent, "tipo", TIPOS, TIPO_POR_DEFECTO)
    frase = "Listo, empiezo a limpiar " + ZONA_HABLADA[zona] + " " + TIPO_HABLADO[tipo] + "."
    # Si el usuario no dijo zona o tipo, se avisa qué se escogió
    if zona_por_defecto and tipo_por_defecto:
        frase = frase.replace("Listo, empiezo", "Listo, como no dijiste zona ni tipo, empiezo")
    cuerpo = {"accion": "iniciar", "zona": zona, "tipo": tipo}
    return mandar_orden("IniciarLimpiezaIntent", cuerpo, frase)


def decir_estado():
    codigo, datos = llamar("GET", "/api/estado", None, "EstadoIntent")
    if codigo != 200:
        return responder(texto_de_error(codigo, datos))
    if not datos.get("online"):
        return responder("El robot no está conectado.")

    modo = str(datos.get("modo", ""))
    frase = "El robot está " + MODO_HABLADO.get(modo, modo.replace("_", " ")) + "."
    bateria = datos.get("bateria")
    if bateria is not None:
        frase = frase + " La batería está al " + str(round(bateria)) + " por ciento."
    if datos.get("fuga"):
        frase = frase + " Ojo: detecta agua."
    return responder(frase)


# ---------- Entrada de la skill ----------

def lambda_handler(event, context):
    peticion = event.get("request") or {}
    tipo = peticion.get("type")

    if tipo == "LaunchRequest":
        return responder("Hola, soy SweepSense. " + AYUDA, terminar=False)

    if tipo == "SessionEndedRequest":
        return respuesta_vacia()

    if tipo != "IntentRequest":
        return responder("No entendí esa petición.")

    intent = peticion.get("intent") or {}
    nombre = intent.get("name", "")

    # Intents integrados de Alexa
    if nombre == "AMAZON.HelpIntent":
        return responder(AYUDA, terminar=False)
    if nombre in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"):
        # OJO: esto solo cierra la skill; NO detiene el robot (para eso: «detén el robot»)
        return responder("Hasta luego.")
    if nombre == "AMAZON.FallbackIntent":
        return responder("No entendí. Prueba con: inicia la limpieza, pausa o regresa a la base.", terminar=False)

    # Las órdenes necesitan config.py
    if config is None:
        print("Falta config.py (copia config.ejemplo.py y escribe URL_API y API_CLAVE)")
        return responder("La skill no está configurada.")

    if nombre == "IniciarLimpiezaIntent":
        return iniciar_limpieza(intent)
    if nombre in ORDENES_SIMPLES:
        accion, frase_ok = ORDENES_SIMPLES[nombre]
        return mandar_orden(nombre, {"accion": accion}, frase_ok)
    if nombre == "EstadoIntent":
        return decir_estado()

    return responder("No sé hacer eso todavía. " + AYUDA, terminar=False)
