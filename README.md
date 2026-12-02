# SweepSense · Robot aspiradora y trapeador IoT

```
app/        App móvil y web (React Native + Expo)
servidor/   API HTTP, base de datos SQLite, puente con el ESP32, navegación y cámara (Raspberry Pi)
firmware/   Firmware del ESP32 y script de prueba por USB
alexa/      Skill de Alexa (modelo de voz, código, pruebas y túnel)
pi/         Instalador de la Pi, red propia «Roomba» y servicios systemd
docs/       Diagrama de arquitectura para la presentación
```

## 1. Probar la app (sin robot)

Necesitas Node.js LTS en la compu y la app **Expo Go** en el celular.

```bash
cd app
npm install
npx expo start --tunnel   # escanea el QR con Expo Go (el túnel funciona aunque la red bloquee la LAN)
npx expo start --web      # o ábrela como página web
```

La app arranca en **modo demo**: un robot simulado que limpia, choca con obstáculos y regresa al punto de inicio (escala de batería 10.5–12.6 V). Sirve para presentar aunque el robot no esté. En **Ajustes** (engrane) hay un interruptor para simular una fuga de agua.

Pestañas: **Inicio** (estado, controles e indicadores), **Mapa**, **Cámara**, **Tareas** e **Historial**. Desde Inicio, **Control manual** abre un joystick para manejar el robot con el dedo (sección 4), con la cámara del robot arriba para manejarlo aunque no esté a la vista (necesita el servicio `roomba-faro`).

## 2. Servidor en la Raspberry Pi

Raspberry Pi OS **Bookworm de 64 bits** (Legacy). Todo se instala con un script que se puede correr varias veces:

```bash
git clone https://github.com/CarlosSanchezL/sweepsense.git ~/sweepsense
bash ~/sweepsense/pi/instalar_pi.sh
```

> `pi/instalar_pi.sh` todavía tiene en `REPO`/`RAMA` el fork de José (`a01613631-collab`, rama `adaptacion-plan`), que tiene el mismo código. Para que la Pi se actualice desde este repo, cambia esas dos líneas a `https://github.com/CarlosSanchezL/sweepsense.git` y `main`.

El script:

- Instala Mosquitto (usuario `roomba`; la contraseña te la pide en la terminal) y te agrega a los grupos `dialout` y `plugdev`.
- Crea el entorno de Python `servidor/.venv` y `servidor/.env` (a partir de `.env.ejemplo`; no se sube a GitHub).
- Apaga y **enmascara ModemManager** (abría el puerto del ESP32 y el puente dejaba de leer tramas).
- Se puede volver a correr **sin internet** (con la red `Roomba` puesta): se salta apt, `git pull` y pip si ya está todo instalado.

Servicios (`pi/systemd/`, con `Restart=always`):

| Servicio | Qué hace | Estado |
|---|---|---|
| `roomba-api` | API Flask en el puerto 5000 | arranca solo |
| `roomba-puente` | ESP32 por USB (`--puerto auto`) y navegación | arranca solo |
| `roomba-faro` | Cámara: faro ArUco + obstáculos con Coral, foto en el puerto 8080 | se activa a mano: `sudo systemctl enable --now roomba-faro` |
| `roomba-vision` | Coral solo (bonus); usa la cámara, no corre junto con `roomba-faro` | instalado, apagado |
| `roomba-estacion` | MQTT de la estación base | apagado (sin estación desde D19) |

Ver estado: `systemctl status roomba-puente` · ver log: `journalctl -u roomba-puente -f`.

**Entorno de Python:** en Bookworm, `pip install` fuera de un entorno falla con «externally-managed-environment». Por eso todo corre dentro de `servidor/.venv`, creado con `--system-site-packages` para ver `picamera2` y otros paquetes del sistema:

```bash
cd servidor
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
```

En la Mac, para el simulador basta con `python3 -m venv venv` y `source venv/bin/activate`.

**Probar sin el robot** (en la Pi, detén antes el puente con `sudo systemctl stop roomba-puente`):

```bash
cd servidor
.venv/bin/python datos_prueba.py             # (una vez) limpiezas pasadas para el Historial
.venv/bin/python app.py                      # en Mac: PUERTO=5050 (AirPlay ocupa el 5000)
.venv/bin/python puente_robot.py --simular   # robot simulado en lugar del ESP32
```

**Red propia** (`pi/red_propia.sh`, no se corre sola): la Pi emite la red «Roomba» con IP fija `10.42.0.1` (con `autoconnect-priority 100`, gana al Wi-Fi guardado al reiniciar). Mientras la emite, la Pi **no tiene internet** por Wi-Fi.

