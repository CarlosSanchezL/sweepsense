// config.ejemplo.h  (ESP32 del robot)
// COPIA este archivo como config.h y pon ahi tus datos reales.
// config.h NO se sube a GitHub ni a la boveda (esta en .gitignore).
// Este archivo de ejemplo si se sube: solo trae valores falsos.

// Wi-Fi: 2.4 GHz y WPA2. Dos redes (decision 15):
//  - Principal: la red "Roomba" que emite la Pi (pi/red_propia.sh).
//    Ahi la Pi siempre es 10.42.0.1.
//  - Respaldo: el hotspot del celular (u otra red). Ahi la IP de la Pi
//    cambia: se ve con  hostname -I  en la Pi.
// Si la principal no conecta en 10 s, el ESP32 prueba la de respaldo, y asi.
// Para usar solo una red, borra las 3 lineas WIFI2_SSID, WIFI2_PASS y MQTT_BROKER2.
#define WIFI_SSID     "Roomba"
#define WIFI_PASS     "CLAVE_DE_LA_RED_ROOMBA"
#define MQTT_BROKER   "10.42.0.1"      // IP fija de la Pi en la red Roomba

#define WIFI2_SSID    "NOMBRE_DEL_HOTSPOT"
#define WIFI2_PASS    "CLAVE_DEL_HOTSPOT"
#define MQTT_BROKER2  "172.20.10.5"    // IP de la Pi en el hotspot (hostname -I)

// Broker Mosquitto (la Raspberry Pi)
#define MQTT_PUERTO  1883
#define MQTT_USUARIO "roomba"
#define MQTT_CLAVE   "CLAVE_DEL_BROKER"
#define MQTT_ID      "roomba-esp32"   // cada dispositivo debe tener un ID distinto

// Temas (topics). Datos que MANDA el robot:
#define T_EN_LINEA   "roomba/robot/en_linea"       // online / offline
#define T_BATERIA    "roomba/robot/bateria"        // 0 a 100 (%)
#define T_ESTADO     "roomba/robot/estado"         // texto: ok, paro o fuga (D17)
#define T_DISTANCIA  "roomba/robot/distancia_min"  // mm
#define T_ALERTA     "roomba/robot/alerta"         // texto; "ninguna" = sin alerta
#define T_CORRIENTE  "roomba/robot/corriente"      // mA
#define T_TURBINA    "roomba/robot/turbina"        // 0 a 100 (%)

// Tema que RECIBE el robot:
#define T_COMANDO    "roomba/robot/comando"        // un numero (solo diagnostico), X (paro) o R (quita el paro)

// Interruptores para buscar fallas en el banco (si no estan, valen 1).
// 0 = no arranca el receptor IR de D15 (ir = 0 siempre), para ver si el
// cuelgue viene de sus interrupciones. 0 = sin Wi-Fi ni MQTT (la X solo
// llega por USB). En el robot de verdad van los dos en 1.
#define USAR_RECEPTOR_IR 0   // 2026-11-28: sin estacion base (D19), receptor IR quitado
#define USAR_WIFI        1
// 2026-11-29 (D20): los ToF y el PCF8574 se quitaron (la camara los reemplaza);
// el MPU6050 va directo a D21/D22 y los giros se cierran con su yaw.
#define USAR_TOF         0
#define USAR_IMU         1
