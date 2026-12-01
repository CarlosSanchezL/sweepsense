"""Prueba la skill SIN Alexa: este script hace de Alexa y le manda a lambda_handler
los mismos JSON que mandaría Alexa.

Uso (desde la carpeta alexa/):
    python3 probar_skill_local.py               # Modo A: API falsa, sin red (rápido)
    python3 probar_skill_local.py --simulador   # Modo A y además Modo B: API de verdad + robot simulado

Modo B levanta servidor/app.py (puerto 5051) y servidor/puente_robot.py --simular con una
base de datos temporal. NO toca el robot real ni sweepsense.db.
Al final dice cuántas pruebas pasaron y sale con código 1 si alguna falló.
"""
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
SERVIDOR = os.path.join(AQUI, "..", "servidor")
sys.path.insert(0, os.path.join(AQUI, "lambda"))

import api_robot  # noqa: E402
import lambda_function as skill  # noqa: E402


class ConfigPrueba:
    URL_API = "http://127.0.0.1:5051"
    API_CLAVE = "clave-de-prueba"
    TIEMPO_LIMITE_S = 3


resultados = []


def anotar(nombre, ok, detalle=""):
    resultados.append(ok)
    print(("PASA   " if ok else "FALLA  ") + nombre + ("   -> " + detalle if detalle and not ok else ""))


# ---------- Constructores de peticiones de Alexa ----------

def sobre(peticion):
    return {"version": "1.0", "session": {"new": True}, "context": {}, "request": peticion}


def pedir_intent(nombre, slots=None):
    return sobre({"type": "IntentRequest", "intent": {"name": nombre, "slots": slots or {}}})


def slot(nombre, dicho, id_canonico=None, estado="ER_SUCCESS_MATCH"):
    """Un slot como lo manda Alexa: lo que dijo el usuario y, si coincidió, el id del sinónimo."""
    s = {"name": nombre, "value": dicho}
    if id_canonico is not None:
        s["resolutions"] = {"resolutionsPerAuthority": [{
            "authority": "amzn1.er-authority.test",
            "status": {"code": estado},
            "values": [{"value": {"name": dicho, "id": id_canonico}}],
        }]}
    else:
        s["resolutions"] = {"resolutionsPerAuthority": [{
            "authority": "amzn1.er-authority.test", "status": {"code": "ER_SUCCESS_NO_MATCH"}}]}
    return s


def voz(respuesta):
    return respuesta["response"].get("outputSpeech", {}).get("text", "")


def termina(respuesta):
    return respuesta["response"].get("shouldEndSession")


# ---------- API falsa (Modo A) ----------

llamadas = []
guardada = api_robot.llamar_api


def api_falsa(codigo, datos):
    def falsa(metodo, ruta, cuerpo, url_base, clave, tiempo_limite):
        llamadas.append((metodo, ruta, cuerpo))
        return codigo, datos, 5
    return falsa


def correr(evento, codigo=200, datos=None):
    """Corre lambda_handler con una API falsa que contesta (codigo, datos)."""
    del llamadas[:]
    api_robot.llamar_api = api_falsa(codigo, datos if datos is not None else {"ok": True})
    skill.config = ConfigPrueba
    try:
        return skill.lambda_handler(evento, None)
    finally:
        api_robot.llamar_api = guardada


