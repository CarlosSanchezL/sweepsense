"""Navegación en serpiente (boustrophedon) solo con bumper y sensores de piso.

Para la expo (2026-11-28): espacio de 3 x 3 m con orillas que el robot toca (pared,
tabla o cinta negra que los TCRT5000 vean como "borde"). Sin IMU ni encoders
confiables: los giros y los tramos se hacen por TIEMPO, con constantes calibradas en
el piso (NAV_CM_S y NAV_GRADOS_S en el entorno del servicio).

Arranca en la esquina inferior izquierda mirando "hacia arriba" (eje -y del mapa):

    recto hasta chocar → retrocede un poco → gira 90° → corre una franja → gira 90°
    (mismo lado) → recto hasta chocar → … alternando derecha / izquierda.

Si al correr la franja choca, ya llegó a la última orilla: terminó.

Giros "inteligentes": de qué lado tocó (bit 1 = switch izquierdo, bit 2 = derecho;
en el piso los TCRT a -65/-20 = izquierda, +20/+65 = derecha) dice hacia dónde está
torcido el robot respecto a la orilla. Si tocó solo con la izquierda, la orilla le
quedó a la izquierda del frente: el robot va girado a la derecha, y el giro siguiente
se corrige CORRECCION_GRADOS. Así el error de los giros por tiempo no se acumula tanto.

La posición (x, y, rumbo) se estima integrando lo que se mandó: sirve para dibujar el
mapa en la app y para regresar a la esquina de inicio.
"""
import math
import os
import time

import db

VEL = int(os.environ.get("NAV_VEL", "450"))           # avanzar
GIRO = int(os.environ.get("NAV_GIRO", "450"))         # girar en su lugar
CM_S = float(os.environ.get("NAV_CM_S", "25"))        # cm/s avanzando a VEL (CALIBRAR)
GRADOS_S = float(os.environ.get("NAV_GRADOS_S", "120"))  # °/s girando a GIRO (CALIBRAR)
FRANJA_M = float(os.environ.get("NAV_FRANJA_M", "0.22"))  # cuánto se corre entre pasadas
ATRAS_S = float(os.environ.get("NAV_ATRAS_S", "0.6"))     # retroceso al tocar la orilla
CORRECCION_GRADOS = float(os.environ.get("NAV_CORRECCION", "10"))
ROCE_GRADOS = 15             # roce de lado al correrse de franja: se aleja tanto de la pared
FIN_X_M = db.ANCHO * db.CELDA_M - 0.6   # un toque en la franja solo es "fin" pasando de aquí
MAX_LIMPIEZA_S = float(os.environ.get("NAV_MAX_S", "900"))  # 15 min: termina sí o sí

# Bits del campo piso (ver pins.h): 1 = -65°, 2 = -20°, 4 = +20°, 8 = +65°
PISO_IZQ = 1 | 2
PISO_DER = 4 | 8


def lado_del_toque(piso, bump):
    """-1 = tocó a la izquierda del frente, +1 = a la derecha, 0 = de frente o no se sabe."""
    izq = bool(bump & 1) or bool(piso & PISO_IZQ)
    der = bool(bump & 2) or bool(piso & PISO_DER)
    if izq and not der:
        return -1
    if der and not izq:
        return 1
    return 0


