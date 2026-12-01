# Firmware integrado del ESP32 (etapa E8)

Programa completo del robot: trama a la Pi, comandos, sensores, motores, turbina, bomba, seguridad y MQTT. Protocolo: D17 de la bóveda. Pines: `pins.h` (copia exacta de la fase K2 del manual y del Mapa de pines).

| Archivo | Para qué |
|---|---|
| `sweepsense_esp32/sweepsense_esp32.ino` | El programa. Las constantes por confirmar están todas juntas al inicio |
| `sweepsense_esp32/pins.h` | Pines y direcciones I2C |
| `sweepsense_esp32/mqtt_robot.h` | MQTT, adaptado de E1 (el de `firmware_mqtt/e1_esp32_mqtt/` no se tocó) |
| `sweepsense_esp32/config.ejemplo.h` | Plantilla con valores falsos. Se sube a GitHub |
| `sweepsense_esp32/config.h` | Tus claves reales. **Solo en tu Mac** (está en `.gitignore`). Se copió del de E1 |
| `probar_esp32.py` | Prueba de banco por USB, sin la Pi |

## Versiones con las que compila (2026-11-24)

- `arduino-cli` 1.6.0 (Homebrew). También abre en el Arduino IDE 2.x.
- Núcleo **esp32:esp32 3.3.12** (Espressif, sobre ESP-IDF 5). Placa «ESP32 Dev Module» (`esp32:esp32:esp32`).
- Bibliotecas: PubSubClient 2.8, VL53L0X (Pololu) 1.3.1, Adafruit MPU6050 2.2.9, Adafruit Unified Sensor 1.1.15, Adafruit BusIO 1.17.4, Adafruit INA219 1.2.3, **IRremoteESP8266 2.9.0** (sí compila con el núcleo 3.x; no hizo falta IRremote).
- Resultado (2026-11-25): compila sin errores y sin advertencias en los archivos del sketch (`--warnings all`), también con `USAR_RECEPTOR_IR 0` y `USAR_WIFI 0`. Usa 79 % de la flash y 15 % de la RAM. Las únicas advertencias son de la biblioteca Adafruit INA219 (enums viejos) y no afectan.

## Compilar y cargar

```bash
cd ~/SweepSense
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/sweepsense_esp32
arduino-cli board list                       # para ver el puerto, p. ej. /dev/cu.usbserial-0001
arduino-cli upload -p /dev/cu.usbserial-0001 --fqbn esp32:esp32:esp32 firmware/sweepsense_esp32
```

- Si la carga se queda en `Connecting....`, mantén apretado el botón **BOOT** de la placa hasta que empiece a escribir.
- **D2 debe estar en bajo al cargar.** Si la carga falla con el módulo MOSFET de la turbina conectado, desconecta el cable de D2 mientras cargas.
- Antes de cargar, revisa que `config.h` tenga tu Wi-Fi, la IP de la Pi y la clave del broker (si cambió la IP después de reinstalar la Pi, cámbiala aquí).

## Errata del ADC en VP y VN (cuál arreglo quedó)

Quedó el arreglo **1** del encargo: en `setup()` se llama `sar_periph_ctrl_adc_oneshot_power_acquire()` (de `esp_private/sar_periph_ctrl.h`) y el ADC se queda encendido siempre (≈ 1 mA). Compila y enlaza con el núcleo 3.3.12, así que no se usó el plan B (leer la fuga cada 500 ms y volver a leer el pin A dentro de la interrupción).

## Constantes por confirmar (al inicio del `.ino`)

| Constante | Valor | Se confirma en |
|---|---|---|
| `UMBRAL_FUGA` | 1000 (de 4095) | E7: mira «fuga cruda» en la línea `#` que sale cada 5 s, seco y mojado, y pon el umbral a la mitad |
| `FUGA_SOSTENIDA_MS` | 500 ms | La lectura debe quedar arriba del umbral 0.5 s seguidos (2 lecturas más tras la primera, cada 250 ms) para marcar fuga. Filtra el ruido de los motores (2026-11-25) |
| `V_LLENA` | 12.3 V | E6 (decisión 2). Si cambia, cambiar también `V_LLENA` en `servidor/puente_robot.py` |
| `SIGNO_MOTOR_IZQ`, `SIGNO_MOTOR_DER` | +1, **−1** | Derecho **confirmado el 2026-11-25** (con `M,-300,-300` iba hacia adelante). Izquierdo por confirmar con `M,400,400` y llantas al aire |
| `SIGNO_ENC_IZQ`, `SIGNO_ENC_DER` | +1, **−1** | Derecho **confirmado el 2026-11-25** (en reversa `encD` subía). Izquierdo por confirmar: girando hacia adelante, `encI` y `encD` deben subir. **Pendiente:** con el mismo PWM `encI` contó ≈ 175/s y `encD` ≈ 320/s; no se corrigió con un factor |
| `SIGNO_YAW` | −1 | E2: girando el robot 90° a la derecha (visto desde arriba), `yaw` debe marcar ≈ +90 |
| `ZONA_MUERTA_GIRO` | 0.3 °/s | E2: quieto 1 min, el yaw no debe moverse más de 1–2° |
| `FRECUENCIA_TURBINA`, `BITS_TURBINA`, `RAMPA_TURBINA_MS` | 1 kHz, 8 bits, 1000 ms | E6 (decisión 6) |
| `PULSO_BOMBA_MS`, `CADA_PULSO_BOMBA_MS` | 200 ms, 20 000 ms | E6/E7 (decisión 4) |
| `REFLEJO_BORDE_Y_CHOQUE` | `true` | Decisión 5, confirmada el 2026-11-24 |
| `MODO_DIAGNOSTICO` | 1 | Déjalo en 1: la Pi ignora las líneas `#`. Ponlo en 0 si algo raro pasa con el lector de la Pi |

