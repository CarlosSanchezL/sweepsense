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

# Calibrado en la mesa el 2026-11-28 (4 giros = 90, 90, 90, 90 con la pausa de 0.3 s)
VEL = int(os.environ.get("NAV_VEL", "350"))           # avanzar
GIRO = int(os.environ.get("NAV_GIRO", "450"))         # girar en su lugar
CM_S = float(os.environ.get("NAV_CM_S", "11.6"))      # cm/s avanzando a VEL=350 (medido: 43 cm en 4 s)
GRADOS_S = float(os.environ.get("NAV_GRADOS_S", "84"))   # °/s girando a GIRO=450 (+ T_ARRANQUE)
FRANJA_M = float(os.environ.get("NAV_FRANJA_M", "0.22"))  # cuánto se corre entre pasadas
ATRAS_S = float(os.environ.get("NAV_ATRAS_S", "1.2"))  # que los TCRT del frente dejen de ver la orilla     # retroceso al tocar la orilla
# La rampa del puente tarda ~0.56 s en llegar a la velocidad: en promedio se "pierde"
# la mitad. Cada giro y tramo por tiempo dura lo calculado + esto (2026-11-28).
T_ARRANQUE = float(os.environ.get("NAV_T_ARRANQUE", "0.28"))
CORRECCION_GRADOS = float(os.environ.get("NAV_CORRECCION", "10"))
ROCE_GRADOS = 15             # roce de lado al correrse de franja: se aleja tanto de la pared
FIN_X_M = db.ANCHO_M - 0.15 - 0.5 * FRANJA_M   # un toque en la franja solo es "fin" pasando de aquí
# El segundo giro de cada cambio de franja se pasaba (2026-11-28): se le quitan grados
AJUSTE_GIRO2 = float(os.environ.get("NAV_AJUSTE_GIRO2", "-5"))
# Los giros a la izquierda quedaban 3° cortos (2026-11-28)
AJUSTE_IZQ = float(os.environ.get("NAV_AJUSTE_IZQ", "3"))
PAUSA_GIRO_S = float(os.environ.get("NAV_PAUSA_GIRO_S", "0.3"))  # parado antes de girar
CASA_EXTRA_M = float(os.environ.get("NAV_CASA_EXTRA_M", "0.05"))  # avanza de más al regresar
# Repaso cruzado (2026-11-28): al terminar la pasada a lo largo, regresa a la esquina
# (eso corrige el error acumulado) y hace otra serpiente a lo ancho.
REPASO = os.environ.get("NAV_REPASO", "1") == "1"
FIN_Y_M = 0.15 + 0.5 * FRANJA_M          # fase 2: la última franja es la de arriba
# Faro visual (faro.py): marcador ArUco id 0 parado en la orilla del FONDO (y = 0),
# centrado (x = mitad del ancho), mirando a la esquina de inicio. En las pasadas que van
# hacia el fondo, el ángulo al marcador da el rumbo real y se corrige al avanzar.
USAR_FARO = os.environ.get("NAV_FARO", "1") == "1"
FARO_X_M = float(os.environ.get("FARO_X_M", str(db.ANCHO_M / 2)))
FARO_Y_M = float(os.environ.get("FARO_Y_M", "0"))
FARO_KP = float(os.environ.get("FARO_KP", "8"))          # PWM por grado de error
FARO_MAX = 120                                           # corrección máxima (PWM)
# Giroscopio (MPU6050, 2026-11-29): si el ESP32 manda yaw válido, los giros se cierran
# con él ("gira hasta que el rumbo marque N°") y en las rectas se mantiene el rumbo.
USAR_IMU = os.environ.get("NAV_IMU", "1") == "1"
# Obstáculo visto con la cámara (2026-11-29): la cámara no ve el piso a menos de ~36 cm.
# Al verlo (~40 cm) sigue más lento la distancia que falta y se detiene a OBST_PARAR_M.
OBST_PARAR_M = float(os.environ.get("NAV_OBST_PARAR_M", "0.15"))
OBST_LENTO = 0.6           # fracción de VEL al acercarse
GIRO_TOL = 2.0             # grados: el giro termina con este error
GIRO_MIN = 260             # PWM mínimo al girar (abajo de esto las ruedas no se mueven)
RECTO_KP = float(os.environ.get("NAV_RECTO_KP", "6"))   # PWM por grado de desvío en recta
RECTO_MAX = 90


