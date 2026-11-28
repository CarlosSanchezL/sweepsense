"""Calibración de la serpiente en el piso (con el puente DETENIDO).

  .venv/bin/python calibrar_serpiente.py giros    # 4 giros "de 90°" a la derecha
  .venv/bin/python calibrar_serpiente.py recto    # avanza 4 s en línea recta

Manda las órdenes igual que el puente (una por trama, misma rampa pareja y misma
compensación de voltaje), así lo que se mide es lo que hará la navegación.
Las constantes salen del entorno (NAV_GRADOS_S, NAV_CM_S…), como en el servicio.
"""
import glob
import sys
import time

import serial

import puente_robot as P
import serpiente as S


def ejecutar(pasos):
    s = serial.Serial(glob.glob("/dev/serial/by-id/*CP2102*")[0], 115200, timeout=0.02)
    time.sleep(2.5)
    s.reset_input_buffer()
    s.write(b"R\n")
    v = (0, 0)
    mv_visto = []
    for vI, vD, dur in pasos:
        fin = time.time() + dur
        while time.time() < fin:
            l = s.readline().decode(errors="replace").strip()
            if not l.startswith("S,"):
                continue
            x = l.split(",")
            if len(x) < 16:
                continue
            mv = int(x[11])
            mv_visto.append(mv)
            oI, oD = vI, vD
            if mv > 9000:
                k = min(1.25, max(0.85, P.V_CAL / (mv / 1000)))
                oI, oD = int(vI * k), int(vD * k)
                if oI * oD > 0:
                    oI -= P.TRIM_IZQ if oI > 0 else -P.TRIM_IZQ
            nuevo = (P.acercar(v[0], oI, P.RAMPA_POR_TRAMA), P.acercar(v[1], oD, P.RAMPA_POR_TRAMA))
            f = min([abs(n) / abs(o) for n, o in zip(nuevo, (oI, oD)) if o] or [1])
            v = (int(oI * f), int(oD * f))
            s.write(f"M,{v[0]},{v[1]}\n".encode())
    s.write(b"M,0,0\n")
    if mv_visto:
        print(f"batería durante la prueba: {sum(mv_visto) / len(mv_visto) / 1000:.2f} V")


def main():
    que = sys.argv[1] if len(sys.argv) > 1 else ""
    if que == "giros":
        t90 = S.t_giro(90)
        pasos = []
        for _ in range(4):
            pasos += [(S.GIRO, -S.GIRO, t90), (0, 0, 0.7)]
        print(f"4 giros de {t90:.2f} s con NAV_GRADOS_S={S.GRADOS_S}")
        ejecutar(pasos)
        print("Mide cuántos grados giró EN TOTAL (lo ideal: 360 = queda viendo igual).")
        print("  NAV_GRADOS_S nuevo ≈ (grados/4) / (t90 - NAV_T_ARRANQUE)")
    elif que == "recto":
        print(f"avanza 4 s a VEL={S.VEL}")
        ejecutar([(S.VEL, S.VEL, 4.0), (0, 0, 0.5)])
        print("Mide cuántos cm avanzó.  NAV_CM_S nuevo ≈ cm / 4  (la rampa resta un poco)")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