Las cuentas por vuelta del encoder (495 según el servidor) no están en el firmware: el ESP32 solo manda cuentas; la conversión a metros la hace la Pi (`CUENTAS_POR_VUELTA` en `puente_robot.py`).

## Qué hace, en corto

- **Trama** cada 200 ms con los 16 campos de D17. `tof` = 2000 si no hay nada enfrente, 0 si el sensor no arrancó o lleva 0.5 s sin dato. `piso` en 1 cuando el DO está en alto. `ir` = 1 (0xA1), 2 (0xA2) o 0 tras 500 ms sin código.
- **Comandos** por USB: `M`, `C`, `X`, `R`, `Z`. Por MQTT (`roomba/robot/comando`): `X` y `R`; un número solo se imprime (en E8 ya no prende el LED de D2, porque D2 es la turbina).
- **Seguridad** (`revisarSeguridad()`): 1) paro trabado con `X` hasta `R`; 2) con fuga, turbina y bomba apagadas; 3) 0.5 s sin `M` = motores a 0; 4) con borde o bumper, ninguna rueda hacia adelante (hacia atrás sí).
- **Turbina** con rampa de 1 s al subir y apagado inmediato. **Bomba** a pulsos de 0.2 s cada 20 s mientras `bomba` = 1.
- **MQTT**: batería (promedio de 1 s), estado, alerta, distancia mínima (1 por segundo), corriente (cambios de 20 mA) y turbina. Si no hay Wi-Fi o broker, el robot sigue igual y reintenta solo.
- **Avisos** por el puerto serie: siempre empiezan con `#`. Cada 5 s sale
  `# vueltas/s: N  vuelta max: N ms  fuga cruda: N  enc irq/s I: llegan/pasan D: llegan/pasan  wifi: ...  broker: ...  ram min: N`.
  El `loop()` debe dar cientos de vueltas por segundo y `vuelta max` debe ser de pocos ms (hasta ≈ 1.5 s cuando reconecta al broker). En `enc irq/s`, «llegan» son las interrupciones antes del filtro y «pasan» las que contaron: girando a mano deben ser casi iguales; con motores quietos, 0/0.
- **Perro guardián** (2026-11-25): si `loop()` no da una vuelta en 3 s (`TIEMPO_PERRO_MS`), el ESP32 se reinicia solo, imprime `task_wdt` y el backtrace (dónde se trabó). Al arrancar, motores, turbina y bomba se ponen en bajo antes que nada (y el TB6612 tiene pull-down en sus entradas mientras tanto). El perro se activa al final de `setup()`, así que la calibración de 2 s no lo dispara. Al arrancar sale `# Arranque por: ...` (encendido, boton o RTS, perro guardian del loop, bajo voltaje...).
- **Tormenta en un encoder**: si llegan más de 20 000 interrupciones/s (`LIMITE_IRQ_ENC`) se apaga esa interrupción 5 s, sale la alerta `enc_izq_ruido` o `enc_der_ruido` y se reintenta. Mientras está apagada, ese encoder no cuenta.
- **Reintentos** cada 5 s: PCF8574 y ToF que fallaron (uno por vez; si caen los 3 se arrancan todos), INA219 que no arrancó. Cada segundo se revisa el bus: si SDA queda en bajo o nadie contesta 2 s seguidos, se libera el bus (9 pulsos en SCL) sin reiniciar. El MPU6050 solo se despierta si regresa; si no arrancó en `setup()`, hay que reiniciar.
- **MQTT sin bloqueo**: si la conexión TCP se traba, publicar ya no espera (antes el núcleo 3.x podía esperar hasta 10 s por mensaje): se corta y se reconecta a los 5 s.
- **Interruptores de banco** (en `config.h`, valen 1 si no están): `USAR_RECEPTOR_IR 0` no arranca el receptor IR; `USAR_WIFI 0` no prende el Wi-Fi. Sirven para aislar el cuelgue.

### Alertas nuevas (2026-11-25)