En la app: **Ajustes → Robot real**, deja `http://10.42.0.1:5000` (ya viene por defecto; en el hotspot de respaldo usa `http://<IP de la Pi>:5000`, con la IP de `hostname -I`) y toca **Probar conexión**. Si la Pi no contesta en 5 s, la app lo dice («¿El celular está en la red Roomba?»).

## 3. Cómo viajan los datos

| Conexión | Protocolo | Detalle |
|---|---|---|
| ESP32 ↔ Pi | Serial USB, 115200 baudios | Trama `S,...` cada **50 ms**; la Pi responde `M`, `C`, `X`, `R` y `Z` (abajo) |
| ESP32 → broker | **MQTT** | Temas `roomba/robot/...` (batería, estado, alerta, corriente, turbina) y paro desde la app MQTT |
| App ↔ Pi | **HTTP** | API REST en JSON (sección 4) |
| Cámara → App | **HTTP** | `http://10.42.0.1:8080/foto.jpg` y `/estado.json` (pestaña Cámara) |
| Alexa → Pi | **HTTPS** (túnel ngrok) | `POST /api/comando` con `"origen": "alexa"` y cabecera `X-API-Key` (carpeta `alexa/`) |

La app pide el estado cada 2 s (solo en la pantalla visible). Los comandos se guardan en la tabla `comandos`; el puente los lee y los manda al ESP32. Así la base de datos es el punto de comunicación entre dispositivos y de control en tiempo real.

Protecciones del puente (`servidor/puente_robot.py`):

- Una orden que lleva más de 10 s sin atenderse se descarta con un evento; si era «iniciar», su sesión se cierra.
- Rampa de motores: cada rueda sube como máximo `RAMPA_POR_TRAMA` = 40 por trama (0 → 450 en ~0.6 s); frenar es inmediato.
- Pausa con evento si no ve piso más de 2 s o si pasan 10 s sin poder avanzar.
- Reanudar vuelve al modo de antes de la pausa (`limpiando` o `regresando`).
- Si `t_ms` baja (el ESP32 se reinició), reinicia la odometría y pausa si se movía.
- Vigilante del puerto: 0.5 s sin tramas válidas mientras se mueve → `X` (una vez) y pausa; 5 s → reabre el puerto. Si se desconecta el USB, reintenta cada 2 s.
- Siempre usa la trama más nueva (salta las atrasadas).

### Protocolo ESP32 ↔ Pi

El ESP32 manda una línea cada 50 ms con 16 campos:

```
S,t_ms,encI,encD,yaw,tof0,tof1,tof2,piso,bump,ir,mV,mA,fuga,estado,alerta
```

- `piso`: número de 0 a 15, un bit por sensor TCRT5000 (1 = ve el borde): 1 = −65°, 2 = −20°, 4 = +20°, 8 = +65°.
- `bump`: bit 1 = microswitch izquierdo, bit 2 = derecho (3 = los dos).
- `yaw`: grados del MPU6050 (+ = a la derecha).
- `tof0..2` e `ir`: desde D20 van apagados y siempre en 0 (`USAR_TOF 0` en `config.h`).
- `mV` / `mA`: voltaje y corriente de la batería (INA219).
- `estado`: `ok`, `paro` o `fuga`. `alerta`: texto sin comas, `ninguna` si no hay.
- Las líneas que empiezan con `#` son diagnóstico del ESP32 y el puente las ignora.

La Pi manda:

| Comando | Qué hace |
|---|---|
| `M,vI,vD` | Velocidad de cada rueda (−1023 a 1023). Si pasan 0.5 s sin `M`, el ESP32 frena. |
| `C,turbina,cepillo,bomba` | Turbina en % (0 o de 50 a 100; la Pi usa 80) y bomba (0/1, pulsos de 0.2 s cada 20 s). El cepillo va con la turbina en el mismo MOSFET, así que el ESP32 ignora ese campo. |
| `X` | Paro. Se queda trabado hasta que llega `R`; el ESP32 avisa con `estado` = `paro` y la Pi pasa a `pausado`. |
| `R` | Quita el paro. La Pi lo manda al iniciar, al reanudar y al regresar (si el paro lo puso la propia Pi). |
| `Z` | Pone el yaw en 0 (al llegar al punto de inicio). |

Reglas de seguridad del ESP32 (aunque la Pi falle): con borde o bumper ninguna rueda va hacia adelante; con fuga se apagan turbina y bomba; con paro todo queda en 0.

