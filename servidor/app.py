"""API HTTP de SweepSense (corre en la Raspberry Pi).

La app (React Native) y Alexa usan esta API. Las lecturas llegan del robot por el
puente serial (puente_robot.py) y de la estación base por MQTT (mqtt_estacion.py)
o por HTTP (POST /api/estacion).

Ejecutar:  python3 app.py           -> http://<ip-de-la-pi>:5000
           PUERTO=5050 python3 app.py   (en Mac, donde AirPlay ocupa el 5000)
"""
import json
import os
import time
from datetime import datetime, timedelta

from flask import Flask, jsonify, request

import db
import seguridad

app = Flask(__name__)
# Exige X-API-Key a las peticiones que llegan por el túnel (Alexa); ver seguridad.py
app.before_request(seguridad.revisar_clave)
ACCIONES = {"iniciar", "pausar", "reanudar", "detener", "regresar", "turbina", "manual"}
POTENCIAS_TURBINA = {0, 50, 75, 100}
# Todavía no hay bomba de agua: «aspirar y trapear» solo se acepta si se declara que ya está puesta
HAY_BOMBA = os.environ.get("SWEEPSENSE_BOMBA") == "1"
ARCHIVO_SENSORES = db.ARCHIVO_SENSORES   # lo escribe puente_robot.py
# Control manual (joystick de la app): velocidad máxima al avanzar y al girar (PWM de 0 a 1023)
MANUAL_VEL = int(os.environ.get("MANUAL_VEL", "450"))
MANUAL_GIRO = int(os.environ.get("MANUAL_GIRO", "380"))
ZONAS = {"completa", "izquierda", "derecha"}
TIPOS = {"aspirar", "aspirar_trapear"}


@app.after_request
def permitir_app_web(resp):
    # Permite que la versión web de la app (otro puerto/origen) consulte la API
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


def error(msg, codigo=400):
    return jsonify({"error": msg}), codigo


def segundos_desde(iso):
    return (datetime.now() - datetime.fromisoformat(iso)).total_seconds()


def robot_en_linea(l):
    """El mismo criterio en /api/estado y /api/comando: hay una lectura de menos de 10 s."""
    return bool(l) and segundos_desde(l["momento"]) < 10


# En qué modos tiene sentido cada orden (el modo es el de la última lectura del puente).
# «detener» siempre se acepta: también sirve para cerrar una sesión que quedó abierta.
MODOS_VALIDOS = {
    "pausar": {"limpiando", "regresando"},
    "reanudar": {"pausado"},
    "regresar": {"en_espera", "limpiando", "pausado"},
    "manual": {"en_espera", "pausado", "manual"},
}
POR_QUE_NO = {
    "pausar": "Solo se puede pausar mientras limpia o regresa a la base.",
    "reanudar": "Solo se puede reanudar si el robot está en pausa.",
    "regresar": "El robot ya va de regreso al punto de inicio.",
    "manual": "Para manejarlo a mano primero detén la limpieza.",
}


FILTRO_ZONA = {"izquierda": "AND c.cx <= 4", "derecha": "AND c.cx >= 5"}


def celdas_zona(con, zona):
    """Celdas que se pueden limpiar en la zona (sin obstáculos)."""
    filtro = FILTRO_ZONA.get(zona, "")
    return con.execute(f"SELECT COUNT(*) FROM celdas_en_mapa c WHERE c.es_obstaculo = 0 {filtro}").fetchone()[0]


def celdas_limpias(con, id_sesion, zona):
    """Celdas recorridas que cuentan para la cobertura: dentro de la zona y sin obstáculo."""
    filtro = FILTRO_ZONA.get(zona, "")
    return con.execute(
        f"""SELECT COUNT(*) FROM sesion_celda sc JOIN celdas_en_mapa c USING (id_celda)
            WHERE sc.id_sesion = ? AND c.es_obstaculo = 0 {filtro}""",
        (id_sesion,),
    ).fetchone()[0]


def celdas_sesion(con, id_sesion):
    filas = con.execute(
        """SELECT c.cx, c.cy FROM sesion_celda sc JOIN celdas_en_mapa c USING (id_celda)
           WHERE sc.id_sesion = ? ORDER BY sc.momento, sc.rowid""",
        (id_sesion,),
    ).fetchall()
    return [[f["cx"], f["cy"]] for f in filas]