| Alerta | Cuándo |
|---|---|
| `enc_izq_ruido`, `enc_der_ruido` | Tormenta de interrupciones en ese encoder: su interrupción está apagada o a prueba (se quita tras 1 s limpio) |
| `reinicio_falla` | Durante 60 s tras un reinicio por perro guardián o por un error del programa (panic) |
| `reinicio_bajo_voltaje` | Durante 60 s tras un reinicio por bajo voltaje (brownout) |
- Los sensores de piso usan `INPUT_PULLUP`: si un cable se suelta, ese bit marca «borde» y el reflejo no deja avanzar (falla segura).

## Pruebas de banco sin batería (ESP32 por USB, sensores al 3V3)

1. Carga el programa con los sensores conectados como en la protoboard y el robot **quieto** (calibra el giroscopio 2 s al arrancar).
2. `python3 firmware/probar_esp32.py` (busca el puerto solo; o `--puerto /dev/cu.usbserial-0001`). Hace 3 pruebas y dice OK o FALLA:
   1. Llegan ≈ 5 tramas por segundo, 16 campos, `t_ms` creciente.
   2. `X` → `paro`; `M,400,400` se ignora; `R` → `ok`. Si la `X` no dejó el paro puesto, **no manda la `M`** (movería las ruedas) y lo marca como FALLA.
   3. `Z` → `yaw` cerca de 0.
3. Contesta `s` para entrar al modo «ver» (o corre `--ver`) y revisa cada bloque:

| Bloque (K3) | Qué haces | Qué debe pasar |
|---|---|---|
| 3 ToF | Mano frente a cada sensor | `tof0` (izq., P0), `tof1` (centro, P1), `tof2` (der., P2) bajan; sin nada, 2000 |
| 4 INA219 | Nada | Sin batería `mV` ≈ 0 y `alerta` = `bateria_baja`. **No debe decir `ina_falla`** |
| 5 Yaw | Gira la protoboard/robot 90° a la derecha | `yaw` ≈ +90. Si da −90, `SIGNO_YAW` = +1 |
| 6 Piso | Tapa y destapa cada TCRT5000 (o levántalo de la mesa) | En la columna `piso` cambia un bit: de izquierda a derecha D19, D18, TX2, RX2 |
| 6 Bumper | Aprieta cada microswitch | `bump` = 1 |
| 6 IR | Estación base prendida, frente al receptor | `ir` = 1 o 2 |
| 6 Fuga | Moja el sensor | `fuga` = 1 y `estado` = `fuga`. Anota la «fuga cruda» seco y mojado |
| 7 Encoders | Gira cada llanta a mano hacia adelante | `encI` y `encD` suben. Si una baja, cambia su `SIGNO_ENC_*`. En la línea `#`, `enc irq/s` «llegan» ≈ «pasan» |
| 10 Seguridad | Ya lo hizo la prueba 2 | — |
| 11 MQTT | Con la Pi: `mosquitto_sub -h IP_DE_LA_PI -u roomba -P ... -t 'roomba/#' -v` | Llegan `en_linea online`, `bateria`, `estado`, `alerta`, `distancia_min`. `mosquitto_pub ... -t roomba/robot/comando -m X` → la trama dice `paro` |

Bloques 8 (motores) y 9 (turbina y bomba) **no se prueban sin 12 V**. Si tienes osciloscopio o un LED con resistencia: `M,600,600` (mándalo cada 0.2 s o se frena solo) debe dar PWM en D25 y D32; `C,80,0,1` da PWM en D2 (el LED azul se prende poco a poco) y un pulso de 0.2 s en D12 cada 20 s.

**Ojo (Arduino IDE):** el Monitor Serie no sirve para mandar `M` a mano: el freno por silencio lo apaga a los 0.5 s. Usa `probar_esp32.py` o la Pi.

## Cuelgue del 2026-11-25 (abierto)

Síntoma: tras conectar el receptor IR en D15, el ESP32 deja de mandar tramas y MQTT y por el serie sale la cola de la última línea repetida sin parar; con reset vuelve. Lo que se revisó en el código: nada escribe al puerto serie desde una interrupción ni desde otra tarea (el callback de MQTT corre dentro de `mqtt.loop()`; el de Wi-Fi solo guarda un número). Se encontró y arregló: publicar MQTT podía bloquear hasta 10 s por mensaje; `digitalRead()` en la interrupción del encoder (lento, no IRAM); una lectura fallida de un ToF salía como 2000 («libre»); sin perro guardián para el `loop()`.

Cómo aislarlo en el banco:
1. Con este firmware, si se vuelve a colgar, en ≤ 3 s debe reiniciarse solo y salir `task_wdt` con un backtrace: cópialo completo (dice en qué función estaba).
2. Mira `vuelta max` y `enc irq/s` en las líneas `#` de antes del cuelgue.
3. Prueba con `#define USAR_RECEPTOR_IR 0` en `config.h`; luego con `USAR_WIFI 0`. Si con uno se quita, el culpable es ese.

## Cómo se hizo (honesto)

El encargo pedía compilar después de cada bloque. El programa se escribió completo siguiendo el orden de K3 y se compiló al final: compiló a la primera, sin errores ni advertencias propias. `probar_esp32.py` se probó contra un ESP32 simulado (puerto serie virtual), no contra la placa real: la primera prueba real es la tuya.