def modo_a():
    print("\n== Modo A: API falsa ==")

    r = correr(sobre({"type": "LaunchRequest"}))
    anotar("1. LaunchRequest: saludo y la sesión sigue abierta", "SweepSense" in voz(r) and termina(r) is False)

    r = correr(pedir_intent("IniciarLimpiezaIntent"))
    ok = llamadas[0][2] == {"accion": "iniciar", "zona": "completa", "tipo": "aspirar", "origen": "alexa"}
    anotar("2. Iniciar sin slots: usa completa y aspirar y lo avisa", ok and "no dijiste" in voz(r), voz(r))

    r = correr(pedir_intent("IniciarLimpiezaIntent", {
        "zona": slot("zona", "lado izquierdo", "izquierda"),
        "tipo": slot("tipo", "aspira y trapea", "aspirar_trapear")}))
    esperado = {"accion": "iniciar", "zona": "izquierda", "tipo": "aspirar_trapear", "origen": "alexa"}
    anotar("3. Iniciar con zona y tipo: cuerpo exacto para la API", llamadas[0][2] == esperado, str(llamadas))
    anotar("3b. ...y Alexa dice lo que va a hacer", "lado izquierdo" in voz(r) and "trapeando" in voz(r), voz(r))

    r = correr(pedir_intent("IniciarLimpiezaIntent", {"zona": slot("zona", "la cocina", None)}))
    anotar("4. Slot sin coincidencia: usa el valor por defecto y no truena",
           llamadas[0][2]["zona"] == "completa" and r["response"]["shouldEndSession"] is True)

    bien = True
    for nombre, accion in [("PausarIntent", "pausar"), ("ReanudarIntent", "reanudar"),
                           ("DetenerIntent", "detener"), ("RegresarIntent", "regresar")]:
        r = correr(pedir_intent(nombre))
        bien = bien and llamadas[0][2] == {"accion": accion, "origen": "alexa"} and voz(r).startswith("Listo")
    anotar("5. Pausar, reanudar, detener y regresar mandan su acción", bien)

    estado = {"online": True, "modo": "limpiando", "bateria": 72, "fuga": False}
    r = correr(pedir_intent("EstadoIntent"), 200, estado)
    anotar("6a. Estado normal", voz(r) == "El robot está limpiando. La batería está al 72 por ciento.", voz(r))
    r = correr(pedir_intent("EstadoIntent"), 200, dict(estado, fuga=True))
    anotar("6b. Estado con fuga", "detecta agua" in voz(r), voz(r))
    r = correr(pedir_intent("EstadoIntent"), 200, dict(estado, bateria=None))
    anotar("6c. Estado con batería nula: no dice porcentaje", "por ciento" not in voz(r), voz(r))
    r = correr(pedir_intent("EstadoIntent"), 200, dict(estado, online=False))
    anotar("6d. Robot fuera de línea", voz(r) == "El robot no está conectado.", voz(r))

    r = correr(pedir_intent("ReanudarIntent"), 409,
               {"error": "Solo se puede reanudar si el robot está en pausa. Ahora está en «limpiando»."})
    anotar("7. 409: dice la primera oración del error",
           voz(r) == "Solo se puede reanudar si el robot está en pausa.", voz(r))

    r = correr(pedir_intent("PausarIntent"), 409,
               {"error": "El robot no está conectado (sin datos en los últimos 10 s). Revisa el USB del ESP32 y el puente."})
    anotar("8. 409 técnico: dice solo «El robot no está conectado.»", voz(r) == "El robot no está conectado.", voz(r))

    r1 = correr(pedir_intent("DetenerIntent"), 401, {"error": "Clave inválida"})
    r2 = correr(pedir_intent("DetenerIntent"), 503, {"error": "sin clave"})
    anotar("9. 401 y 503: «no aceptó la clave»",
           voz(r1) == voz(r2) == "El robot no aceptó la clave de acceso.", voz(r1))

    r = correr(pedir_intent("DetenerIntent"), 400, {"error": "Acción no válida"})
    anotar("9b. 400: «No entendí esa orden»", voz(r) == "No entendí esa orden.", voz(r))

    # 10. Tiempo agotado de verdad: un socket que acepta y nunca contesta
    servidor_mudo = socket.socket()
    servidor_mudo.bind(("127.0.0.1", 0))
    servidor_mudo.listen(1)

    class ConfigLenta(ConfigPrueba):
        URL_API = "http://127.0.0.1:%d" % servidor_mudo.getsockname()[1]
        TIEMPO_LIMITE_S = 2

    skill.config = ConfigLenta
    inicio = time.time()
    r = skill.lambda_handler(pedir_intent("PausarIntent"), None)
    segundos = time.time() - inicio
    servidor_mudo.close()
    anotar("10. Tiempo agotado: «No puedo comunicarme» y no pasa del límite",
           voz(r).startswith("No puedo comunicarme") and segundos < 3.5, "%s en %.1f s" % (voz(r), segundos))

    ok = (voz(correr(pedir_intent("AMAZON.HelpIntent"))).startswith("Puedes decir")
          and voz(correr(pedir_intent("AMAZON.StopIntent"))) == "Hasta luego."
          and "No entendí" in voz(correr(pedir_intent("AMAZON.FallbackIntent")))
          and "outputSpeech" not in correr(sobre({"type": "SessionEndedRequest"}))["response"])
    anotar("11. Help, Stop, Fallback y SessionEnded", ok)

    r = correr(pedir_intent("AlgoQueNoExiste"))
    anotar("12. Intent desconocido: respuesta amable", voz(r).startswith("No sé hacer eso"), voz(r))

    skill.config = None
    r = skill.lambda_handler(pedir_intent("PausarIntent"), None)
    anotar("13. Falta config.py: «La skill no está configurada»", voz(r) == "La skill no está configurada.", voz(r))
    skill.config = ConfigPrueba

    modelo_valido()