class Serpiente:
    def __init__(self):
        self.terminado = False
        self.estado = None
        self.reiniciar_pose()

    # ---- pose estimada (metros, rumbo en grados: 0 = arriba del mapa, + = a la derecha)
    def reiniciar_pose(self):
        self.x = (db.BASE[0] + 0.5) * db.CELDA_M
        self.y = (db.BASE[1] + 0.5) * db.CELDA_M
        self.rumbo = 0.0
        self.t_ult = None

    def pose(self):
        return self.x, self.y, self.rumbo

    def _integrar(self, vI, vD):
        ahora = time.time()
        dt = 0.0 if self.t_ult is None else min(0.3, ahora - self.t_ult)
        self.t_ult = ahora
        if vI > 0 and vD > 0:
            d = CM_S / 100 * dt
        elif vI < 0 and vD < 0:
            d = -CM_S / 100 * dt
        else:
            d = 0.0
        if vI > 0 > vD:
            self.rumbo += GRADOS_S * dt
        elif vI < 0 < vD:
            self.rumbo -= GRADOS_S * dt
        self.x += d * math.sin(math.radians(self.rumbo))
        self.y -= d * math.cos(math.radians(self.rumbo))
        self.x = min(db.ANCHO * db.CELDA_M, max(0.0, self.x))
        self.y = min(db.ALTO * db.CELDA_M, max(0.0, self.y))

    # ---- máquina de estados
    def _a(self, estado, dur=0.0):
        self.estado = estado
        self.t_fin = time.time() + dur

    def iniciar(self):
        self.terminado = False
        self.lado = 1                     # primer giro a la derecha (empieza en la esquina izq.)
        self.correccion = 0.0
        self.t_inicio = time.time()
        self.reiniciar_pose()
        self._a("recto")

    def detener(self):
        self.estado = None

    def regresar(self):
        """Retrocede un poco (puede estar tocando la orilla) y va en línea recta
        (estimada) a la esquina de inicio."""
        self._a("casa_atras", ATRAS_S)

    def _rumbo_a_casa(self):
        bx = (db.BASE[0] + 0.5) * db.CELDA_M
        by = (db.BASE[1] + 0.5) * db.CELDA_M
        dx, dy = bx - self.x, by - self.y
        self.dist_casa = math.hypot(dx, dy)
        destino = math.degrees(math.atan2(dx, -dy))
        giro = (destino - self.rumbo + 180) % 360 - 180      # el giro más corto
        self.lado_casa = 1 if giro >= 0 else -1
        self._a("casa_giro", abs(giro) / GRADOS_S)

    def _giro(self, lado):
        return (GIRO * lado, -GIRO * lado)

    def paso(self, piso, bump):
        v = self._paso(piso, bump)
        self._integrar(*v)
        return v

    def _paso(self, piso, bump):
        ahora = time.time()
        toca = bool(piso or bump)
        e = self.estado

        if e is None:
            return (0, 0)

        # ---- limpieza
        if e == "recto":
            if ahora - self.t_inicio > MAX_LIMPIEZA_S:
                self.terminado = True
                return (0, 0)
            if toca:
                # Orilla al final de la pasada. Lado del toque → corrección del primer giro:
                # si tocó con la izquierda va girado a la derecha (rumbo de más hacia el lado
                # +1); si el giro que viene es a la derecha, hay que girar menos.
                t = lado_del_toque(piso, bump)
                self.correccion = t * self.lado * CORRECCION_GRADOS
                self._a("atras", ATRAS_S)
                return (-GIRO, -GIRO)
            return (VEL, VEL)
        if e == "atras":
            if ahora < self.t_fin or toca:
                return (-GIRO, -GIRO)
            self._a("giro1", max(0.0, 90 + self.correccion) / GRADOS_S)
            return self._giro(self.lado)
        if e == "giro1":
            if ahora < self.t_fin:
                return self._giro(self.lado)
            self._a("franja", FRANJA_M * 100 / CM_S)
            return (VEL, VEL)
        if e == "franja":
            if toca and self.x >= FIN_X_M:
                # Chocó corriéndose de franja cerca del lado derecho: es la última orilla.
                self.terminado = True
                self._a("fin_atras", ATRAS_S)
                return (-GIRO, -GIRO)
            if toca:
                # Roce con la orilla que acaba de dejar: se aleja un poco y sigue la franja
                t = lado_del_toque(piso, bump) or self.lado
                self.resto_franja = max(0.0, self.t_fin - ahora)
                self.lado_roce = -t
                self._a("roce", ROCE_GRADOS / GRADOS_S)
                return self._giro(self.lado_roce)
            if ahora < self.t_fin:
                return (VEL, VEL)
            self._a("giro2", 90 / GRADOS_S)
            return self._giro(self.lado)
        if e == "roce":
            if ahora < self.t_fin:
                return self._giro(self.lado_roce)
            self._a("franja", self.resto_franja)
            return (VEL, VEL)
        if e == "giro2":
            if ahora < self.t_fin:
                return self._giro(self.lado)
            self.lado = -self.lado
            self._a("recto")
            return (VEL, VEL)
        if e == "fin_atras":
            if ahora < self.t_fin:
                return (-GIRO, -GIRO)
            self.estado = None
            return (0, 0)

        # ---- regreso a la esquina de inicio
        if e == "casa_atras":
            if ahora < self.t_fin or toca:
                return (-GIRO, -GIRO)
            self._rumbo_a_casa()
            return self._giro(self.lado_casa)
        if e == "casa_giro":
            if ahora < self.t_fin:
                return self._giro(self.lado_casa)
            self._a("casa_recto", self.dist_casa * 100 / CM_S)
            return (VEL, VEL)
        if e == "casa_recto":
            if ahora < self.t_fin and not toca:
                return (VEL, VEL)
            # Llegó (o tocó la orilla, que está junto a la esquina): se da por llegado
            self.x = (db.BASE[0] + 0.5) * db.CELDA_M
            self.y = (db.BASE[1] + 0.5) * db.CELDA_M
            self.estado = None
            return (0, 0)
        return (0, 0)