def sesion_json(con, s, con_celdas=True):
    celdas = celdas_sesion(con, s["id_sesion"])
    total = max(1, celdas_zona(con, s["zona"]))
    limpias = min(celdas_limpias(con, s["id_sesion"], s["zona"]), total)
    obstaculos = con.execute(
        "SELECT COUNT(*) FROM eventos WHERE id_sesion = ? AND tipo = 'obstaculo'", (s["id_sesion"],)
    ).fetchone()[0]
    r = {
        "id": s["id_sesion"],
        "zona": s["zona"],
        "tipo": s["modo"],
        "hora_inicio": s["hora_inicio"],
        "hora_fin": s["hora_fin"],
        "bateria_inicio": s["bateria_inicio"],
        "bateria_final": s["bateria_final"],
        "area_m2": round(limpias * db.CELDA_M ** 2, 2),
        "area_total_m2": round(total * db.CELDA_M ** 2, 2),
        "cobertura": round(100 * limpias / total),
        "obstaculos": obstaculos,
    }
    if con_celdas:
        r["celdas"] = celdas
    return r


# ---------- Lectura ----------

def extras_sensores(online):
    s = leer_sensores() if online else None
    if not s:
        return {"bumper": None, "desnivel": None, "inclinacion": None, "giro": None, "turbina": None, "manual": None}
    return {
        "bumper": {"izq": bool(s["bump"] & 1), "der": bool(s["bump"] & 2)},
        "desnivel": bool(s["piso"]),          # algún sensor de piso ya no ve el suelo
        "inclinacion": s["inclinacion"],
        "giro": s["giro"],
        "turbina": s["turbina"],
        "manual": bool(s["manual"]),
    }


def leer_sensores():
    """Bumper, piso, MPU y turbina que escribe el puente; None si no hay datos recientes (< 2 s)."""
    try:
        with open(ARCHIVO_SENSORES) as f:
            s = json.load(f)
        if time.time() - s["t"] < 2:
            return s
    except (OSError, ValueError, KeyError):
        pass
    return None


@app.get("/api/estado")
def estado():
    with db.conectar() as con:
        l = db.ultima_lectura(con)
        est = con.execute("SELECT * FROM estacion ORDER BY id DESC LIMIT 1").fetchone()
        activa = con.execute("SELECT * FROM sesiones WHERE hora_fin IS NULL ORDER BY id_sesion DESC LIMIT 1").fetchone()
        ultima = con.execute(
            "SELECT * FROM sesiones WHERE hora_fin IS NOT NULL ORDER BY id_sesion DESC LIMIT 1"
        ).fetchone()

        online = robot_en_linea(l)
        sesion = None
        if activa:
            sesion = sesion_json(con, activa, con_celdas=False)
            sesion["tiempo_s"] = int(segundos_desde(activa["hora_inicio"]))

        return jsonify({
            "online": online,
            "modo": (l["modo"] if l else "en_espera") if online else "desconectado",
            "bateria": l["bateria"] if l else None,
            "voltaje": l["voltaje"] if l else None,
            "corriente_ma": l["corriente_ma"] if l else None,
            # Sin estación base (2026-11-26): se carga apagado con el eliminador, el robot
            # nunca está «cargando» mientras manda datos. Se deja el campo por la app.
            "cargando": False,
            "fuga": bool(l and l["fuga"]),
            "posicion": [l["cx"], l["cy"]] if l and l["cx"] is not None else None,
            "actualizado": l["momento"] if l else None,
            "sesion": sesion,
            "ultima_sesion": sesion_json(con, ultima, con_celdas=False) if ultima else None,
            "estacion": dict(est) if est else None,
            **extras_sensores(online),
        })


@app.get("/api/mapa")
def mapa():
    id_sesion = request.args.get("sesion", type=int)
    with db.conectar() as con:
        obst = [[f["cx"], f["cy"]] for f in con.execute("SELECT cx, cy FROM celdas_en_mapa WHERE es_obstaculo = 1")]
        l = db.ultima_lectura(con)
        activa = db.sesion_activa(con)
        if id_sesion is None:
            id_sesion = activa or (con.execute("SELECT MAX(id_sesion) FROM sesiones").fetchone()[0])
        celdas = celdas_sesion(con, id_sesion) if id_sesion else []
        return jsonify({
            "ancho": db.ANCHO, "alto": db.ALTO, "celda_m": db.CELDA_M, "base": list(db.BASE),
            "obstaculos": obst,
            "celdas": celdas,
            "ruta": celdas if id_sesion == activa else [],
            "robot": [l["cx"], l["cy"]] if l and l["cx"] is not None else None,
        })


