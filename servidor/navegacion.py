"""Punto de conexión con la navegación (responsable: Adrián).

El puente llama a estos métodos. Esta versión es básica: planea una ruta en zigzag
por la zona (saltando obstáculos conocidos) y, en el robot real, avanza y gira cuando
ve un obstáculo. Adrián puede reemplazar el contenido manteniendo los mismos métodos.

Modo SIN ToF (plan B para la expo, 2026-11-28): con NAV_SIN_TOF=1 en el entorno del
servicio roomba-puente, la navegación no depende de los ToF. Avanza recto y, al tocar el
bumper o ver un borde, retrocede un momento y
gira hacia un lado al azar. Cada tanto da un giro corto para no ir siempre en línea recta.
"""
import os
import random
import time

import db
from serpiente import Serpiente

# Velocidades en la escala de M,vI,vD: -1023 a 1023 (PWM del TB6612). Son las de Carlos,
# sin medir en el robot: se ajustan en las pruebas de piso. El puente no las manda de
# golpe: les aplica una rampa (RAMPA_POR_TRAMA en puente_robot.py).
VEL = 600          # avanzar en línea recta
GIRO = 450         # girar en su lugar y retroceder

# Plan B (sin ToF)
SIN_TOF = os.environ.get("NAV_SIN_TOF") == "1"
# Serpiente (expo 2026-11-28): NAV_MODO=serpiente. También ignora los ToF.
MODO = os.environ.get("NAV_MODO", "")
VEL_SIN_TOF = int(os.environ.get("NAV_VEL", "450"))   # más lento: sin ToF solo frena al chocar
RETROCEDER_S = 0.8
GIRO_S = (0.6, 1.4)          # cuánto gira después de un choque (al azar en ese rango)
PASEO_CADA_S = (8.0, 14.0)   # cada cuánto da un giro corto aunque no choque
PASEO_GIRO_S = (0.3, 0.7)


class Navegacion:
    def __init__(self):
        self.ruta = None
        self.zona = "completa"
        self.serpiente = Serpiente() if MODO == "serpiente" else None
        self.sin_tof = SIN_TOF or self.serpiente is not None
        self._reiniciar_maniobra()

    def pose(self):
        """(x, y, rumbo) estimados por la navegación, o None si se usa la odometría."""
        return self.serpiente.pose() if self.serpiente else None

    def _reiniciar_maniobra(self):
        self.maniobra = None          # None = avanzar · "atras" · "giro"
        self.t_fin = 0.0
        self.lado = 1
        self.t_paseo = time.time() + random.uniform(*PASEO_CADA_S)

    def iniciar(self, zona):
        self.zona = zona
        self._reiniciar_maniobra()
        if self.serpiente:
            self.serpiente.iniciar()
        with db.conectar() as con:
            obst = db.obstaculos(con)
        x0, x1 = {"izquierda": (0, 4), "derecha": (5, 9)}.get(zona, (0, 9))
        ruta = []
        for y in range(db.ALTO):
            xs = list(range(x0, x1 + 1))
            if y % 2:
                xs.reverse()
            ruta += [(x, y) for x in xs if (x, y) not in obst]
        self.ruta = ruta

    def detener(self):
        self.ruta = None
        self._reiniciar_maniobra()
        if self.serpiente:
            self.serpiente.detener()

    def regresar(self):
        self.ruta = None
        self._reiniciar_maniobra()
        if self.serpiente:
            self.serpiente.regresar()

    def termino(self, cx, cy):
        """True cuando ya se recorrió toda la zona."""
        if self.serpiente:
            return self.serpiente.terminado
        return bool(self.ruta) and (cx, cy) == self.ruta[-1]

    def paso(self, cx, cy, yaw, tof, piso, bump, ir):
        """Devuelve (vel_izq, vel_der) para este ciclo.

        Casos en que esta versión básica se quedaría en un bucle, y quién los corta
        (en puente_robot.py, sin cambiar este método):
          - piso ≠ 0 sostenido (lo levantaron: ruedas al aire) → retrocede sin fin.
            El puente pausa a los SIN_PISO_MAX_S.
          - un ToF en 0 (el ESP32 manda 0 cuando el sensor falla) → min(tof) < 200 y gira
            en su lugar sin fin. El puente pausa si los 3 están en 0, o si lleva
            SIN_AVANZAR_MAX_S sin pedir avanzar.
        """
        if self.serpiente:
            return self.serpiente.paso(piso, bump)
        if self.sin_tof:
            return self._paso_sin_tof(tof, piso, bump)
        if piso or bump:
            return (-GIRO, -GIRO)            # retrocede (el ESP32 ya frenó por seguridad)
        if min(tof) < 200:
            return (GIRO, -GIRO)             # gira a la derecha en su lugar
        return (VEL, VEL)

    def _paso_sin_tof(self, tof, piso, bump):
        ahora = time.time()
        # Los ToF se ignoran del todo: en el robot el izquierdo, cuando contesta, marca
        # ~150 mm fijo (2026-11-28) y lo hacía retroceder siempre. Solo bumper y piso.
        obstaculo = bool(piso or bump)

        # Choque o borde: retroceder (siempre gana, aunque ya esté girando)
        if obstaculo and self.maniobra != "atras":
            self.maniobra = "atras"
            self.t_fin = ahora + RETROCEDER_S
            self.lado = random.choice((1, -1))
        if self.maniobra == "atras":
            if ahora < self.t_fin or piso or bump:
                return (-GIRO, -GIRO)
            self.maniobra = "giro"
            self.t_fin = ahora + random.uniform(*GIRO_S)
        if self.maniobra == "giro":
            if ahora < self.t_fin:
                return (GIRO * self.lado, -GIRO * self.lado)
            self.maniobra = None
            self.t_paseo = ahora + random.uniform(*PASEO_CADA_S)

        # Giro de paseo: cambia un poco de rumbo cada tanto
        if ahora > self.t_paseo:
            self.maniobra = "giro"
            self.lado = random.choice((1, -1))
            self.t_fin = ahora + random.uniform(*PASEO_GIRO_S)
            return (GIRO * self.lado, -GIRO * self.lado)
        return (VEL_SIN_TOF, VEL_SIN_TOF)
