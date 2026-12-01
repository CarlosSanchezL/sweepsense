"""Faro visual con marcadores ArUco (2026-11-28).

La cámara del robot busca marcadores ArUco 4x4 (id 0 = fondo del área) y escribe la
última detección en /dev/shm/sweepsense_faro.json, que el puente lee en cada trama:

  {"t": 1732.5, "id": 0, "angulo": -3.2, "dist": 1.84}

  angulo: grados, + = el marcador está a la DERECHA del centro de la imagen
  dist:   metros de la cámara al marcador

La cámara está montada de cabeza (cable hacia arriba): la imagen se gira 180°.
Focal calibrada en 1280x720: un marcador a 1.50 m medía 1.19 con la focal teórica.

Ejecutar:
  .venv/bin/python faro.py            # sin parar (servicio roomba-faro)
  .venv/bin/python faro.py --vista    # además sirve la imagen en http://10.42.0.1:8080
"""
import argparse
import json
import os
import threading
import time

import cv2
import numpy as np

ARCHIVO = "/dev/shm/sweepsense_faro.json"
ARCHIVO_OBST = "/dev/shm/sweepsense_obst.json"   # obstáculo cercano visto con el Coral
# Obstáculos (Coral, objetos COCO): la cámara está a ALTURA_CAM sobre el piso; la orilla
# de abajo del recuadro de un objeto que toca el piso da su distancia:
#   dist = F * ALTURA_CAM / (renglón_abajo - V_HORIZONTE)
ALTURA_CAM = float(os.environ.get("FARO_ALTURA_M", "0.085"))
V_HORIZONTE = float(os.environ.get("FARO_V_HORIZONTE", "344"))   # calibrado: objeto a 0.37 m medía 0.315 con 280
OBST_DIST_M = float(os.environ.get("FARO_OBST_DIST_M", "0.45"))  # más cerca que esto = obstáculo
MITAD_ROBOT_M = 0.17
# Solo estos cuentan como obstáculo (2026-11-29): objetos chicos, personas y mascotas.
# Muebles grandes (cama, sillón, inodoro…) salían como falsos positivos en la alfombra;
# para paredes y muebles manda el bumper.
OBSTACULOS = {"persona", "perro", "gato", "botella", "taza", "copa", "florero", "planta",
              "pelota", "peluche", "mochila", "zapato", "plato hondo", "bolsa",
              "wine glass", "vase", "handbag"}   # sin traducción en vision_coral
PUNTAJE_OBST = 0.6
ANCHO_MAX_OBST = 0.6       # un recuadro de más de 60 % del ancho de la imagen es piso/fondo
CADA_CORAL = 3                                    # una inferencia cada 3 cuadros
PUNTAJE_VER = 0.5          # lo que no cuenta como obstáculo (laptop, silla…) también se muestra, en gris
W, H = 1280, 720
F = 1268.0 * 1.50 / 1.19
K = np.array([[F, 0, W / 2], [0, F, H / 2], [0, 0, 1]], float)
LADO_M = float(os.environ.get("FARO_LADO_M", "0.155"))   # lado del cuadro negro del marcador
OBJ = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]], float) * LADO_M / 2


