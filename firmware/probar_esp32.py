"""Prueba de banco del ESP32 de SweepSense por USB, sin la Pi.

Revisa la trama de D17 y los comandos X, R, M y Z, y tiene un modo «ver»
para mover la mano frente a los ToF, tapar los TCRT5000, apretar el bumper,
mojar el sensor de fuga y girar las llantas a mano.

Trama (cada 200 ms, 115200 baudios):
  S,t_ms,encI,encD,yaw,tof0,tof1,tof2,piso,bump,ir,mV,mA,fuga,estado,alerta

Uso (corre en la Mac o en la Pi; en la Pi detén antes el puente):
  python3 probar_esp32.py                      # busca el puerto solo y hace las pruebas
  python3 probar_esp32.py --puerto /dev/ttyUSB0
  python3 probar_esp32.py --ver                # solo el modo «ver» (Ctrl+C para salir)

Necesita pyserial:  pip install pyserial
"""
import argparse
import glob
import sys
import time

import serial  # pip install pyserial

CAMPOS = ["S", "t_ms", "encI", "encD", "yaw", "tof0", "tof1", "tof2", "piso",
          "bump", "ir", "mV", "mA", "fuga", "estado", "alerta"]


def buscar_puerto():
    """Regresa el primer puerto que parezca un ESP32 (Mac o Pi)."""
    candidatos = (glob.glob("/dev/serial/by-id/*")          # Pi: el nombre no cambia
                  + glob.glob("/dev/cu.usbserial-*")        # Mac con CP2102 o CH340
                  + glob.glob("/dev/cu.SLAB_USBtoUART*")
                  + glob.glob("/dev/cu.wchusbserial*")
                  + glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    return candidatos[0] if candidatos else None


def leer_trama(esp, espera_s=1.0):
    """Lee líneas hasta encontrar una trama válida. Regresa un dict o None.
    Las líneas que empiezan con # son avisos del ESP32: se imprimen tal cual."""
    limite = time.time() + espera_s
    while time.time() < limite:
        linea = esp.readline().decode(errors="ignore").strip()
        if not linea:
            continue
        if linea.startswith("#"):
            print(f"   {linea}")
            continue
        partes = linea.split(",")
        if len(partes) == 16 and partes[0] == "S":
            return dict(zip(CAMPOS, partes))
    return None


def mandar(esp, comando):
    esp.write((comando + "\n").encode())
    print(f"   → {comando}")


def esperar_estado(esp, esperado, espera_s=1.5):
    """Espera hasta que la trama diga el estado esperado. Regresa el último estado visto."""
    limite = time.time() + espera_s
    visto = None
    while time.time() < limite:
        t = leer_trama(esp, 0.5)
        if t:
            visto = t["estado"]
            if visto == esperado:
                return visto
    return visto


def resultado(ok, texto):
    print(("  OK     " if ok else "  FALLA  ") + texto)
    return ok


# ---------------- pruebas ----------------

def prueba_trama(esp):
    print("\n1. Trama: ≈ 5 por segundo, 16 campos, S al inicio y t_ms creciente")
    esp.reset_input_buffer()
    malas = 0
    tiempos = []
    inicio = time.time()
    while time.time() - inicio < 3.0:
        linea = esp.readline().decode(errors="ignore").strip()
        if not linea or linea.startswith("#"):
            continue
        partes = linea.split(",")
        if len(partes) != 16 or partes[0] != "S":
            malas += 1
            print(f"   línea rara: {linea[:80]}")
            continue
        try:
            tiempos.append(int(partes[1]))
        except ValueError:
            malas += 1
    por_segundo = len(tiempos) / 3.0
    crece = all(b > a for a, b in zip(tiempos, tiempos[1:]))
    todo_bien = True
    todo_bien &= resultado(4 <= por_segundo <= 6, f"{por_segundo:.1f} tramas por segundo (se esperan ≈ 5)")
    todo_bien &= resultado(malas == 0, f"{malas} líneas con formato malo")
    todo_bien &= resultado(len(tiempos) > 1 and crece, "t_ms siempre crece")
    return todo_bien


def prueba_paro(esp):
    print("\n2. Paro trabado: X → paro, M se ignora, R → ok")
    todo_bien = True
    mandar(esp, "X")
    en_paro = esperar_estado(esp, "paro") == "paro"
    todo_bien &= resultado(en_paro, "con X la trama dice paro")
    if en_paro:
        mandar(esp, "M,400,400")
        time.sleep(0.3)
        t = leer_trama(esp)
        todo_bien &= resultado(t is not None and t["estado"] == "paro",
                               "después de M,400,400 sigue en paro (sin motores no se ve más)")
    else:
        # Sin paro confirmado, M,400,400 movería las ruedas de verdad: no se manda
        todo_bien &= resultado(False, "no se mandó M,400,400 porque la X no dejó el paro puesto")
    mandar(esp, "R")
    visto = esperar_estado(esp, "ok")
    if visto == "fuga":
        print("   (el sensor de fuga está mojado: después de R el estado es fuga, no ok)")
    todo_bien &= resultado(visto == "ok", f"con R el estado vuelve a ok (dice {visto})")
    return todo_bien


def prueba_yaw(esp):
    print("\n3. Z pone el yaw en 0 (no muevas el ESP32)")
    mandar(esp, "Z")
    time.sleep(0.5)
    t = leer_trama(esp)
    if t is None:
        return resultado(False, "no llegó trama")
    yaw = float(t["yaw"])
    return resultado(abs(yaw) < 2.0, f"yaw = {yaw} (se espera cerca de 0)")


def modo_ver(esp):
    print("\nModo «ver». Mueve la mano frente a los ToF, tapa los TCRT5000, aprieta el bumper,")
    print("moja el sensor de fuga y gira las llantas a mano. Ctrl+C para salir.\n")
    columnas = ["t_ms", "encI", "encD", "yaw", "tof0", "tof1", "tof2", "piso", "bump",
                "ir", "mV", "mA", "fuga", "estado", "alerta"]
    anchos = [8, 7, 7, 7, 5, 5, 5, 5, 5, 3, 6, 5, 5, 7, 0]
    encabezado = " ".join(c.rjust(a) if a else c for c, a in zip(columnas, anchos))
    n = 0
    while True:
        t = leer_trama(esp, 2.0)
        if t is None:
            print("   (no llega trama)")
            continue
        if n % 20 == 0:
            print(encabezado)
        # piso en binario (bit 3 a bit 0 = D19, D18, TX2, RX2) para ver qué sensor es
        t["piso"] = format(int(t["piso"]), "04b")
        print(" ".join(t[c].rjust(a) if a else t[c] for c, a in zip(columnas, anchos)))
        n += 1


def main():
    ap = argparse.ArgumentParser(description="Prueba de banco del ESP32 de SweepSense")
    ap.add_argument("--puerto", default=None, help="por ejemplo /dev/cu.usbserial-0001 o /dev/ttyUSB0")
    ap.add_argument("--ver", action="store_true", help="solo el modo «ver»")
    args = ap.parse_args()

    puerto = args.puerto or buscar_puerto()
    if not puerto:
        print("No encontré el ESP32. Conéctalo o pasa --puerto.")
        sys.exit(1)
    print(f"Abriendo {puerto}. El ESP32 se reinicia al abrir el puerto: espera unos segundos...")
    esp = serial.Serial(puerto, 115200, timeout=0.3)
    # 3 s de reinicio + 2 s de calibración del giroscopio
    time.sleep(3)
    if leer_trama(esp, 4.0) is None:
        print("No llega ninguna trama. ¿Cargaste el firmware? ¿Es el puerto correcto?")
        sys.exit(1)

    try:
        if args.ver:
            modo_ver(esp)
        resultados = [prueba_trama(esp), prueba_paro(esp), prueba_yaw(esp)]
        print("\nResumen:", "TODO OK" if all(resultados) else f"{resultados.count(False)} prueba(s) con FALLA")
        respuesta = input("\n¿Entrar al modo «ver»? [s/N] ").strip().lower()
        if respuesta == "s":
            modo_ver(esp)
    except KeyboardInterrupt:
        print("\nListo.")
    finally:
        esp.close()


if __name__ == "__main__":
    main()