Batería 3S, igual en la Pi y en el ESP32: 10.5 V = 0 % y 12.6 V = 100 % (`V_VACIA` y `V_LLENA` en `puente_robot.py`). Se carga aparte con eliminador (D19).

Prueba de banco del ESP32 sin la Pi: `python3 firmware/probar_esp32.py` (trama, paro, yaw) o `--ver` para ver los sensores en vivo (apretar bumper, tapar TCRT, mojar el sensor de fuga).

## 4. API

| Método | Ruta | Devuelve |
|---|---|---|
| GET | `/api/estado` | Modo, batería, voltaje, corriente, fuga, posición, sesión en curso y última sesión |
| GET | `/api/mapa` (`?sesion=id`) | Cuadrícula del mapa activo, celdas limpias, ruta, obstáculos, punto de inicio y robot |
| GET | `/api/sesiones` | Limpiezas terminadas con sus celdas |
| GET | `/api/tareas` | Tareas pendientes, en proceso y completadas |
| GET | `/api/eventos?limite=20` | Obstáculos, fugas, batería baja, comandos, voz… |
| GET | `/api/lecturas?minutos=30&puntos=120` | Lecturas para gráficas |
| POST | `/api/comando` | `{"accion": "iniciar" \| "pausar" \| "reanudar" \| "detener" \| "regresar" \| "manual", "zona", "tipo", "origen"}` |
| POST | `/api/manual` | Joystick: `{"avance": -1..1, "giro": -1..1, "turbina": true\|false}` |
| POST | `/api/tareas` | `{"zona", "tipo"}` |
| POST | `/api/estacion` | Alternativa HTTP para una estación base (sin uso desde D19) |

`zona`: `completa`, `izquierda` o `derecha`. `tipo`: `aspirar` o `aspirar_trapear`. `origen`: `app` o `alexa`.

`POST /api/comando` responde **409** con un mensaje si el robot no está en línea (sin lectura en 10 s), si hay fuga o batería < 20 % al iniciar, o si la orden no aplica al modo: `pausar` solo en `limpiando`/`regresando`, `reanudar` solo en `pausado`, `regresar` en `en_espera`, `limpiando` o `pausado`; `manual` en `en_espera` o `pausado`; `detener` siempre.

**Control manual:** `manual` pone al robot en modo `manual` (cierra la limpieza abierta). La pantalla Control manda `POST /api/manual` cada 150 ms; la API lo convierte a velocidades de rueda (`MANUAL_VEL` = 450 al avanzar, `MANUAL_GIRO` = 380 al girar) y lo guarda en la tabla `manual`, y el puente lo manda al ESP32 como `M` con la misma rampa de siempre. Seguridad: si la última orden tiene más de 0.4 s (soltaste el dedo, se cerró la app o se perdió el Wi-Fi) el robot frena y apaga la turbina; con 60 s sin órdenes vuelve a `en_espera`; el ESP32 sigue sin dejarlo avanzar con bumper o borde; y el paro por silencio del USB también aplica. `detener` sale del modo manual.

`POST /api/comando` responde **409** con un mensaje si el robot no está en línea (sin lectura en 10 s) o si la orden no aplica al modo: `pausar` solo en `limpiando`/`regresando`, `reanudar` solo en `pausado`, `regresar` en `en_espera`, `limpiando` o `pausado`; `detener` siempre. En `/api/estado`, `cargando` solo cuenta con `CARGA_POR_CONTACTOS = True` (hoy `False`, decisión D18).

## 5. Base de datos

**SQLite**: un archivo dentro de la Pi (`servidor/sweepsense.db`, o `sweepsense_mesa.db` / `sweepsense_piso.db` según el mapa). No necesita un servidor aparte (como MySQL/XAMPP), funciona sin internet y usa modo WAL para que la API lea mientras el puente escribe. Para verla: `sqlite3 servidor/sweepsense.db` o **DB Browser for SQLite**.

`servidor/esquema.sql` sigue el modelo entidad-relación del equipo (`sesiones`, `eventos`, `celdas_en_mapa` y la relación M:N `sesion_celda`) y agrega cinco tablas: `lecturas`, `estacion`, `comandos`, `tareas` y `manual` (última orden del joystick).

## 6. Indicadores de la app

Batería, voltaje y corriente, tiempo limpiando, cobertura (%), área limpiada (m²), obstáculos y sensor de fuga en tiempo real, con gráficas. En Historial: número de limpiezas, cobertura promedio, duración promedio y consumo de batería por minuto.