def iou(a, b):
    """Intersección sobre unión de dos recuadros (arriba, izquierda, abajo, derecha)."""
    arr, izq = max(a[0], b[0]), max(a[1], b[1])
    aba, der = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, aba - arr) * max(0.0, der - izq)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def detectar_recortes(interprete, img_rgb, etiquetas):
    """Detecta con el Coral en tres recortes cuadrados (izquierda, centro, derecha) en vez de
    aplastar los 1280x720 a 300x300. El modelo espera una imagen cuadrada: aplastada, una botella
    sacaba 0.33 y con el recorte 0.80 (prueba del 2026-12-01). Los recuadros vuelven a las
    coordenadas de la imagen completa (0 a 1) y se quitan los repetidos de la zona donde se traslapan."""
    from PIL import Image
    import vision_coral
    alto, ancho = img_rgb.shape[:2]
    juntas = []
    for x0 in (0, (ancho - alto) // 2, ancho - alto):
        dets, _ = vision_coral.detectar(interprete, Image.fromarray(img_rgb[:, x0:x0 + alto]), etiquetas)
        for nombre, puntaje, (arr, izq, aba, der) in dets:
            juntas.append((nombre, puntaje, (arr, (x0 + izq * alto) / ancho, aba, (x0 + der * alto) / ancho)))
    juntas.sort(key=lambda d: d[1], reverse=True)
    final = []
    for d in juntas:
        if all(not (d[0] == f[0] and iou(d[2], f[2]) > 0.4) for f in final):
            final.append(d)
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vista", action="store_true")
    args = ap.parse_args()

    from picamera2 import Picamera2
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50),
                                  cv2.aruco.DetectorParameters())
    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={"size": (W, H), "format": "RGB888"}))
    cam.start()
    ultimo_jpg = [b""]
    resumen = [{"marcador": None, "objetos": [], "obstaculo": None}]

    if args.vista:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Vista(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                ruta = self.path.split("?")[0]
                if ruta == "/foto.jpg":              # una sola foto (la app la pide seguido)
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(ultimo_jpg[0])))
                    self.end_headers()
                    self.wfile.write(ultimo_jpg[0])
                    return
                if ruta == "/estado.json":           # qué está viendo, en texto
                    r = dict(resumen[0])
                    m = r.get("marcador")
                    if m:                               # la edad la calcula la Pi (relojes distintos)
                        r["marcador"] = {**m, "hace_s": round(time.time() - m["t"], 1)}
                    o = r.get("obstaculo")
                    if o:
                        r["obstaculo"] = {**o, "hace_s": round(time.time() - o["t"], 1)}
                    cuerpo = json.dumps(r).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(cuerpo)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + ultimo_jpg[0] + b"\r\n")
                        time.sleep(0.3)
                except Exception:
                    pass

        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 8080), Vista).serve_forever,
                         daemon=True).start()

    # Coral (opcional): si no está, el faro sigue funcionando sin obstáculos
    coral = None
    try:
        import vision_coral
        coral = (vision_coral.cargar_interprete(), vision_coral.cargar_etiquetas())
        print("faro: Coral listo (obstáculos)", flush=True)
    except Exception as e:
        print(f"faro: sin Coral ({type(e).__name__}: {e})", flush=True)
    recuadros_vistos = []

    print("faro: buscando marcadores", flush=True)
    n = 0
    while True:
        img = cv2.rotate(cam.capture_array(), cv2.ROTATE_180)
        gris = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        esq, ids, _ = det.detectMarkers(gris)
        if ids is not None:
            for e, i in zip(esq, ids.flatten()):
                ok, rv, tv = cv2.solvePnP(OBJ, e.reshape(4, 2), K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE)
                if not ok:
                    continue
                x, y, z = tv.flatten()
                dato = {"t": time.time(), "id": int(i),
                        "angulo": round(float(np.degrees(np.arctan2(x, z))), 2),
                        "dist": round(float(np.linalg.norm(tv)), 3)}
                tmp = ARCHIVO + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(dato, f)
                os.replace(tmp, ARCHIVO)          # el puente nunca lee un archivo a medias
                resumen[0]["marcador"] = dato
        n += 1
        if coral and n % CADA_CORAL == 0:
            # picamera2 "RGB888" viene en orden B, G, R: se voltea para el modelo
            dets = detectar_recortes(coral[0], np.ascontiguousarray(img[:, :, ::-1]), coral[1])
            recuadros_vistos = []
            cercano = None
            for nombre, puntaje, (arr, izq, aba, der) in dets:
                if der - izq > ANCHO_MAX_OBST:
                    continue
                if nombre not in OBSTACULOS or puntaje < PUNTAJE_OBST:
                    # No es obstáculo para el robot, pero sí se ve: se muestra en gris
                    if puntaje >= PUNTAJE_VER:
                        vb = aba * H
                        dist = F * ALTURA_CAM / (vb - V_HORIZONTE) if vb > V_HORIZONTE + 5 else None
                        recuadros_vistos.append((nombre, dist, izq, arr, der, aba, False))
                    continue
                if ids is not None and any(izq * W <= e.reshape(4, 2)[:, 0].mean() <= der * W and
                                           arr * H <= e.reshape(4, 2)[:, 1].mean() <= aba * H for e in esq):
                    continue                          # contiene el marcador: es el faro
                vb = aba * H
                if vb <= V_HORIZONTE + 5:
                    continue                          # no toca el piso visible: lejos
                dist = F * ALTURA_CAM / (vb - V_HORIZONTE)
                medio = F * MITAD_ROBOT_M / dist + 40     # pixeles del "pasillo" del robot
                enfrente = izq * W < W / 2 + medio and der * W > W / 2 - medio
                recuadros_vistos.append((nombre, dist, izq, arr, der, aba, enfrente))
                if enfrente and dist < OBST_DIST_M and (cercano is None or dist < cercano["dist"]):
                    centro = (izq + der) / 2 * W
                    cercano = {"t": time.time(), "nombre": nombre, "dist": round(dist, 2),
                               "lado": -1 if centro < W / 2 - 60 else 1 if centro > W / 2 + 60 else 0}
            resumen[0]["objetos"] = [{"nombre": r[0], "dist": None if r[1] is None else round(r[1], 2),
                                      "enfrente": r[6], "obstaculo": r[1] is not None and r[0] in OBSTACULOS}
                                     for r in recuadros_vistos]
            resumen[0]["obstaculo"] = cercano
            if cercano:
                tmp = ARCHIVO_OBST + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(cercano, f)
                os.replace(tmp, ARCHIVO_OBST)
        if args.vista:
            if n % 2 == 0:
                bgr = img.copy()                  # picamera2 "RGB888" ya viene en B, G, R
                if ids is not None:
                    cv2.aruco.drawDetectedMarkers(bgr, esq, ids)
                cv2.line(bgr, (W // 2, 0), (W // 2, H), (0, 255, 255), 1)
                cv2.line(bgr, (0, int(V_HORIZONTE)), (W, int(V_HORIZONTE)), (255, 255, 0), 1)
                for nombre, dist, i_, a_, d_, b_, enfrente in recuadros_vistos:
                    if nombre not in OBSTACULOS:
                        color = (150, 150, 150)       # se ve, pero no cuenta como obstáculo
                    else:
                        color = (0, 0, 255) if enfrente and dist is not None and dist < OBST_DIST_M else (255, 200, 0)
                    cv2.rectangle(bgr, (int(i_ * W), int(a_ * H)), (int(d_ * W), int(b_ * H)), color, 3)
                    texto = nombre if dist is None else f"{nombre} {dist:.2f} m"
                    cv2.putText(bgr, texto, (int(i_ * W), max(30, int(a_ * H) - 8)),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
                ultimo_jpg[0] = cv2.imencode(".jpg", cv2.resize(bgr, (640, 360)),
                                             [cv2.IMWRITE_JPEG_QUALITY, 60])[1].tobytes()


if __name__ == "__main__":
    main()
