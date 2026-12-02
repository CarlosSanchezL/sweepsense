#!/usr/bin/env python3
"""Alexa con Sinric Pro: «Alexa, prende el robot» inicia la limpieza y «apaga» la detiene.

Camino: Alexa -> Sinric Pro (nube) -> este programa en la Pi -> API local (POST /api/comando).
No hace falta skill propia ni túnel: el programa abre la conexión hacia Sinric Pro.
La Pi sí necesita INTERNET (cable Ethernet o un celular por USB) además de la red Roomba.

Configuración (servidor/.env de la Pi, no se sube a GitHub):
  SINRIC_DEVICE_ID=...       Devices -> el interruptor -> Device Id
  SINRICPRO_APP_KEY=...      Credentials -> App Key
  SINRICPRO_APP_SECRET=...   Credentials -> App Secret

Instalar y probar (en la Pi):
  cd ~/sweepsense/servidor
  .venv/bin/pip install sinricpro
  .venv/bin/python ../alexa/sinric/alexa_sinric.py
"""
import asyncio
import json
import os
import urllib.request

from sinricpro import SinricPro, SinricProConfig, SinricProSwitch

API = os.environ.get("SWEEPSENSE_API", "http://localhost:5000/api")


def leer_env():
    """Lee servidor/.env (NOMBRE=valor) sin pisar variables que ya existan."""
    ruta = os.path.join(os.path.dirname(__file__), "..", "..", "servidor", ".env")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    nombre, valor = linea.split("=", 1)
                    os.environ.setdefault(nombre.strip(), valor.strip())


def mandar(accion):
    """Manda la orden a la API de la Pi (la red local no pide clave). Regresa (ok, mensaje)."""
    cuerpo = json.dumps({"accion": accion, "origen": "alexa"}).encode()
    pedido = urllib.request.Request(f"{API}/comando", data=cuerpo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=4) as r:
            return True, json.load(r)
    except urllib.error.HTTPError as e:     # 409: robot sin conexión, batería baja, ya limpiando…
        try:
            return False, json.load(e).get("error")
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:
        return False, str(e)


async def al_cambiar(encendido: bool) -> bool:
    accion = "iniciar" if encendido else "detener"
    ok, msg = await asyncio.to_thread(mandar, accion)
    print(f"Alexa -> {accion}: {'ok' if ok else 'no se pudo'} ({msg})", flush=True)
    return ok   # si es False, Alexa avisa que el dispositivo no respondió


async def main():
    leer_env()
    device_id = os.environ.get("SINRIC_DEVICE_ID", "")
    if not device_id:
        raise SystemExit("Falta SINRIC_DEVICE_ID en servidor/.env")
    interruptor = SinricProSwitch(device_id)
    interruptor.on_power_state(al_cambiar)
    sinric = SinricPro.get_instance()
    sinric.add(interruptor)
    config = SinricProConfig(app_key=os.environ["SINRICPRO_APP_KEY"], app_secret=os.environ["SINRICPRO_APP_SECRET"])
    print("Conectando con Sinric Pro…", flush=True)
    await sinric.begin(config)
    print("Listo. Esperando órdenes de Alexa.", flush=True)
    while True:
        await asyncio.sleep(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nDetenido.")