@app.get("/api/sesiones")
def sesiones():
    limite = request.args.get("limite", 30, type=int)
    with db.conectar() as con:
        filas = con.execute(
            "SELECT * FROM sesiones WHERE hora_fin IS NOT NULL ORDER BY id_sesion DESC LIMIT ?", (limite,)
        ).fetchall()
        return jsonify([sesion_json(con, s) for s in filas])


@app.get("/api/tareas")
def tareas():
    with db.conectar() as con:
        filas = con.execute("SELECT * FROM tareas ORDER BY id_tarea").fetchall()
        return jsonify([
            {"id": t["id_tarea"], "zona": t["zona"], "tipo": t["tipo"], "estado": t["estado"], "sesion_id": t["id_sesion"]}
            for t in filas
        ])


@app.get("/api/eventos")
def eventos():
    limite = request.args.get("limite", 20, type=int)
    with db.conectar() as con:
        filas = con.execute("SELECT * FROM eventos ORDER BY id_evento DESC LIMIT ?", (limite,)).fetchall()
        return jsonify([
            {"id": e["id_evento"], "momento": e["momento"], "tipo": e["tipo"], "detalle": e["detalle"], "sesion_id": e["id_sesion"]}
            for e in filas
        ])


@app.get("/api/lecturas")
def lecturas():
    """Historial de lecturas para gráficas (por ejemplo batería en el tiempo).
    ?minutos=30  ventana de tiempo  ·  ?puntos=120  máximo de puntos (se reparten parejo)"""
    minutos = request.args.get("minutos", 30, type=int)
    puntos = max(2, request.args.get("puntos", 120, type=int))
    desde = (datetime.now() - timedelta(minutes=minutos)).isoformat(timespec="seconds")
    with db.conectar() as con:
        filas = con.execute(
            "SELECT momento, modo, bateria, voltaje, corriente_ma, fuga FROM lecturas "
            "WHERE momento >= ? ORDER BY id",
            (desde,),
        ).fetchall()
    # Hay una lectura cada 0.5 s; para la gráfica basta con unos cuantos puntos
    paso = max(1, len(filas) // puntos)
    elegidas = filas[::paso]
    if filas and elegidas[-1] is not filas[-1]:
        elegidas.append(filas[-1])
    return jsonify([dict(f) for f in elegidas])


# ---------- Escritura ----------

@app.post("/api/comando")
def comando():
    """Órdenes de la app o de Alexa. Se guardan en la tabla `comandos` y el puente las manda al robot."""
    d = request.get_json(silent=True) or {}
    accion = d.get("accion")
    if accion not in ACCIONES:
        return error(f"Acción no válida. Usa una de: {', '.join(sorted(ACCIONES))}")
    zona = d.get("zona", "completa")
    tipo = d.get("tipo", "aspirar")
    if zona not in ZONAS or tipo not in TIPOS:
        return error("Zona o tipo no válido")
    origen = d.get("origen", "app")
    if tipo == "aspirar_trapear" and not HAY_BOMBA:
        return error("El robot todavía no tiene bomba de agua: solo puede aspirar.")
    if accion == "turbina" and d.get("potencia") not in POTENCIAS_TURBINA:
        return error("Potencia no válida. Usa 0, 50, 75 o 100.")

    with db.conectar() as con:
        l = db.ultima_lectura(con)
        bateria = l["bateria"] if l else None
        # Sin robot conectado la orden no se guarda: el puente la descartaría a los 10 s
        # (db.EDAD_MAX_COMANDO_S) y es mejor que la app lo diga ya
        if accion != "detener":
            if not robot_en_linea(l):
                return error("El robot no está conectado (sin datos en los últimos 10 s). "
                             "Revisa el USB del ESP32 y el puente.", 409)
            if accion in MODOS_VALIDOS and l["modo"] not in MODOS_VALIDOS[accion]:
                return error(f"{POR_QUE_NO[accion]} Ahora está en «{l['modo']}».", 409)

        def cerrar_sesion():
            db.cerrar_sesion(con, bateria)

        if accion == "iniciar":
            if l and l["fuga"]:
                return error("Hay agua detectada. Revisa el robot antes de iniciar.", 409)
            if bateria is not None and bateria < 20:
                return error("Batería muy baja para iniciar.", 409)
            cerrar_sesion()
            cur = con.execute(
                "INSERT INTO sesiones (modo, zona, hora_inicio, bateria_inicio) VALUES (?, ?, ?, ?)",
                (tipo, zona, db.ahora(), bateria),
            )
            id_sesion = cur.lastrowid
            id_tarea = d.get("tarea_id")
            con.execute("UPDATE tareas SET estado = 'pendiente' WHERE estado = 'en_proceso'")
            if id_tarea:
                con.execute("UPDATE tareas SET estado = 'en_proceso', id_sesion = ? WHERE id_tarea = ?", (id_sesion, id_tarea))
            else:
                con.execute(
                    "INSERT INTO tareas (zona, tipo, estado, id_sesion) VALUES (?, ?, 'en_proceso', ?)",
                    (zona, tipo, id_sesion),
                )
        elif accion in ("detener", "regresar", "manual"):
            cerrar_sesion()

        parametros = {"zona": zona, "tipo": tipo}
        if accion == "turbina":
            parametros = {"potencia": d["potencia"]}
        con.execute(
            "INSERT INTO comandos (momento, accion, parametros, origen) VALUES (?, ?, ?, ?)",
            (db.ahora(), accion, json.dumps(parametros), origen),
        )
        if accion != "turbina":
            db.evento(con, "voz" if origen == "alexa" else "comando", f"{accion.capitalize()} ({origen})")
        return jsonify({"ok": True, "accion": accion})


@app.post("/api/manual")
def manual():
    """Joystick de la app. Cuerpo: {"avance": -1..1, "giro": -1..1, "turbina": true|false}.
    avance + = adelante, giro + = a la derecha. La app lo manda ~7 veces por segundo mientras
    está en la pantalla Control; el puente solo lo usa en modo «manual» y frena solo si deja
    de llegar (0.4 s)."""
    d = request.get_json(silent=True) or {}
    try:
        avance = max(-1.0, min(1.0, float(d.get("avance", 0))))
        giro = max(-1.0, min(1.0, float(d.get("giro", 0))))
    except (TypeError, ValueError):
        return error("avance y giro deben ser números de -1 a 1")
    v_izq = max(-1023, min(1023, round(avance * MANUAL_VEL + giro * MANUAL_GIRO)))
    v_der = max(-1023, min(1023, round(avance * MANUAL_VEL - giro * MANUAL_GIRO)))
    with db.conectar() as con:
        db.guardar_manual(con, v_izq, v_der, d.get("turbina"))
    return jsonify({"ok": True, "v": [v_izq, v_der]})


@app.post("/api/tareas")
def nueva_tarea():
    d = request.get_json(silent=True) or {}
    if d.get("zona") not in ZONAS or d.get("tipo") not in TIPOS:
        return error("Zona o tipo no válido")
    with db.conectar() as con:
        cur = con.execute("INSERT INTO tareas (zona, tipo) VALUES (?, ?)", (d["zona"], d["tipo"]))
        return jsonify({"ok": True, "id": cur.lastrowid})


@app.post("/api/estacion")
def estacion():
    """Alternativa HTTP para la ESP8266 (si no usan MQTT). Cuerpo: {"v":12.4,"ma":850,"cargando":true,"rssi":-58}"""
    d = request.get_json(silent=True) or {}
    with db.conectar() as con:
        con.execute(
            "INSERT INTO estacion (momento, voltaje, corriente_ma, cargando, rssi) VALUES (?, ?, ?, ?, ?)",
            (db.ahora(), d.get("v"), d.get("ma"), int(bool(d.get("cargando"))), d.get("rssi")),
        )
        modo = (db.ultima_lectura(con) or {"modo": ""})["modo"]
    # La respuesta le dice a la estación si debe encender el faro
    return jsonify({"ok": True, "faro": modo == "regresando"})


if __name__ == "__main__":
    db.crear()
    app.run(host="0.0.0.0", port=int(os.environ.get("PUERTO", 5000)), debug=False)