def modelo_valido():
    print("\n== Modelo de interacción (es-MX.json) ==")
    ruta = os.path.join(AQUI, "skill-package", "interactionModels", "custom", "es-MX.json")
    try:
        modelo = json.load(open(ruta, encoding="utf-8"))["interactionModel"]["languageModel"]
    except Exception as e:
        anotar("14. es-MX.json es JSON válido", False, str(e))
        return
    anotar("14a. es-MX.json es JSON válido y tiene nombre de invocación", modelo["invocationName"] == "sweep sense")

    nombres = [i["name"] for i in modelo["intents"]]
    propios = ["IniciarLimpiezaIntent", "PausarIntent", "ReanudarIntent", "DetenerIntent", "RegresarIntent", "EstadoIntent"]
    integrados = ["AMAZON.HelpIntent", "AMAZON.CancelIntent", "AMAZON.StopIntent",
                  "AMAZON.NavigateHomeIntent", "AMAZON.FallbackIntent"]
    anotar("14b. Están los 6 intents propios y los 5 integrados",
           all(n in nombres for n in propios + integrados) and len(nombres) == len(set(nombres)))

    vistas = {}
    repetidas = []
    for i in modelo["intents"]:
        for frase in i["samples"]:
            if frase in vistas:
                repetidas.append(frase)
            vistas[frase] = i["name"]
    anotar("14c. Ninguna frase repetida", not repetidas, str(repetidas))
    anotar("14d. Cada intent propio tiene al menos 8 frases",
           all(len(i["samples"]) >= 8 for i in modelo["intents"] if i["name"] in propios))

    mal = []
    for i in modelo["intents"]:
        declarados = [s["name"] for s in i.get("slots", [])]
        for frase in i["samples"]:
            for usado in re.findall(r"\{(\w+)\}", frase):
                if usado not in declarados:
                    mal.append((i["name"], usado))
    anotar("14e. Todo slot usado en una frase está declarado", not mal, str(mal))

    codigo = open(os.path.join(SERVIDOR, "app.py"), encoding="utf-8").read()
    for tipo, constante in [("ZONA", "ZONAS"), ("TIPO", "TIPOS")]:
        en_app = set(re.findall(r'"(\w+)"', re.search(constante + r" = \{([^}]*)\}", codigo).group(1)))
        en_modelo = {v["id"] for t in modelo["types"] if t["name"] == tipo for v in t["values"]}
        anotar("14f. Los id de %s son los de %s en servidor/app.py" % (tipo, constante), en_app == en_modelo,
               "app.py=%s modelo=%s" % (sorted(en_app), sorted(en_modelo)))
    en_skill_ok = set(skill.ZONAS) == {"completa", "izquierda", "derecha"} and set(skill.TIPOS) == {"aspirar", "aspirar_trapear"}
    anotar("14g. Las constantes de lambda_function.py coinciden", en_skill_ok)


