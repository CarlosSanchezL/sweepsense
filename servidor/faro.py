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
W, H = 1280, 720
F = 1268.0 * 1.50 / 1.19
K = np.array([[F, 0, W / 2], [0, F, H / 2], [0, 0, 1]], float)
LADO_M = float(os.environ.get("FARO_LADO_M", "0.155"))   # lado del cuadro negro del marcador
OBJ = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]], float) * LADO_M / 2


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

    if args.vista:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Vista(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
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
        if args.vista:
            n += 1
            if n % 2 == 0:
                bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
                if ids is not None:
                    cv2.aruco.drawDetectedMarkers(bgr, esq, ids)
                cv2.line(bgr, (W // 2, 0), (W // 2, H), (0, 255, 255), 1)
                ultimo_jpg[0] = cv2.imencode(".jpg", cv2.resize(bgr, (640, 360)),
                                             [cv2.IMWRITE_JPEG_QUALITY, 60])[1].tobytes()


if __name__ == "__main__":
    main()