Si el robot no está en línea, los controles se desactivan y sale un aviso. **Detener** funciona también mientras regresa; **Regresar** se desactiva en `regresando`. Los datos que la Pi no tiene se muestran como «—».

## 7. Navegación de la expo (D20)

Sin ToF: el robot limpia en **serpiente** usando bumper, los 4 TCRT (la orilla del área se marca con cinta negra), el **giroscopio** del MPU6050 y la **cámara** de la Pi.

- `servidor/serpiente.py`: arranca en la esquina inferior izquierda; pasadas a lo largo, regreso a la esquina por las orillas, repaso cruzado a lo ancho (`NAV_REPASO`) y regreso final. Con MPU, cada giro termina en el rumbo exacto (0/90/180/270) y en las rectas sostiene el rumbo; sin MPU, giros por tiempo calibrados.
- `servidor/faro.py` (servicio `roomba-faro`): cámara (montada de cabeza) + ArUco 4x4 id 0 como faro para corregir la deriva del MPU, y el **Coral** para obstáculos chicos (persona, mascota, botella, taza, pelota…): al verlo a ~40 cm se acerca lento y se detiene a ~15 cm (bumper virtual).
- Área: `SWEEPSENSE_MAPA` = `expo` (3 × 3 m, celdas de 30 cm), `mesa` (1.10 × 2.40 m) o `piso` (0.89 × 2.40 m), estas dos con celdas de 10 cm; cada una con su base de datos.
- Configuración en la Pi: drop-ins de systemd, con copia en `pi/systemd/expo/` (`roomba-puente-navegacion.conf` y `roomba-api-mapa.conf`): `NAV_MODO=serpiente`, `NAV_VEL`, `NAV_GIRO`, `NAV_CM_S`, `NAV_GRADOS_S`, `NAV_TRIM_IZQ`, `NAV_ATRAS_S`, `NAV_FARO`, `FARO_X_M`, `FARO_Y_M`. El mapa debe ser el mismo en `roomba-api` y `roomba-puente`.
- Calibrar en cada superficie: `servidor/calibrar_serpiente.py recto` (cm en 4 s) y `giros` (solo sin MPU).
- La Pi no tiene internet con la red `Roomba`: el código se pasa con `git bundle` + `scp` y **siempre `sync`** antes de cortar la batería (un corte justo después de actualizar dejó `db.py` en 0 bytes).

## 8. Pendientes

- **Alexa (Javier, con apoyo de Carlos):** el esqueleto ya está en `alexa/` (modelo de voz es-MX, código de la skill, pruebas locales y guía paso a paso en `alexa/LEEME.md`) y la API pide la clave `X-API-Key` a las peticiones que llegan por un túnel (`servidor/seguridad.py`; la red local sigue sin clave). Falta: generar `API_CLAVE` en `servidor/.env` de la Pi, darle internet a la Pi (cable o USB del celular), activar el túnel (`alexa/tunel/`), crear la skill en la consola de Alexa y llenar `alexa/PRUEBAS.md` con un Echo o la app Alexa.
- **Recoger polvo:** el software ya manda la turbina al 80 %. Revisar en el robot que gire (la corriente `mA` debe subir al encenderla) y que haya succión en la entrada.
- **Bumper:** el software ya lo usa. Revisar con `probar_esp32.py --ver` que `bump` cambie a 1/2 al chocar; si no, es la pieza o el cableado.
- **Instalador:** cambiar `REPO` y `RAMA` en `pi/instalar_pi.sh` a este repositorio.
- **Diagrama:** `docs/arquitectura` todavía muestra la estación base y los ToF.
- **Respaldo:** copiar el `.db` de la Pi antes de la expo.

## Bumper, desnivel, MPU y turbina (rama integracion)

- El firmware manda, después de cada trama `S`, una línea `T,inclinacion,giro` (MPU6050). Una Pi sin este código la ignora.
- El puente escribe `/dev/shm/sweepsense_sensores.json` y `/api/estado` agrega `bumper {izq,der}`, `desnivel` (algún sensor de piso sin suelo), `inclinacion`, `giro`, `turbina` (%) y `manual` (modo manual activo). Valen `null` si el puente no manda datos.
- Acción `turbina` en `/api/comando` con `{"potencia": 0|50|75|100}`. Aplica al limpiar y al manejar a mano (la turbina necesita 50 % o más).
- Sin bomba de agua: la API rechaza `tipo: aspirar_trapear` salvo que el servidor arranque con `SWEEPSENSE_BOMBA=1`, y la app real solo ofrece «Aspirar» (en modo demo sigue disponible).