# ---------- Modo B: API de verdad + robot simulado ----------

def modo_b():
    print("\n== Modo B: API real (puerto 5051) + robot simulado ==")
    carpeta = tempfile.mkdtemp()
    base = os.path.join(carpeta, "prueba.db")
    entorno = dict(os.environ, SWEEPSENSE_DB=base, API_CLAVE="clave-de-prueba", PUERTO="5051", PYTHONUNBUFFERED="1")
    registro = open(os.path.join(carpeta, "servidores.log"), "w")
    procesos = []
    try:
        for comando in (["app.py"], ["puente_robot.py", "--simular"]):
            procesos.append(subprocess.Popen([sys.executable] + comando, cwd=SERVIDOR, env=entorno,
                                             stdout=registro, stderr=subprocess.STDOUT))
            time.sleep(1.5)

        skill.config = ConfigPrueba
        # Se simula el túnel: así la API de verdad exige la clave
        api_robot.CABECERAS_EXTRA = {"X-Forwarded-For": "1.2.3.4"}

        en_linea = False
        for _ in range(20):
            codigo, datos, _ms = api_robot.llamar_api("GET", "/api/estado", None, ConfigPrueba.URL_API, "clave-de-prueba", 3)
            if codigo == 200 and datos.get("online"):
                en_linea = True
                break
            time.sleep(1)
        anotar("15a. El robot simulado se pone en línea por el «túnel»", en_linea)
        if not en_linea:
            print("       (revisa", registro.name, ")")
            return

        class ConfigMala(ConfigPrueba):
            API_CLAVE = "otra-clave"
        skill.config = ConfigMala
        r = skill.lambda_handler(pedir_intent("PausarIntent"), None)
        anotar("15b. Clave equivocada por el túnel: Alexa dice que no aceptó la clave",
               voz(r) == "El robot no aceptó la clave de acceso.", voz(r))
        skill.config = ConfigPrueba

        orden = ["IniciarLimpiezaIntent", "PausarIntent", "ReanudarIntent", "RegresarIntent", "DetenerIntent"]
        todo_bien = True
        for nombre in orden:
            r = skill.lambda_handler(pedir_intent(nombre), None)
            print("       %-22s -> %s" % (nombre, voz(r)))
            # «iniciar» tiene que salir bien; las demás pueden dar 409 según el modo del robot
            if nombre == "IniciarLimpiezaIntent":
                todo_bien = todo_bien and voz(r).startswith("Listo")
            todo_bien = todo_bien and bool(voz(r))
            time.sleep(1.2)
        anotar("15c. iniciar, pausar, reanudar, regresar y detener responden sin error", todo_bien)

        r = skill.lambda_handler(pedir_intent("EstadoIntent"), None)
        print("       EstadoIntent           ->", voz(r))
        anotar("15d. EstadoIntent contesta con el estado real", voz(r).startswith("El robot"), voz(r))

        con = sqlite3.connect(base)
        filas = con.execute("SELECT origen, accion FROM comandos").fetchall()
        con.close()
        anotar("15e. La tabla comandos guardó órdenes con origen = alexa",
               len(filas) >= 1 and all(f[0] == "alexa" for f in filas), str(filas))
    finally:
        api_robot.CABECERAS_EXTRA = {}
        for p in procesos:
            p.terminate()
        for p in procesos:
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()
        registro.close()


if __name__ == "__main__":
    modo_a()
    if "--simulador" in sys.argv:
        modo_b()
    print("\n%d de %d pruebas pasaron." % (sum(resultados), len(resultados)))
    sys.exit(0 if all(resultados) else 1)