def dif(a, b):
    """a - b en grados, entre -180 y 180."""
    return (a - b + 180) % 360 - 180


MAX_LIMPIEZA_S = float(os.environ.get("NAV_MAX_S", "900"))  # 15 min: termina sí o sí

# Bits del campo piso (ver pins.h): 1 = -65°, 2 = -20°, 4 = +20°, 8 = +65°
PISO_IZQ = 1 | 2
PISO_DER = 4 | 8
PISO_FRENTE = 2 | 4          # los de -20 y +20: ven lo que está enfrente
ROCE_RECTO_GRADOS = float(os.environ.get("NAV_ROCE_RECTO", "10"))
ROCE_CASA_GRADOS = 5         # en el regreso, junto a la orilla: corrección más fina
ROCE_ATRAS_S = 0.4
ROCE_IMU_GRADOS = 8          # con MPU: desvío sostenido tras un roce lateral           # antes del giro corto de un roce lateral


def t_giro(grados):
    return max(0.0, grados) / GRADOS_S + T_ARRANQUE


def t_tramo(metros):
    return metros * 100 / CM_S + T_ARRANQUE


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
        self.meta = None
        self.faro = None                  # última lectura de faro.py (la pone el puente)
        self.obst = None                  # obstáculo cercano visto con el Coral (faro.py)
        self.t_ult_faro = 0.0
        self.yaw_imu = None               # yaw del ESP32 (lo pone el puente; None = sin MPU)
        self.obst_hasta = None            # hasta cuándo se acerca lento a un obstáculo visto
        self.obst_lado = 0
        self.yaw0 = None                  # yaw del MPU que corresponde a rumbo 0
        self.rumbo_obj = 0.0              # a dónde debe quedar el giro en curso
        self.rumbo_recto = 0.0            # rumbo a sostener en las rectas (eje + desvío de roce)
        self.eje = 0.0                    # dirección de la pasada/franja: 0, 90, 180 o 270
        self.reiniciar_pose()

    # ---- pose estimada (metros, rumbo en grados: 0 = arriba del mapa, + = a la derecha)
    def reiniciar_pose(self):
        self.meta = None              # una meta vieja (p. ej. del regreso) no debe aplicarse
        # Centro del robot a ~15 cm de las dos orillas de la esquina inferior izquierda
        self.x = 0.15
        self.y = db.ALTO_M - 0.15
        self.rumbo = 0.0
        self.rumbo_recto = 0.0
        self.eje = 0.0
        self.yaw0 = None                  # se toma del MPU en la siguiente trama
        self.t_ult = None

    @property
    def imu(self):
        return USAR_IMU and self.yaw_imu is not None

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
        if self.imu:
            if self.yaw0 is None:
                self.yaw0 = self.yaw_imu - self.rumbo
            self.rumbo = dif(self.yaw_imu - self.yaw0, 0)
        elif vI > 0 > vD:
            self.rumbo += GRADOS_S * dt
        elif vI < 0 < vD:
            self.rumbo -= GRADOS_S * dt
        self.x += d * math.sin(math.radians(self.rumbo))
        self.y -= d * math.cos(math.radians(self.rumbo))
        self.x = min(db.ANCHO_M, max(0.0, self.x))
        self.y = min(db.ALTO_M, max(0.0, self.y))

    # ---- máquina de estados
    def _a(self, estado, dur=0.0, giro=None, metros=None):
        """Cambia de estado. Antes, si la maniobra anterior tenía meta (un giro de N°
        o un tramo de N m por tiempo), la pose estimada se deja justo en esa meta: la
        integración por tiempo no ve la rampa y se iría chueca."""
        if self.meta is not None:
            r_meta, mx, my = self.meta
            if not self.imu:
                self.rumbo = r_meta
            if mx is not None:
                self.x, self.y = mx, my
        self.meta = None
        if giro is not None:
            self.meta = (self.rumbo + giro, None, None)
        elif metros is not None:
            r = math.radians(self.rumbo)
            self.meta = (self.rumbo, self.x + metros * math.sin(r), self.y - metros * math.cos(r))
        self.estado = estado
        self.t_fin = time.time() + dur

    def iniciar(self):
        self.terminado = False
        self.fase = 1                     # 1 = pasadas a lo largo · 2 = repaso a lo ancho
        self.tras_casa = False
        self.lado = 1                     # primer giro a la derecha (empieza en la esquina izq.)
        self.correccion = 0.0
        self.t_inicio = time.time()
        self.reiniciar_pose()
        self._a("recto")

    def detener(self):
        self.estado = None
        self.meta = None

    def regresar(self):
        """Regreso POR LAS ORILLAS (2026-11-28): la pose estimada por tiempo se pierde,
        las orillas no. Retrocede, gira hacia abajo y avanza hasta tocar la orilla de
        abajo; gira a la izquierda y avanza hasta la orilla izquierda: ahí está la
        esquina de inicio, aunque la estimación esté mal. Al final queda viendo arriba."""
        self._a("casa_atras", ATRAS_S)

    def _girar_a(self, rumbo_destino, siguiente):
        giro = (rumbo_destino - self.rumbo + 180) % 360 - 180   # el giro más corto
        self._girar_despues(siguiente, t_giro(abs(giro)), giro)

    def _girar_despues(self, estado, dur, giro):
        """Se detiene PAUSA_GIRO_S y luego gira: en la calibración cada giro empezó con
        el robot parado; viniendo en movimiento la inercia se comía ~20° (2026-11-28).
        El sentido sale del signo de giro (+ = derecha)."""
        self.lado_giro = 1 if giro >= 0 else -1
        if self.lado_giro < 0 and dur > 0:
            dur += AJUSTE_IZQ / GRADOS_S
        self.siguiente = (estado, dur, giro)
        self._a("pausa_giro", PAUSA_GIRO_S)

    def _recto_con_faro(self):
        """Avanza recto; si ve el marcador del fondo, corrige el rumbo con él."""
        f = self.faro
        if not (USAR_FARO and f and f.get("id") == 0 and time.time() - f.get("t", 0) < 0.5
                and f.get("dist", 0) > 0.4 and self.fase == 1):
            return self._recto()
        if abs((self.rumbo + 180) % 360 - 180) > 45:
            return self._recto()           # va hacia abajo: el marcador queda atrás
        # Dirección del robot al marcador (0 = arriba, + = derecha) menos el ángulo al que
        # lo ve la cámara = rumbo real del robot
        beta = math.degrees(math.atan2(FARO_X_M - self.x, self.y - FARO_Y_M))
        real = beta - f["angulo"]
        real = (real + 180) % 360 - 180
        if self.imu:
            # El MPU manda en el corto plazo; el faro corrige poco a poco su deriva.
            # Si todavía no hay referencia del MPU, el faro la da completa.
            if self.yaw0 is None:
                self.yaw0 = self.yaw_imu - real
                self.rumbo = real
            else:
                self.yaw0 += 0.1 * dif(self.rumbo, real)
            self.y = FARO_Y_M + f["dist"] * math.cos(math.radians(beta))
            return self._recto()
        self.rumbo = real
        self.y = FARO_Y_M + f["dist"] * math.cos(math.radians(beta))
        if time.time() - self.t_ult_faro > 2:
            print(f"faro: rumbo real {real:+.1f}°  dist {f['dist']:.2f} m", flush=True)
            self.t_ult_faro = time.time()
        c = max(-FARO_MAX, min(FARO_MAX, FARO_KP * real))
        return (int(VEL - c), int(VEL + c))       # va a la derecha (+) → acelera la derecha

    @staticmethod
    def estado_destino_es_pasada(estado):
        """Giros de la serpiente (relativos al eje); los del regreso ya son absolutos."""
        return estado in ("giro1", "giro2", "giro_fase2")

    def _girando(self):
        """Velocidades del giro en curso, o None si ya terminó. Con MPU: hasta llegar a
        rumbo_obj (más lento al acercarse, y corrige si se pasa). Sin MPU: por tiempo."""
        if not self.imu:
            return self._giro(self.lado_giro) if time.time() < self.t_fin else None
        err = dif(self.rumbo_obj, self.rumbo)
        if abs(err) <= GIRO_TOL or time.time() > self.t_fin + 3:   # +3 s: tope de seguridad
            return None
        v = int(max(GIRO_MIN, min(GIRO, GIRO_MIN + 8 * abs(err))))
        s = 1 if err > 0 else -1
        return (s * v, -s * v)

    def _recto(self):
        """Avanza; con MPU sostiene rumbo_recto (si se desvía a la der., acelera la der.)."""
        if not self.imu:
            return (VEL, VEL)
        err = dif(self.rumbo_recto, self.rumbo)      # + = debe girar a la derecha
        c = max(-RECTO_MAX, min(RECTO_MAX, RECTO_KP * err))
        return (int(VEL + c), int(VEL - c))

    def _giro(self, lado):
        return (GIRO * lado, -GIRO * lado)

    def paso(self, piso, bump):
        antes = self.estado
        v = self._paso(piso, bump)
        if self.obst_hasta is not None and v[0] > 0 and v[1] > 0:
            v = (int(v[0] * OBST_LENTO), int(v[1] * OBST_LENTO))   # acercándose a un obstáculo
        self._integrar(*v)
        if self.estado != antes:
            # Registro para depurar en el piso: journalctl -u roomba-puente -f
            print(f"serpiente {antes} -> {self.estado}  piso={piso} bump={bump} "
                  f"pose=({self.x:.2f},{self.y:.2f},{self.rumbo:.0f})", flush=True)
        return v

    def _paso(self, piso, bump):
        ahora = time.time()
        # Obstáculo visto con la cámara: cuenta como un toque de frente (bumper virtual),
        # del lado en que está el objeto. Solo avanzando: girar o retroceder no lo acerca.
        o = self.obst
        avanzando = self.estado in ("recto", "franja", "casa_abajo", "casa_izq")
        if not avanzando:
            self.obst_hasta = None
        elif o and ahora - o.get("t", 0) < 0.5 and self.obst_hasta is None:
            # Lo acaba de ver: falta (dist - OBST_PARAR_M) a velocidad lenta
            falta = max(0.0, o.get("dist", 0.4) - OBST_PARAR_M)
            self.obst_hasta = ahora + falta / (CM_S / 100 * OBST_LENTO)
            self.obst_lado = o.get("lado", 0)
            print(f"serpiente: obstáculo {o.get('nombre')} a {o.get('dist')} m: me acerco "
                  f"{falta * 100:.0f} cm más lento", flush=True)
        acercando = False
        if self.obst_hasta is not None and avanzando:
            if ahora >= self.obst_hasta:
                lado = self.obst_lado                      # llegó a ~15 cm: bumper virtual
                bump = bump | (1 if lado < 0 else 2 if lado > 0 else 3)
                self.obst_hasta = None
            else:
                acercando = True
        toca = bool(piso or bump)
        e = self.estado

        if e is None:
            return (0, 0)

        if e == "pausa_giro":
            if ahora < self.t_fin:
                return (0, 0)
            estado, dur, giro = self.siguiente
            obj = self.rumbo + giro
            if abs(giro) >= 45:
                # Giros grandes: desde el EJE de la pasada (no desde el rumbo actual, que un
                # roce pudo desviar) y a la cuadrícula del área
                base = self.eje if (self.imu and self.estado_destino_es_pasada(estado)) else self.rumbo
                obj = round((base + giro) / 90) * 90
                self.eje = dif(obj, 0)
                self.rumbo_recto = self.eje         # y esa es la nueva dirección de avance
            self.rumbo_obj = dif(obj, 0)
            self._a(estado, dur, giro=giro)
            return self._girando() or (0, 0)
        if e == "giro_fase2":
            v = self._girando()
            if v:
                return v
            self._a("recto")
            return (VEL, VEL)
        if e == "roce_atras":
            if ahora < self.t_fin or toca:
                return (-GIRO, -GIRO)
            if self.imu:
                # Con MPU: sin giro por tiempo; sigue la recta 8° desviada de la orilla
                self.rumbo_recto = dif(self.eje + self.lado_roce * ROCE_IMU_GRADOS, 0)
                self._a(self.vuelta_roce, getattr(self, "resto_roce", 0.0))
                return self._recto()
            g = ROCE_RECTO_GRADOS if self.vuelta_roce == "recto" else ROCE_CASA_GRADOS
            self._girar_despues("roce_recto", t_giro(g), self.lado_roce * g)
            return (0, 0)
        if e == "roce_recto":
            v = self._girando()
            if v:
                return v
            # Vuelve a lo que hacía: la pasada, o el avance del regreso con su tope
            self._a(self.vuelta_roce, getattr(self, "resto_roce", 0.0))
            return (VEL, VEL)

        # ---- limpieza
        if e == "recto":
            if ahora - self.t_inicio > MAX_LIMPIEZA_S:
                self.terminado = True
                return (0, 0)
            if toca and not bump and not (piso & PISO_FRENTE):
                # Solo un TCRT del costado (-65 o +65) ve borde: es la orilla de al lado
                # (va un poco torcido hacia ella), no el final de la pasada. Se aleja un
                # poco con un giro corto y sigue recto (2026-11-28, pasada 4 de la mesa).
                # Primero un poco atrás: con un TCRT viendo borde el ESP32 no deja que
                # ninguna rueda vaya adelante y el giro saldría a medias.
                self.lado_roce = 1 if piso & 1 else -1      # borde a la izq. → gira a la der.
                self.vuelta_roce = "recto"
                self.resto_roce = 0.0
                self._a("roce_atras", ROCE_ATRAS_S)
                return (-GIRO, -GIRO)
            if toca:
                # Orilla al final de la pasada. Lado del toque → corrección del primer giro:
                # si tocó con la izquierda va girado a la derecha (rumbo de más hacia el lado
                # +1); si el giro que viene es a la derecha, hay que girar menos.
                t = lado_del_toque(piso, bump)
                self.correccion = t * self.lado * CORRECCION_GRADOS
                if self.imu:
                    pass                                                 # el MPU ya sabe el rumbo
                elif self.fase == 1:
                    self.rumbo = round(self.rumbo / 180) * 180          # a lo largo: 0 o 180
                else:
                    self.rumbo = round((self.rumbo - 90) / 180) * 180 + 90   # a lo ancho: 90 o 270
                self._a("atras", ATRAS_S)
                return (-GIRO, -GIRO)
            return self._recto_con_faro()
        if e == "atras":
            if ahora < self.t_fin or toca:
                return (-GIRO, -GIRO)
            self._girar_despues("giro1", t_giro(90 + self.correccion), self.lado * 90)
            return (0, 0)
        if e == "giro1":
            v = self._girando()
            if v:
                return v
            self._a("franja", t_tramo(FRANJA_M), metros=FRANJA_M)
            return (VEL, VEL)
        if e == "franja":
            ultima = self.x >= FIN_X_M if self.fase == 1 else self.y <= FIN_Y_M
            if toca and ultima:
                # Chocó corriéndose de franja en la última orilla: terminó esta fase.
                if self.fase == 1 and REPASO:
                    self.tras_casa = True          # a la esquina y luego el repaso
                    self.regresar()
                    return (-GIRO, -GIRO)
                self.terminado = True
                self._a("fin_atras", ATRAS_S)
                return (-GIRO, -GIRO)
            if toca and self.imu:
                if bump or (piso & PISO_FRENTE):
                    # Toca de frente al correrse: la franja termina aquí (más corta) y gira
                    self._girar_despues("giro2", t_giro(90 + AJUSTE_GIRO2), self.lado * 90)
                    return (0, 0)
                # Solo el sensor del costado: la orilla de al lado; sigue 8° desviado
                t = lado_del_toque(piso, bump) or self.lado
                self.lado_roce = -t
                self.vuelta_roce = "franja"
                self.resto_roce = max(0.3, self.t_fin - ahora)
                self._a("roce_atras", ROCE_ATRAS_S)
                return (-GIRO, -GIRO)
            if toca:
                # Roce con la orilla que acaba de dejar: se aleja un poco y sigue la franja
                t = lado_del_toque(piso, bump) or self.lado
                self.resto_franja = max(0.0, self.t_fin - ahora)
                self.lado_roce = -t
                self._a("roce", t_giro(ROCE_GRADOS), giro=self.lado_roce * ROCE_GRADOS)
                return self._giro(self.lado_roce)
            if ahora < self.t_fin:
                return self._recto()
            self._girar_despues("giro2", t_giro(90 + AJUSTE_GIRO2), self.lado * 90)
            return (0, 0)
        if e == "roce":
            if ahora < self.t_fin:
                return self._giro(self.lado_roce)
            self._a("franja", self.resto_franja)
            return (VEL, VEL)
        if e == "giro2":
            v = self._girando()
            if v:
                return v
            self.lado = -self.lado
            self._a("recto")
            return (VEL, VEL)
        if e == "fin_atras":
            if ahora < self.t_fin:
                return (-GIRO, -GIRO)
            self.estado = None
            return (0, 0)

        # ---- regreso a la esquina de inicio, por las orillas
        if e in ("casa_atras", "casa_atras2", "casa_atras3"):
            if ahora < self.t_fin or toca:
                return (-GIRO, -GIRO)
            sig = {"casa_atras": (180, "casa_giro"),      # mirar hacia abajo
                   "casa_atras2": (270, "casa_giro2"),    # mirar a la izquierda
                   "casa_atras3": (360, "casa_giro3")}[e] # mirar arriba (listo)
            self._girar_a(*sig)
            return (0, 0)
        if e in ("casa_giro", "casa_giro2", "casa_giro3"):
            v = self._girando()
            if v:
                return v
            if e == "casa_giro3" and self.tras_casa:
                # En la esquina después de la fase 1: empieza el repaso a lo ancho.
                # Gira a la derecha (viendo la orilla derecha) y la primera franja se
                # corre hacia arriba (giro a la izquierda).
                print("serpiente: fase 2 (repaso a lo ancho)", flush=True)
                self.tras_casa = False
                self.fase = 2
                self.lado = -1
                self.correccion = 0.0
                self.reiniciar_pose()
                self._girar_despues("giro_fase2", t_giro(90), 90)
                return (0, 0)
            if e == "casa_giro3":
                # En la esquina, viendo arriba: la pose vuelve a la de inicio
                self.meta = None
                self.reiniciar_pose()
                self.x = (db.BASE[0] + 0.5) * db.CELDA_M
                self.y = (db.BASE[1] + 0.5) * db.CELDA_M
                self.estado = None
                return (0, 0)
            self._a("casa_abajo" if e == "casa_giro" else "casa_izq",
                    db.ALTO_M * 1.5 * 100 / CM_S)          # tope de tiempo por si no toca
            return (VEL, VEL)
        if e in ("casa_abajo", "casa_izq"):
            if toca and not bump and not (piso & PISO_FRENTE) and ahora < self.t_fin:
                # Solo el TCRT del costado: la orilla de al lado, no la del frente
                self.lado_roce = 1 if piso & 1 else -1
                self.vuelta_roce = e
                self.resto_roce = max(1.0, self.t_fin - ahora)
                self._a("roce_atras", ROCE_ATRAS_S)
                return (-GIRO, -GIRO)
            if not toca and ahora < self.t_fin:
                return self._recto()
            # Tocó la orilla (o se acabó el tiempo): ya sabe dónde está en ese eje
            if e == "casa_abajo":
                self.y = db.ALTO_M - 0.15
                self.rumbo = 180
                # Retrocede completo: al ir a la izquierda junto a esta orilla, el TCRT
                # del costado la veía y cada roce lo desviaba hacia arriba (2026-11-28)
                self._a("casa_atras2", ATRAS_S)
            else:
                self.x = 0.15
                self.rumbo = 270
                self._a("casa_atras3", ATRAS_S * 0.6)
            return (-GIRO, -GIRO)
        return (0, 0)
