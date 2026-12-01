# Internet para Alexa: cómo llega la nube de Alexa a la Pi

Alexa corre en la nube. Para mandar una orden al robot necesita llegar a la API de la Pi (puerto 5000). Eso se logra con un **túnel** (ngrok): un programa en la Pi que sale a internet y trae el tráfico de una URL pública hasta `localhost:5000`.

```
 Nube de Alexa ──► https://tu-dominio.ngrok-free.dev ──► (túnel ngrok) ──► Pi: API :5000
```

## El problema de la red

`pi/red_propia.sh` (en la rama `adaptacion-plan` del fork de José) hace que la Pi **emita su propia red `Roomba`**. Mientras la emite, **la Pi no tiene internet por Wi-Fi**, y sin internet el túnel no sale. Hay que darle internet por otro camino, **sin quitar la red `Roomba`** (la usan la app y los ESP).

| Opción | Cómo | Pros / contras | Estado |
|---|---|---|---|
| **A. Cable Ethernet** de la Pi a un router | `eth0` da internet y `wlan0` sigue emitiendo `Roomba` | La más estable. Necesita un puerto de red donde vayan a presentar | **Sin probar en la Pi real** |
| **B. USB tethering** del celular conectado a la Pi | El celular comparte sus datos por USB y `wlan0` sigue con `Roomba` | No depende del Wi-Fi del lugar. Gasta datos y batería del celular | **Sin probar en la Pi real** |
| **C. La Pi como cliente** del hotspot del celular | Se apaga `RoombaAP` (`sudo nmcli connection down RoombaAP`) | Simple, pero la app y los ESP tendrían que unirse al mismo hotspot y cambia la IP (hay que tocar `config.h` y la app) | **Sin probar en la Pi real** |

**Recomendación:** A si hay cable; si no, B. No modifiques `red_propia.sh`.

## Cómo comprobar que la Pi tiene internet

```
ping -c 3 1.1.1.1            # hay salida a internet
getent hosts ngrok.com        # resuelve nombres (DNS)
ip route                      # ¿qué interfaz sale a internet? (eth0, usb0 o wlan0)
```

Si `ping` funciona pero `getent` no, es un problema de DNS.

## El túnel (ngrok)

- Cuenta gratis en <https://ngrok.com>. Cada cuenta gratis trae **un dominio fijo** (`*.ngrok-free.dev`) que no cambia al reiniciar. Lo ves en el panel, en **Domains**.
- Límites del plan gratis (en el momento de escribir esto): ≈ 20 000 peticiones al mes y 1 GB de transferencia. Para una demo sobra, pero **verifícalo** en la documentación de ngrok.
- `alexa/tunel/instalar_tunel.sh` configura el servicio. **No lo activa solo.**

## Si en la demo no hay internet confiable

No arriesgues la presentación: la demo de Alexa se hace con el **simulador** (`python3 puente_robot.py --simular`) y un **video de respaldo**. El control con la app de Carlos en la red `Roomba` **no depende de nada de esto**.
