// sweepsense_esp32.ino  (ESP32 del robot, etapa E8)
//
// Firmware integrado del robot SweepSense. Junta en un solo programa lo de
// las etapas E1 a E7 (orden de la tabla K3 del manual de armado):
//   1. Trama: cada 50 ms manda a la Raspberry Pi, por el USB, la linea (D17)
//        S,t_ms,encI,encD,yaw,tof0,tof1,tof2,piso,bump,ir,mV,mA,fuga,estado,alerta
//   2. Comandos de la Pi:  M,vI,vD   C,turbina,cepillo,bomba   X   R   Z
//   3. Los 3 ToF (VL53L0X) con el PCF8574       4. INA219 (voltaje y corriente)
//   5. Yaw con el giroscopio del MPU6050        6. Piso, bumper, IR y fuga
//   7. Encoders                                 8. Motores (TB6612)
//   9. Turbina y bomba (MOSFET)                10. Reglas de seguridad
//  11. MQTT: bateria, estado, alerta, distancia, corriente y turbina
//
// Placa: "ESP32 Dev Module" (nucleo esp32 de Espressif, version 3.x)
// Archivos del sketch: pins.h, mqtt_robot.h y config.h (claves; NO se sube).
// Regla de oro: nada de delay() dentro de loop(). Todo se hace con millis(),
// porque un delay() deja al robot ciego y sin frenos mientras espera.

// =====================================================================
// Constantes que todavia hay que medir o confirmar (todas juntas aqui)
// =====================================================================

// 1 = imprime avisos que empiezan con "#" (la Pi los ignora); 0 = calla
#define MODO_DIAGNOSTICO 1

const int   UMBRAL_FUGA = 1000;        // POR CONFIRMAR (E7): lectura de D33 (0 a 4095) arriba de la cual hay agua
const unsigned long FUGA_SOSTENIDA_MS = 500;  // la lectura alta debe durar esto para ser fuga (filtra ruido de motores)
const int   HISTERESIS_FUGA = 200;     // la fuga se quita hasta que baja de UMBRAL_FUGA - 200 (para que no parpadee)

const float V_VACIA = 10.5;            // 0 % de bateria (D17 punto 8)
const float V_LLENA = 12.6;            // 100 %: 3S recien cargada con el eliminador (sin diodo, D18). POR CONFIRMAR en reposo

const int   SIGNO_MOTOR_IZQ = 1;       // POR CONFIRMAR en E5: -1 si la llanta izquierda gira al reves
const int   SIGNO_MOTOR_DER = -1;      // CONFIRMADO 2026-11-25 (banco): con M negativo la derecha iba hacia adelante
const int   SIGNO_ENC_IZQ = 1;         // POR CONFIRMAR en E5 (en reversa encI bajo: parece bien)
const int   SIGNO_ENC_DER = -1;        // CONFIRMADO 2026-11-25 (banco): en reversa encD subia
// PENDIENTE (2026-11-25): con el mismo PWM el izquierdo conto ~175/s y el
// derecho ~320/s. No se corrige con un factor hasta saber si es el motor, el
// encoder o pulsos perdidos (ver "enc irq/s" en la linea # de diagnostico).
const float SIGNO_YAW = -1.0;          // POR CONFIRMAR en E2: el MPU6050 da positivo al girar a la izquierda
const float ZONA_MUERTA_GIRO = 0.3;    // grados/s: giros mas chicos se ignoran para que el yaw no se mueva quieto

const int   FRECUENCIA_TURBINA = 1000; // Hz. POR CONFIRMAR (decision 6). Turbina y bomba usan la misma
const int   BITS_TURBINA = 8;          // 8 bits = valores de 0 a 255
const unsigned long RAMPA_TURBINA_MS = 1000;   // POR CONFIRMAR (decision 6): de 0 a 100 % en 1 s
const unsigned long PULSO_BOMBA_MS = 200;      // POR CONFIRMAR (decision 4): la bomba prende 0.2 s...
const unsigned long CADA_PULSO_BOMBA_MS = 20000; // ...cada 20 s mientras bomba = 1

const bool  REFLEJO_BORDE_Y_CHOQUE = true;     // decision 5 (confirmada el 2026-11-24): regla 4 de seguridad

const int   FRECUENCIA_MOTORES = 20000;  // Hz: 20 kHz no se oye
const int   BITS_MOTORES = 10;           // 10 bits = 0 a 1023, igual que el comando M

// Perro guardian: si loop() no da una vuelta en este tiempo, el ESP32 se
// reinicia solo (los motores no se quedan con el ultimo PWM). El loop mas
// lento posible es conectar al broker (~1.5 s), asi que 3 s le dan margen.
const uint32_t TIEMPO_PERRO_MS = 3000;

// Tormenta de interrupciones en un encoder: un pulso real llega cada ~370 us
// como minimo (~2700/s). Mas de esto por segundo es ruido: se apaga esa
// interrupcion un rato para que no se coma el procesador.
const unsigned long LIMITE_IRQ_ENC = 20000;     // interrupciones por segundo
const unsigned long PAUSA_ENC_RUIDO_MS = 5000;  // cuanto se queda apagada antes de reintentar

const unsigned long CADA_REINTENTO_SENSORES_MS = 5000;  // PCF8574, ToF e INA219 que fallaron
const unsigned long ALERTA_REINICIO_MS = 60000;         // cuanto dura la alerta de reinicio por falla

// =====================================================================

#include <Wire.h>
#include <VL53L0X.h>              // Pololu
#include <Adafruit_INA219.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <IRremoteESP8266.h>
#include <IRrecv.h>
#include <IRutils.h>
#include "esp_private/sar_periph_ctrl.h"  // para dejar el ADC siempre encendido (errata de VP/VN)
#include "esp_task_wdt.h"                 // perro guardian del loop
#include "esp_system.h"                   // por que se reinicio (esp_reset_reason)
#include "soc/gpio_reg.h"                 // leer los pines del encoder directo en la interrupcion
#include "driver/gpio.h"
#include "pins.h"
#include "config.h"

// Interruptores para buscar fallas en el banco (se pueden poner en config.h).
// 1 = funciona normal. Con 0 el receptor IR no se arranca (ir = 0 siempre)
// o el Wi-Fi no se prende (sin MQTT: la X solo llega por USB).
#ifndef USAR_RECEPTOR_IR
#define USAR_RECEPTOR_IR 1
#endif
#ifndef USAR_WIFI
#define USAR_WIFI 1
#endif
// 2026-11-28: con 0 no se arrancan ni se reintentan (el reintento con el bus I2C
// fallando puede bloquear el loop > 3 s y el perro reinicia el ESP32).
#ifndef USAR_TOF
#define USAR_TOF 1
#endif
#ifndef USAR_IMU
#define USAR_IMU 1
#endif

#include "mqtt_robot.h"

// ---------- Lo que viaja en la trama ----------
volatile long encI = 0;        // cuentas del encoder izquierdo (cambian dentro de una interrupcion)
volatile long encD = 0;        // cuentas del encoder derecho
// Diagnostico de encoders (indice 0 = izquierdo, 1 = derecho). Los cambia la interrupcion.
volatile uint32_t irqLlegan[2] = {0, 0};   // interrupciones que llegaron (antes del filtro)
volatile uint32_t irqPasan[2] = {0, 0};    // las que pasaron el filtro y contaron
enum EstadoEncoder { ENC_BIEN, ENC_APAGADO, ENC_A_PRUEBA };
EstadoEncoder ruidoEnc[2] = {ENC_BIEN, ENC_BIEN};
float inclinacion = 0;         // grados respecto a la vertical (acelerometro del MPU6050), sin signo
float giroDps = 0;             // velocidad de giro en grados/s (positivo = a la derecha)
float yaw = 0;                 // grados, 0 = hacia donde apuntaba al arrancar, crece a la derecha
int tof[3] = {0, 0, 0};        // mm: izquierdo (-40), central (0) y derecho (+40)
int piso = 0;                  // un bit por TCRT5000, 1 = ya no ve piso
int bump = 0;                  // bit 1 = izquierdo apretado, bit 2 = derecho
int ir = 0;                    // 0 = no ve el faro, 1 = LED izquierdo, 2 = LED derecho
int mV = 0;                    // voltaje del bus de 12 V
int mA = 0;                    // corriente del bus de 12 V
int fuga = 0;                  // 1 = hay agua
String estado = "ok";          // ok, paro o fuga
String alerta = "ninguna";

// ---------- Lo que pidio la Pi ----------
bool paro = false;             // true = llego X y no ha llegado R
int velocidadPedidaIzq = 0;    // -1023 a 1023
int velocidadPedidaDer = 0;
unsigned long ultimoComandoM = 0;
int turbinaPedida = 0;         // 0 o 50 a 100 %
int bombaPedida = 0;           // 0 o 1
unsigned long inicioCicloBomba = 0;

// ---------- Lo que de verdad se manda a motores, turbina y bomba ----------
int velocidadIzq = 0;
int velocidadDer = 0;
int turbinaObjetivo = 0;       // a donde quiere llegar la turbina (%)
float turbinaActual = 0;       // donde va la rampa (%)
bool bombaEncendida = false;   // true = toca hacer los pulsos de la bomba
unsigned long ultimaRampa = 0;

// ---------- Sensores ----------
VL53L0X sensoresTof[3];
const byte DIR_TOF[3] = {DIR_TOF_IZQ, DIR_TOF_CEN, DIR_TOF_DER};
bool tofListo[3] = {false, false, false};
unsigned long ultimaLecturaTof[3] = {0, 0, 0};
byte estadoPcf = 0b00001000;   // P0-P2 = XSHUT de los ToF; P3 siempre en 1 (entrada opcional)

Adafruit_INA219 ina(DIR_INA);
Adafruit_MPU6050 imu;
bool pcfListo = false, inaListo = false, imuListo = false;     // arrancaron en setup()
bool pcfResponde = true, inaResponde = true, imuResponde = true; // siguen contestando

float errorGiro = 0;           // lo que marca el giroscopio estando quieto (grados/s)
unsigned long ultimoGiroUs = 0;

#if USAR_RECEPTOR_IR
IRrecv receptorIr(PIN_IR);
decode_results resultadoIr;
#endif
unsigned long ultimoIr = 0;

int lecturasVoltaje[10];       // para promediar la bateria y que no brinque
int indiceVoltaje = 0;
int cuantasLecturas = 0;
int bateria = 0;               // %
int fugaCruda = 0;             // lectura de D33 sin procesar (para medir UMBRAL_FUGA)

// ---------- Relojes (millis) ----------
unsigned long ultimaTrama = 0;
unsigned long ultimoMqtt = 0;
unsigned long ultimoGiro = 0;
unsigned long ultimoIna = 0;
unsigned long ultimaFuga = 0;
unsigned long ultimaRevisionBus = 0;
unsigned long ultimoReporte = 0;
unsigned long ultimoReintento = 0;
long vueltas = 0;              // vueltas de loop() desde el ultimo reporte
unsigned long inicioVueltaUs = 0;
unsigned long vueltaMasLargaUs = 0;  // la vuelta de loop() mas lenta desde el ultimo reporte

// ---------- Bus I2C ----------
int revisionesBusMal = 0;      // revisiones seguidas con SDA pegada o sin nadie contestando
unsigned long ultimaLiberacionBus = 0;
int siguienteTofAReintentar = 0;

// ---------- Por que arranco (para avisar si fue el perro guardian) ----------
String alertaReinicio = "";    // "" = arranque normal

// ---------- Comandos por el puerto serie ----------
char lineaSerie[41];           // maximo 40 letras + el fin de texto
int largoLinea = 0;
bool lineaMuyLarga = false;


// =====================================================================
// setup(): en el orden de la seccion 4.4 del encargo
// =====================================================================
void setup() {
  // 1. Turbina y bomba apagadas lo antes posible. D2 tiene el LED azul y la
  //    turbina; D12 es pin de arranque y lleva su pull-down en la placa.
  pinMode(PIN_TURBINA, OUTPUT);
  digitalWrite(PIN_TURBINA, LOW);
  pinMode(PIN_BOMBA, OUTPUT);
  digitalWrite(PIN_BOMBA, LOW);
  //    Motores detenidos
  int pinesMotor[6] = {PIN_PWMA, PIN_AIN1, PIN_AIN2, PIN_PWMB, PIN_BIN1, PIN_BIN2};
  for (int i = 0; i < 6; i++) {
    pinMode(pinesMotor[i], OUTPUT);
    digitalWrite(pinesMotor[i], LOW);
  }

  // 2. Puerto serie (es de la Pi)
  Serial.begin(115200);
  avisar("SweepSense ESP32 arrancando");
  revisarPorQueArranco();

  // 3. Bus I2C a 100 kHz: hay empalmes y cables largos, no subir a 400 kHz
  // Los sensores se prenden junto con el ESP32: si se les habla de inmediato,
  // el INA219 y el MPU6050 a veces no contestan (visto el 2026-11-25 al
  // conectar el USB). En setup() si se vale esperar.
  delay(300);
  liberarBusI2c();   // por si un sensor quedo deteniendo SDA tras un reinicio
  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(100000);

  // 4 y 5. PCF8574 y los 3 ToF
#if USAR_TOF
  iniciarTof();
#endif

  // 6. INA219
  iniciarIna();

  // 7. MPU6050 (tarda 2 s: el robot debe estar quieto)
#if USAR_IMU
  iniciarImu();
#endif

  // 8. Piso, bumper y receptor IR
  // Los TCRT5000 con INPUT_PULLUP: si un cable se suelta, el pin lee alto
  // (= "no ve piso") y el reflejo de seguridad no deja avanzar. Es lo seguro.
  pinMode(PIN_PISO_1, INPUT_PULLUP);
  pinMode(PIN_PISO_2, INPUT_PULLUP);
  pinMode(PIN_PISO_3, INPUT_PULLUP);
  pinMode(PIN_PISO_4, INPUT_PULLUP);
  pinMode(PIN_BUMP_I, INPUT_PULLUP);   // el microswitch cierra a GND
  pinMode(PIN_BUMP_D, INPUT_PULLUP);
#if USAR_RECEPTOR_IR
  receptorIr.enableIRIn();
#else
  avisar("Receptor IR apagado (USAR_RECEPTOR_IR = 0)");
#endif

  // 9. Encoders
  iniciarEncoders();

  // 10. PWM de motores, turbina y bomba (todo en 0)
  iniciarActuadores();

  // 11. MQTT (no espera al Wi-Fi: la trama empieza a salir ya)
#if USAR_WIFI
  mqttIniciar();
#else
  avisar("Wi-Fi apagado (USAR_WIFI = 0): sin MQTT");
#endif

  // 12. Perro guardian. Va al final a proposito: setup() tarda mas de 2 s
  //     (calibracion del giroscopio) y no debe reiniciarlo. loop() lo
  //     alimenta solo en cada vuelta (lo hace el nucleo, antes de llamar a loop).
  iniciarPerroGuardian();

  avisar("Listo. Trama cada 50 ms");
  ultimoReporte = millis();
  inicioVueltaUs = micros();
}

// El perro del nucleo ya existe (5 s, solo vigila el nucleo 0). Se baja a
// TIEMPO_PERRO_MS y se le agrega la tarea de loop(). Si salta, el ESP32
// imprime "task_wdt" y por donde iba (backtrace) y se reinicia.
void iniciarPerroGuardian() {
  esp_task_wdt_config_t configuracion = {
    .timeout_ms = TIEMPO_PERRO_MS,
    .idle_core_mask = (1 << 0),         // igual que antes: vigila la tarea ociosa del nucleo 0
    .trigger_panic = true,              // true = reinicia; false solo avisaria
  };
  if (esp_task_wdt_reconfigure(&configuracion) != ESP_OK) {
    avisar("Perro guardian: no se pudo cambiar el tiempo (queda en 5 s)");
  }
  enableLoopWDT();
  avisar("Perro guardian activo: " + String(TIEMPO_PERRO_MS) + " ms");
}

// Si el arranque fue por una falla (perro guardian, error o bajo voltaje),
// se avisa en la linea # y en la alerta durante ALERTA_REINICIO_MS, para que
// la Pi y la app se enteren de que el robot se reinicio solo.
void revisarPorQueArranco() {
  esp_reset_reason_t razon = esp_reset_reason();
  String texto;
  switch (razon) {
    case ESP_RST_POWERON:  texto = "encendido"; break;
    case ESP_RST_EXT:      texto = "boton o RTS"; break;
    case ESP_RST_SW:       texto = "por programa"; break;
    case ESP_RST_PANIC:    texto = "error del programa (panic)"; alertaReinicio = "reinicio_falla"; break;
    case ESP_RST_INT_WDT:  texto = "perro de interrupciones"; alertaReinicio = "reinicio_falla"; break;
    case ESP_RST_TASK_WDT: texto = "perro guardian del loop"; alertaReinicio = "reinicio_falla"; break;
    case ESP_RST_WDT:      texto = "otro perro guardian"; alertaReinicio = "reinicio_falla"; break;
    case ESP_RST_BROWNOUT: texto = "bajo voltaje (brownout)"; alertaReinicio = "reinicio_bajo_voltaje"; break;
    default:               texto = "codigo " + String((int)razon); break;
  }
  avisar("Arranque por: " + texto);
}


// =====================================================================
// loop(): sin delay(), cada funcion hace su parte y regresa rapido
// =====================================================================
void loop() {
#if USAR_WIFI
  mqttMantener();          // Wi-Fi y broker (no se atora)
#endif
  leerComandosSerie();     // M, C, X, R y Z que manda la Pi por USB
  leerComandosMqtt();      // X y R que llegan por roomba/robot/comando
  leerSensores();          // ToF, piso, bumper, IR, fuga e INA219 (cada uno a su ritmo)
  revisarEncoders();       // cada segundo: cuenta interrupciones y corta una tormenta
  reintentarSensores();    // cada 5 s: vuelve a arrancar lo que fallo
  actualizarYaw();         // giroscopio, cada 10 ms
  revisarSeguridad();      // las 4 reglas: mandan sobre cualquier comando
  moverMotores();
  moverTurbinaYBomba();

  // 2026-11-28: trama cada 50 ms (antes 200) para que los giros por tiempo de la Pi
  // salgan precisos (+-5 grados en vez de +-20). El MQTT sigue cada 200 ms.
  if (millis() - ultimaTrama >= 50) {
    ultimaTrama = millis();
    armarAlerta();
    mandarTrama();         // la linea S,... para la Pi
  }
#if USAR_WIFI
  if (millis() - ultimoMqtt >= 200) {
    ultimoMqtt = millis();
    publicarMqtt();        // bateria, estado, alerta, distancia, corriente, turbina
  }
#endif

  reportarDiagnostico();   // cada 5 s, una linea "#" con vueltas por segundo
  vueltas++;

  // Cuanto tardo esta vuelta: si algo bloquea el loop se ve aqui en ms
  unsigned long ahoraUs = micros();
  if (ahoraUs - inicioVueltaUs > vueltaMasLargaUs) {
    vueltaMasLargaUs = ahoraUs - inicioVueltaUs;
  }
  inicioVueltaUs = ahoraUs;
}


// =====================================================================
// Bloque 1: la trama (los 16 campos en el orden exacto de D17)
// =====================================================================
void mandarTrama() {
  Serial.print("S,");
  Serial.print(millis());  Serial.print(",");
  Serial.print(encI);      Serial.print(",");
  Serial.print(encD);      Serial.print(",");
  Serial.print(yaw, 1);    Serial.print(",");
  Serial.print(tof[0]);    Serial.print(",");
  Serial.print(tof[1]);    Serial.print(",");
  Serial.print(tof[2]);    Serial.print(",");
  Serial.print(piso);      Serial.print(",");
  Serial.print(bump);      Serial.print(",");
  Serial.print(ir);        Serial.print(",");
  Serial.print(mV);        Serial.print(",");
  Serial.print(mA);        Serial.print(",");
  Serial.print(fuga);      Serial.print(",");
  Serial.print(estado);    Serial.print(",");
  Serial.println(alerta);
  // Linea aparte (la trama S sigue con sus 16 campos): inclinacion y giro del MPU para la app.
  // El puente de la Pi la lee; una Pi vieja la ignora como cualquier linea que no es S.
  Serial.print("T,");
  Serial.print(inclinacion, 1); Serial.print(",");
  Serial.println(giroDps, 1);
}

// Junta las alertas con "+" (sin comas ni espacios, para no romper la trama)
void agregarAlerta(String &texto, String nueva) {
  if (texto.length() > 0) {
    texto += "+";
  }
  texto += nueva;
}

void armarAlerta() {
  String texto = "";
#if USAR_TOF
  if (!tofFunciona(0)) agregarAlerta(texto, "tof_izq_falla");
  if (!tofFunciona(1)) agregarAlerta(texto, "tof_cen_falla");
  if (!tofFunciona(2)) agregarAlerta(texto, "tof_der_falla");
#endif
#if USAR_IMU
  if (!imuListo || !imuResponde) agregarAlerta(texto, "imu_falla");
#endif
  if (!inaListo || !inaResponde) agregarAlerta(texto, "ina_falla");
#if USAR_TOF
  if (!pcfListo || !pcfResponde) agregarAlerta(texto, "pcf_falla");
#endif
  // Sin bateria conectada el INA219 si contesta (va al 3V3) pero marca 0 V:
  // sale bateria_baja y es normal en el banco de pruebas.
  if (inaListo && inaResponde && bateria < 20) agregarAlerta(texto, "bateria_baja");
  if (mA >= 3200) agregarAlerta(texto, "ina_saturado");
  if (ruidoEnc[0] != ENC_BIEN) agregarAlerta(texto, "enc_izq_ruido");
  if (ruidoEnc[1] != ENC_BIEN) agregarAlerta(texto, "enc_der_ruido");
  if (alertaReinicio.length() > 0 && millis() < ALERTA_REINICIO_MS) agregarAlerta(texto, alertaReinicio);
  if (texto.length() == 0) {
    texto = "ninguna";
  }
  alerta = texto;
}


// =====================================================================
// Bloque 2: comandos por el puerto serie
// =====================================================================

// Lee letra por letra lo que haya llegado, sin esperar. Cuando llega el
// salto de linea, procesa la linea completa.
void leerComandosSerie() {
  while (Serial.available() > 0) {
    char letra = Serial.read();
    if (letra == '\r') {
      continue;                       // por si alguien manda \r\n
    }
    if (letra == '\n') {
      if (!lineaMuyLarga && largoLinea > 0) {
        lineaSerie[largoLinea] = '\0';
        procesarComando(lineaSerie);
      }
      largoLinea = 0;
      lineaMuyLarga = false;
    } else if (largoLinea < 40) {
      lineaSerie[largoLinea] = letra;
      largoLinea++;
    } else {
      lineaMuyLarga = true;           // mas de 40 letras: se descarta toda la linea
    }
  }
}

void procesarComando(char* linea) {
  int a, b, c;
  if (linea[0] == 'M' && sscanf(linea, "M,%d,%d", &a, &b) == 2) {
    if (paro) {
      return;                         // con el paro trabado se ignora M
    }
    velocidadPedidaIzq = constrain(a, -1023, 1023);
    velocidadPedidaDer = constrain(b, -1023, 1023);
    ultimoComandoM = millis();        // para el freno por silencio
  } else if (linea[0] == 'C' && sscanf(linea, "C,%d,%d,%d", &a, &b, &c) == 3) {
    if (paro) {
      return;                         // con el paro trabado se ignora C
    }
    // Turbina: 0 = apagada; de 1 a 49 se sube a 50 (Alimentacion pide 50 % o mas)
    if (a <= 0) {
      turbinaPedida = 0;
    } else if (a < 50) {
      turbinaPedida = 50;
    } else if (a > 100) {
      turbinaPedida = 100;
    } else {
      turbinaPedida = a;
    }
    // b (cepillo) se ignora: el N20 va con la turbina en el mismo MOSFET (D2)
    int bombaNueva = (c != 0) ? 1 : 0;
    if (bombaNueva == 1 && bombaPedida == 0) {
      inicioCicloBomba = millis();    // el primer pulso sale enseguida
    }
    bombaPedida = bombaNueva;
  } else if (strcmp(linea, "X") == 0) {
    activarParo();
  } else if (strcmp(linea, "R") == 0) {
    quitarParo();
  } else if (strcmp(linea, "Z") == 0) {
    yaw = 0;
  } else {
    avisar("Comando desconocido: " + String(linea));
  }
}

// X: todo a 0 al instante y se queda trabado hasta R
void activarParo() {
  paro = true;
  velocidadPedidaIzq = 0;
  velocidadPedidaDer = 0;
  turbinaPedida = 0;
  bombaPedida = 0;
  apagarTodo();
}

// R: quita el paro pero NO arranca nada solo; espera el siguiente C y M
void quitarParo() {
  paro = false;
}

// Comandos que llegaron por MQTT (los guarda mqtt_robot.h)
void leerComandosMqtt() {
  if (paroRecibido) {
    paroRecibido = false;
    activarParo();
    avisar("X por MQTT: paro trabado");
  }
  if (reanudarRecibido) {
    reanudarRecibido = false;
    quitarParo();
    avisar("R por MQTT: paro quitado");
  }
  if (comandoRecibido != -1) {
    // En E1 el 1 prendia el LED de D2. En E8 D2 es la turbina: solo se muestra.
    avisar("Comando numerico por MQTT (no hace nada en E8): " + String(comandoRecibido));
    comandoRecibido = -1;
  }
}


// =====================================================================
// Bloque 3: PCF8574 y los 3 ToF
// =====================================================================

// Escribe un byte al PCF8574. Regresa true si contesto.
bool escribirPcf(byte valor) {
  Wire.beginTransmission(DIR_PCF);
  Wire.write(valor);
  return Wire.endTransmission() == 0;
}

// Regresa true si alguien contesta en esa direccion del bus I2C
bool contestaEnBus(byte direccion) {
  Wire.beginTransmission(direccion);
  return Wire.endTransmission() == 0;
}

void iniciarTof() {
  // Los 3 ToF salen de fabrica con la misma direccion (0x29). Se apagan los 3
  // con XSHUT y se prenden de uno en uno para darle a cada uno la suya.
  estadoPcf = 0b00001000;               // P0, P1, P2 en 0 (apagados); P3 en 1
  pcfListo = escribirPcf(estadoPcf);
  pcfResponde = pcfListo;
  for (int i = 0; i < 3; i++) {
    tofListo[i] = false;                // con XSHUT en 0 los 3 quedaron reiniciados
  }
  delay(10);
  if (!pcfListo) {
    avisar("PCF8574 no contesta: los ToF no se pueden arrancar");
    return;
  }
  for (int i = 0; i < 3; i++) {
    estadoPcf = estadoPcf | (1 << i);   // prende este sin apagar los anteriores
    escribirPcf(estadoPcf);
    delay(10);
    arrancarTof(i);
  }
}

// Arranca el ToF i, que ya debe estar prendido (XSHUT en 1) y en 0x29
void arrancarTof(int i) {
  sensoresTof[i] = VL53L0X();           // objeto nuevo: la biblioteca le vuelve a hablar a 0x29
  sensoresTof[i].setTimeout(100);
  if (sensoresTof[i].init()) {
    sensoresTof[i].setAddress(DIR_TOF[i]);
    sensoresTof[i].startContinuous();
    tofListo[i] = true;
    tof[i] = 2000;
    ultimaLecturaTof[i] = millis();
    avisar("ToF " + String(i) + " listo en 0x" + String(DIR_TOF[i], HEX));
  } else {
    // Se vuelve a apagar: si se queda prendido en 0x29 choca con el siguiente
    tofListo[i] = false;
    estadoPcf = estadoPcf & ~(1 << i);
    escribirPcf(estadoPcf);
    avisar("ToF " + String(i) + " no arranco");
  }
}

// Reinicia solo el ToF i con su XSHUT, sin tocar a los que si funcionan
// (ellos siguen en 0x30-0x32, asi que el unico en 0x29 es este).
void reiniciarUnTof(int i) {
  estadoPcf = estadoPcf & ~(1 << i);
  escribirPcf(estadoPcf);
  delay(2);                             // excepcion a "sin delay": 2 ms, y solo cuando un ToF fallo
  estadoPcf = estadoPcf | (1 << i);
  escribirPcf(estadoPcf);
  delay(2);                             // el VL53L0X tarda 1.2 ms en despertar
  arrancarTof(i);
}

// Un ToF funciona si arranco y mando un dato en el ultimo medio segundo
bool tofFunciona(int i) {
  return tofListo[i] && (millis() - ultimaLecturaTof[i] <= 500);
}

// Lee los ToF SIN esperar. readRangeContinuousMillimeters() de la biblioteca
// se queda esperando el dato (unos 33 ms por sensor); aqui solo se pregunta
// si ya hay dato, y si no, se sigue con lo demas. Es lo mismo que hace la
// biblioteca por dentro, pero sin el ciclo de espera.
void leerTof() {
  for (int i = 0; i < 3; i++) {
    if (!tofListo[i]) {
      tof[i] = 0;                       // 0 = la navegacion lo ve como obstaculo (lo seguro)
      continue;
    }
    byte hayDato = sensoresTof[i].readReg(VL53L0X::RESULT_INTERRUPT_STATUS);
    // Si el I2C fallo, readReg da 0xFF y pareceria que hay dato: se revisa last_status
    if (sensoresTof[i].last_status == 0 && (hayDato & 0x07) != 0) {
      unsigned int mm = sensoresTof[i].readReg16Bit(VL53L0X::RESULT_RANGE_STATUS + 10);
      // 0 = el I2C funciono. 0xFFFF = no llego ningun byte (el sensor nunca da
      // eso); sin este filtro una lectura fallida salia como 2000 = "libre".
      bool lecturaOk = (sensoresTof[i].last_status == 0) && (mm != 0xFFFF);
      sensoresTof[i].writeReg(VL53L0X::SYSTEM_INTERRUPT_CLEAR, 0x01);
      if (lecturaOk) {
        if (mm >= 2000) {
          mm = 2000;                    // 8190 o mas = no hay nada enfrente
        }
        tof[i] = mm;
        ultimaLecturaTof[i] = millis();
      }
    }
    if (!tofFunciona(i)) {
      tof[i] = 0;                       // se callo: se trata como obstaculo
    }
  }
}


// =====================================================================
// Bloque 4: INA219 (voltaje y corriente) y bateria
// =====================================================================
void iniciarIna() {
  // Hasta 3 intentos: recien prendido puede no contestar al primero
  for (int intento = 0; intento < 3 && !inaListo; intento++) {
    if (intento > 0) {
      delay(100);
    }
    inaListo = ina.begin();
  }
  if (inaListo) {
    // Calibracion por defecto: hasta 32 V y 3.2 A. Arriba de 3.2 A se satura.
    ina.setCalibration_32V_2A();
    avisar("INA219 listo");
  } else {
    avisar("INA219 no contesta");
  }
}

void leerIna() {
  if (!inaListo) {
    mV = 0;
    mA = 0;
    return;
  }
  float voltios = ina.getBusVoltage_V();
  float miliamperes = ina.getCurrent_mA();
  bool respondiaAntes = inaResponde;
  inaResponde = ina.success();
  if (!inaResponde) {
    return;
  }
  if (!respondiaAntes) {
    // Volvio a contestar. Si se apago, perdio la calibracion y la corriente
    // saldria en 0 para siempre: se le vuelve a mandar.
    ina.setCalibration_32V_2A();
    avisar("INA219 volvio a contestar");
    return;                             // esta lectura de corriente no sirve
  }
  mV = voltios * 1000;
  mA = miliamperes;
  if (mA > 3200) {
    mA = 3200;                          // ya esta saturado: no tiene caso mandar mas
  }

  // Promedio de las ultimas 10 lecturas (1 s) para que el % no brinque
  lecturasVoltaje[indiceVoltaje] = mV;
  indiceVoltaje = (indiceVoltaje + 1) % 10;
  if (cuantasLecturas < 10) {
    cuantasLecturas++;
  }
  long suma = 0;
  for (int i = 0; i < cuantasLecturas; i++) {
    suma += lecturasVoltaje[i];
  }
  float vPromedio = suma / cuantasLecturas / 1000.0;
  bateria = calcularBateria(vPromedio);
}

// Bateria en %: la misma formula que usa la Pi (D17 punto 8)
int calcularBateria(float v) {
  int porcentaje = round((v - V_VACIA) / (V_LLENA - V_VACIA) * 100);
  if (porcentaje < 0) porcentaje = 0;
  if (porcentaje > 100) porcentaje = 100;
  return porcentaje;
}


// =====================================================================
// Bloque 5: yaw con el giroscopio del MPU6050
// =====================================================================
void iniciarImu() {
  // Hasta 3 intentos: recien prendido puede no contestar al primero
  for (int intento = 0; intento < 3 && !imuListo; intento++) {
    if (intento > 0) {
      delay(100);
    }
    imuListo = imu.begin(DIR_IMU, &Wire);
  }
  if (!imuListo) {
    avisar("MPU6050 no contesta: el yaw se queda en 0");
    return;
  }
  imu.setGyroRange(MPU6050_RANGE_500_DEG);
  imu.setFilterBandwidth(MPU6050_BAND_21_HZ);

  // Calibracion: con el robot quieto, lo que marque el giro es error del sensor
  avisar("Calibrando giroscopio: no muevas el robot 2 s");
  float suma = 0;
  int muestras = 0;
  unsigned long inicio = millis();
  while (millis() - inicio < 2000) {
    sensors_event_t acel, giro, temp;
    imu.getEvent(&acel, &giro, &temp);
    suma += giro.gyro.z * 57.2958;      // rad/s a grados/s
    muestras++;
    delay(10);                          // en setup() si se vale esperar
  }
  errorGiro = suma / muestras;
  yaw = 0;
  ultimoGiroUs = micros();
  avisar("Giroscopio listo. Error: " + String(errorGiro, 3) + " grados/s");
}

void actualizarYaw() {
  if (!imuListo || !imuResponde) {
    ultimoGiroUs = micros();            // para no sumar un salto cuando regrese
    return;
  }
  if (millis() - ultimoGiro < 10) {
    return;                             // cada 10 ms
  }
  ultimoGiro = millis();

  sensors_event_t acel, giro, temp;
  imu.getEvent(&acel, &giro, &temp);

  // Se usa el tiempo real que paso, no 10 ms fijos: el loop no siempre tarda igual
  unsigned long ahoraUs = micros();
  float dt = (ahoraUs - ultimoGiroUs) / 1000000.0;
  ultimoGiroUs = ahoraUs;

  float giroZ = giro.gyro.z * 57.2958 - errorGiro;   // grados/s sin el error
  if (fabs(giroZ) < ZONA_MUERTA_GIRO) {
    giroZ = 0;
  }
  yaw = yaw + SIGNO_YAW * giroZ * dt;
  giroDps = SIGNO_YAW * giroZ;

  // Inclinacion total: angulo entre el eje Z de la placa y la vertical (no depende de hacia
  // donde mire el robot). Con filtro suave para que los baches no la disparen.
  float norma = sqrt(acel.acceleration.x * acel.acceleration.x + acel.acceleration.y * acel.acceleration.y + acel.acceleration.z * acel.acceleration.z);
  if (norma > 4.0) {
    float cosT = fabs(acel.acceleration.z) / norma;
    if (cosT > 1) cosT = 1;
    inclinacion = inclinacion + 0.05 * (acos(cosT) * 57.2958 - inclinacion);
  }

  // Siempre entre -180 y 180
  while (yaw > 180) yaw -= 360;
  while (yaw < -180) yaw += 360;
}


// =====================================================================
// Bloque 6: piso, bumper, IR y fuga (y el ritmo de cada sensor)
// =====================================================================
void leerSensores() {
  unsigned long ahora = millis();

#if USAR_TOF
  leerTof();                            // en cada vuelta, sin esperar
#endif

  // Piso: DO en alto = ya no ve piso = bit en 1
  piso = 0;
  if (digitalRead(PIN_PISO_1) == HIGH) piso = piso | 1;   // RX2, -65
  if (digitalRead(PIN_PISO_2) == HIGH) piso = piso | 2;   // TX2, -20
  if (digitalRead(PIN_PISO_3) == HIGH) piso = piso | 4;   // D18, +20
  if (digitalRead(PIN_PISO_4) == HIGH) piso = piso | 8;   // D19, +65

  // Bumper: el microswitch cierra a GND, apretado = LOW
  // 2026-11-28: un bit por lado (1 = izquierdo, 2 = derecho, 3 = los dos) para que la
  // Pi sepa hacia donde girar. La Pi lo usa como "verdadero si no es 0".
  bump = 0;
  if (digitalRead(PIN_BUMP_I) == LOW) bump = bump | 1;
  if (digitalRead(PIN_BUMP_D) == LOW) bump = bump | 2;

  leerIr();

  if (ahora - ultimoIna >= 100) {       // INA219 cada 100 ms
    ultimoIna = ahora;
    leerIna();
  }

  if (ahora - ultimaFuga >= 250) {      // fuga cada 250 ms
    ultimaFuga = ahora;
    leerFuga();
  }

  if (ahora - ultimaRevisionBus >= 1000) {   // cada segundo: siguen contestando?
    ultimaRevisionBus = ahora;
    revisarBusI2c();
  }
}

// Revisa que el PCF8574 y el MPU6050 contesten y que el bus no este pegado.
// Si SDA se queda en bajo (un sensor se trabo a media lectura, p. ej. por
// ruido de los motores) nadie puede hablar: se libera como en el arranque.
void revisarBusI2c() {
  if (pcfListo) pcfResponde = contestaEnBus(DIR_PCF);
  if (imuListo) {
    bool respondiaAntes = imuResponde;
    imuResponde = contestaEnBus(DIR_IMU);
    if (imuResponde && !respondiaAntes) {
      // Si se apago, el MPU6050 despierta dormido y daria giro 0 siempre.
      // Se despierta y se le vuelven a poner rango y filtro. No se usa
      // imu.begin(): tarda 0.3 s y espera el reset en un while sin limite.
      Wire.beginTransmission(DIR_IMU);
      Wire.write(0x6B);                 // PWR_MGMT_1
      Wire.write(0x01);                 // despierto, reloj del giroscopio X
      Wire.endTransmission();
      imu.setGyroRange(MPU6050_RANGE_500_DEG);
      imu.setFilterBandwidth(MPU6050_BAND_21_HZ);
      avisar("MPU6050 volvio a contestar");
      ultimoGiroUs = micros();          // no sumar el tiempo que estuvo fuera
    }
  }

  // Entre lecturas el bus debe estar libre (SDA en alto). Se lee el pin
  // directo porque esta conectado al I2C, no como GPIO normal.
  bool sdaPegada = (gpio_get_level((gpio_num_t)PIN_SDA) == 0);
  bool habiaAlguien = pcfListo || imuListo || inaListo;
  bool nadieContesta = habiaAlguien && !(pcfListo && pcfResponde) &&
                       !(imuListo && imuResponde) && !(inaListo && inaResponde);
  if (sdaPegada || nadieContesta) {
    revisionesBusMal++;
  } else {
    revisionesBusMal = 0;
  }
  // 2 revisiones seguidas (2 s) y como maximo una vez cada 10 s
  if (revisionesBusMal >= 2 && millis() - ultimaLiberacionBus >= 10000) {
    ultimaLiberacionBus = millis();
    revisionesBusMal = 0;
    avisar(String("I2C trabado (") + (sdaPegada ? "SDA en bajo" : "nadie contesta") + "): liberando el bus");
    Wire.end();
    liberarBusI2c();                    // ~0.1 ms
    Wire.begin(PIN_SDA, PIN_SCL);
    Wire.setClock(100000);
  }
}

// Cada CADA_REINTENTO_SENSORES_MS vuelve a arrancar lo que fallo, de uno en
// uno para que la pausa sea corta. En setup() solo se arrancaban una vez y,
// si el PCF8574 dejaba de contestar (visto el 2026-11-25 tras girar los
// motores), los ToF no regresaban hasta reiniciar.
// Ojo: init() de un ToF que contesta tarda unas decenas de ms (y hasta unos
// cientos si contesta a medias, por su setTimeout de 100 ms). Es la unica
// pausa larga del loop y solo pasa cuando algo ya fallo; el perro (3 s) no salta.
void reintentarSensores() {
  if (millis() - ultimoReintento < CADA_REINTENTO_SENSORES_MS) {
    return;
  }
  ultimoReintento = millis();

  // INA219 que no arranco en setup()
  if (!inaListo) {
    inaListo = ina.begin();
    if (inaListo) {
      ina.setCalibration_32V_2A();
      inaResponde = true;
      avisar("INA219 arranco en el reintento");
    }
  }

#if !USAR_TOF
  return;                               // ToF apagados: nada mas que reintentar
#endif
  // PCF8574: si no arranco nunca, se arranca todo (PCF y los 3 ToF)
  if (!pcfListo) {
    if (contestaEnBus(DIR_PCF)) {
      avisar("PCF8574 contesta: arrancando los ToF");
      iniciarTof();
    }
    return;
  }
  if (!pcfResponde) {
    // Arranco pero ahora no contesta. Los ToF pueden seguir bien (el PCF8574
    // solo sostiene los XSHUT): se espera a que regrese.
    return;
  }

  int cuantosFallan = 0;
  for (int i = 0; i < 3; i++) {
    if (!tofFunciona(i)) cuantosFallan++;
  }
  if (cuantosFallan == 0) {
    return;
  }
  if (cuantosFallan == 3) {
    // Los 3 caidos: quiza el PCF8574 se reinicio y los prendio todos juntos
    // en 0x29. Se arranca todo desde cero.
    avisar("Los 3 ToF sin datos: arrancandolos de nuevo");
    iniciarTof();
    return;
  }
  // Uno o dos caidos: se reinicia uno por vez (el siguiente en turno)
  for (int k = 0; k < 3; k++) {
    int i = (siguienteTofAReintentar + k) % 3;
    if (!tofFunciona(i)) {
      siguienteTofAReintentar = (i + 1) % 3;
      avisar("ToF " + String(i) + " sin datos: reintentando");
      reiniciarUnTof(i);
      return;
    }
  }
}

// Faro de la estacion: NEC direccion 0x00, comando 0xA1 (izq.) o 0xA2 (der.)
void leerIr() {
#if USAR_RECEPTOR_IR
  if (receptorIr.decode(&resultadoIr)) {
    if (resultadoIr.decode_type == NEC && resultadoIr.address == 0x00) {
      if (resultadoIr.command == 0xA1) {
        ir = 1;
        ultimoIr = millis();
      } else if (resultadoIr.command == 0xA2) {
        ir = 2;
        ultimoIr = millis();
      }
    }
    receptorIr.resume();                // listo para el siguiente codigo
  }
#endif
  if (millis() - ultimoIr > 500) {
    ir = 0;                             // medio segundo sin ver el faro
  }
}

void leerFuga() {
  fugaCruda = analogRead(PIN_FUGA);     // 0 = seco, sube con agua (0 a 4095)
  // Histeresis: se activa arriba del umbral y se quita hasta bajar 200 menos,
  // para que no prenda y apague cuando la lectura anda justo en el umbral.
  // Ademas, la lectura tiene que quedarse arriba del umbral 0.5 s seguidos:
  // con los motores girando, el ruido daba lecturas altas sueltas y marcaba
  // fuga con el sensor seco (prueba de banco del 2026-11-25).
  static unsigned long arribaDesde = 0;
  if (fugaCruda > UMBRAL_FUGA) {
    if (arribaDesde == 0) {
      arribaDesde = millis();
    }
  } else {
    arribaDesde = 0;
  }
  if (fuga == 0 && arribaDesde != 0 && millis() - arribaDesde >= FUGA_SOSTENIDA_MS) {
    fuga = 1;
  } else if (fuga == 1 && fugaCruda < UMBRAL_FUGA - HISTERESIS_FUGA) {
    fuga = 0;
  }
}


// =====================================================================
// Bloque 7: encoders
// =====================================================================

// Se cuenta solo el flanco de subida del canal A. En ese momento el canal B
// dice hacia donde gira: alto = un sentido, bajo = el otro.
// IRAM_ATTR = la funcion vive en la RAM rapida (lo pide el ESP32 para interrupciones).
// Filtro de ruido (2026-11-25): con los motores girando llegaban picos que
// contaban miles de pasos falsos. Un pulso real llega cada ~370 us a la
// velocidad maxima, asi que se ignora lo que llegue a menos de 100 us del
// anterior, y el canal A tiene que seguir en alto (un pico ya bajo).
//
// Dentro de la interrupcion los pines se leen directo del registro GPIO_IN1
// (GPIO 32 a 39 de un solo golpe) en vez de digitalRead(): en el nucleo 3.x
// digitalRead() no esta en IRAM y ademas busca el pin en una tabla en cada
// llamada. Funcionaba (la interrupcion no se marca como IRAM, asi que se vale
// llamar codigo de la flash), pero en una tormenta de pulsos cada us cuenta.
// micros() si esta en IRAM (esp_timer_get_time) y se puede usar aqui.
static_assert(PIN_ENC_I_A >= 32 && PIN_ENC_I_B >= 32 && PIN_ENC_D_A >= 32 && PIN_ENC_D_B >= 32 &&
              PIN_ENC_I_A <= 39 && PIN_ENC_I_B <= 39 && PIN_ENC_D_A <= 39 && PIN_ENC_D_B <= 39,
              "Los encoders se leen de GPIO_IN1: deben estar en los GPIO 32 a 39");
#define PIN_EN_ALTO(entradas, pin) ((((entradas) >> ((pin) - 32)) & 1) != 0)

const unsigned long ENC_MIN_US = 100;
volatile unsigned long ultimoPulsoI = 0;
volatile unsigned long ultimoPulsoD = 0;

// Nota: los "x = x + 1" son a proposito. C++20 marca como obsoleto "x++" sobre volatile.
void IRAM_ATTR alPulsoEncoderIzq() {
  irqLlegan[0] = irqLlegan[0] + 1;      // se cuenta ANTES del filtro (para ver una tormenta)
  unsigned long ahora = micros();
  uint32_t entradas = REG_READ(GPIO_IN1_REG);
  if (ahora - ultimoPulsoI < ENC_MIN_US || !PIN_EN_ALTO(entradas, PIN_ENC_I_A)) {
    return;
  }
  ultimoPulsoI = ahora;
  irqPasan[0] = irqPasan[0] + 1;
  if (PIN_EN_ALTO(entradas, PIN_ENC_I_B)) {
    encI = encI + SIGNO_ENC_IZQ;
  } else {
    encI = encI - SIGNO_ENC_IZQ;
  }
}

void IRAM_ATTR alPulsoEncoderDer() {
  irqLlegan[1] = irqLlegan[1] + 1;
  unsigned long ahora = micros();
  uint32_t entradas = REG_READ(GPIO_IN1_REG);
  if (ahora - ultimoPulsoD < ENC_MIN_US || !PIN_EN_ALTO(entradas, PIN_ENC_D_A)) {
    return;
  }
  ultimoPulsoD = ahora;
  irqPasan[1] = irqPasan[1] + 1;
  if (PIN_EN_ALTO(entradas, PIN_ENC_D_B)) {
    encD = encD + SIGNO_ENC_DER;
  } else {
    encD = encD - SIGNO_ENC_DER;
  }
}

// Para el reporte de 5 s (la suma de las ventanas de 1 s)
uint32_t sumaLlegan[2] = {0, 0};
uint32_t sumaPasan[2] = {0, 0};
unsigned long ultimaRevisionEnc = 0;
unsigned long desdeRuidoEnc[2] = {0, 0};
portMUX_TYPE candadoEnc = portMUX_INITIALIZER_UNLOCKED;

void conectarEncoder(int lado) {
  if (lado == 0) {
    attachInterrupt(digitalPinToInterrupt(PIN_ENC_I_A), alPulsoEncoderIzq, RISING);
  } else {
    attachInterrupt(digitalPinToInterrupt(PIN_ENC_D_A), alPulsoEncoderDer, RISING);
  }
}

// Cada segundo: cuantas interrupciones llegaron a cada encoder. Si pasan de
// LIMITE_IRQ_ENC es ruido (no un motor): se apaga esa interrupcion
// PAUSA_ENC_RUIDO_MS, se pone la alerta enc_izq_ruido / enc_der_ruido y se
// reintenta. La alerta se quita hasta que pasa 1 s limpio. Mientras esta
// apagada, encI o encD no cambian: la odometria de la Pi no sirve.
void revisarEncoders() {
  unsigned long ahora = millis();
  if (ahora - ultimaRevisionEnc < 1000) {
    return;
  }
  float segundos = (ahora - ultimaRevisionEnc) / 1000.0;
  ultimaRevisionEnc = ahora;

  // Se leen y se borran sin que entre una interrupcion a la mitad
  uint32_t llegan[2], pasan[2];
  portENTER_CRITICAL(&candadoEnc);
  for (int lado = 0; lado < 2; lado++) {
    llegan[lado] = irqLlegan[lado];
    pasan[lado] = irqPasan[lado];
    irqLlegan[lado] = 0;
    irqPasan[lado] = 0;
  }
  portEXIT_CRITICAL(&candadoEnc);

  for (int lado = 0; lado < 2; lado++) {
    sumaLlegan[lado] += llegan[lado];
    sumaPasan[lado] += pasan[lado];
    const char* nombre = (lado == 0) ? "izq" : "der";
    int pinA = (lado == 0) ? PIN_ENC_I_A : PIN_ENC_D_A;
    bool tormenta = (llegan[lado] / segundos > LIMITE_IRQ_ENC);

    if (ruidoEnc[lado] == ENC_APAGADO) {
      if (ahora - desdeRuidoEnc[lado] >= PAUSA_ENC_RUIDO_MS) {
        conectarEncoder(lado);
        ruidoEnc[lado] = ENC_A_PRUEBA;
        avisar(String("Encoder ") + nombre + ": se vuelve a prender la interrupcion");
      }
    } else if (tormenta) {
      detachInterrupt(digitalPinToInterrupt(pinA));
      ruidoEnc[lado] = ENC_APAGADO;
      desdeRuidoEnc[lado] = ahora;
      avisar(String("Encoder ") + nombre + ": " + String((long)(llegan[lado] / segundos)) +
             " interrupciones/s = ruido. Se apaga " + String(PAUSA_ENC_RUIDO_MS / 1000) + " s");
    } else if (ruidoEnc[lado] == ENC_A_PRUEBA) {
      ruidoEnc[lado] = ENC_BIEN;        // 1 s completo sin tormenta
    }
  }
}

void iniciarEncoders() {
  // Errata del ESP32: cuando el ADC se prende o se apaga, VP (GPIO36) y VN
  // (GPIO39) bajan un instante y pueden disparar interrupciones falsas. Aqui
  // importa porque el canal A del encoder derecho esta en VP y el sensor de
  // fuga usa el ADC. El arreglo de Espressif: dejar el ADC siempre prendido
  // (cuesta como 1 mA).
  sar_periph_ctrl_adc_oneshot_power_acquire();

  // 34, 35, 36 y 39 solo son entradas y no tienen pull-up interno: las
  // resistencias de 10 k estan soldadas en la placa
  pinMode(PIN_ENC_I_A, INPUT);
  pinMode(PIN_ENC_I_B, INPUT);
  pinMode(PIN_ENC_D_A, INPUT);
  pinMode(PIN_ENC_D_B, INPUT);
  conectarEncoder(0);
  conectarEncoder(1);
  ultimaRevisionEnc = millis();
}


// =====================================================================
// Bloques 8 y 9: motores, turbina y bomba
// =====================================================================
void iniciarActuadores() {
  // Nucleo 3.x: ledcAttach(pin, frecuencia, bits) y ledcWrite(pin, valor)
  ledcAttach(PIN_PWMA, FRECUENCIA_MOTORES, BITS_MOTORES);
  ledcAttach(PIN_PWMB, FRECUENCIA_MOTORES, BITS_MOTORES);
  ledcAttach(PIN_TURBINA, FRECUENCIA_TURBINA, BITS_TURBINA);
  ledcAttach(PIN_BOMBA, FRECUENCIA_TURBINA, BITS_TURBINA);
  apagarTodo();
  ultimaRampa = millis();
}

// Apaga motores, turbina y bomba en ese mismo instante
void apagarTodo() {
  velocidadIzq = 0;
  velocidadDer = 0;
  turbinaObjetivo = 0;
  turbinaActual = 0;
  bombaEncendida = false;
  moverUnMotor(PIN_PWMA, PIN_AIN1, PIN_AIN2, 0);
  moverUnMotor(PIN_PWMB, PIN_BIN1, PIN_BIN2, 0);
  ledcWrite(PIN_TURBINA, 0);
  ledcWrite(PIN_BOMBA, 0);
}

// velocidad de -1023 a 1023. Adelante: IN1 alto, IN2 bajo. Atras: al reves.
// Con 0: IN1 = IN2 = bajo y PWM en 0 (el TB6612 suelta el motor y se detiene).
void moverUnMotor(int pinPwm, int pinIn1, int pinIn2, int velocidad) {
  if (velocidad > 0) {
    digitalWrite(pinIn1, HIGH);
    digitalWrite(pinIn2, LOW);
    ledcWrite(pinPwm, velocidad);
  } else if (velocidad < 0) {
    digitalWrite(pinIn1, LOW);
    digitalWrite(pinIn2, HIGH);
    ledcWrite(pinPwm, -velocidad);
  } else {
    digitalWrite(pinIn1, LOW);
    digitalWrite(pinIn2, LOW);
    ledcWrite(pinPwm, 0);
  }
}

void moverMotores() {
  // Los motores van en espejo: el signo de cada lado se corrige aqui, no con cables
  moverUnMotor(PIN_PWMA, PIN_AIN1, PIN_AIN2, velocidadIzq * SIGNO_MOTOR_IZQ);
  moverUnMotor(PIN_PWMB, PIN_BIN1, PIN_BIN2, velocidadDer * SIGNO_MOTOR_DER);
}

void moverTurbinaYBomba() {
  unsigned long ahora = millis();
  float pasoMs = ahora - ultimaRampa;
  ultimaRampa = ahora;

  // Turbina: sube poco a poco (2.40 A de golpe tiran el voltaje) y baja de golpe
  if (turbinaObjetivo > turbinaActual) {
    turbinaActual = turbinaActual + 100.0 * pasoMs / RAMPA_TURBINA_MS;
    if (turbinaActual > turbinaObjetivo) {
      turbinaActual = turbinaObjetivo;
    }
  } else {
    turbinaActual = turbinaObjetivo;
  }
  int maximo = (1 << BITS_TURBINA) - 1;   // 255 con 8 bits
  ledcWrite(PIN_TURBINA, turbinaActual * maximo / 100);

  // Bomba a pulsos: 0.2 s prendida al inicio de cada ciclo de 20 s
  bool prender = false;
  if (bombaEncendida) {
    unsigned long dentroDelCiclo = (ahora - inicioCicloBomba) % CADA_PULSO_BOMBA_MS;
    prender = dentroDelCiclo < PULSO_BOMBA_MS;
  }
  ledcWrite(PIN_BOMBA, prender ? maximo : 0);
}


// =====================================================================
// Bloque 10: reglas de seguridad (mandan sobre cualquier comando)
// =====================================================================
void revisarSeguridad() {
  // Regla 3: freno por silencio. 0.5 s sin recibir M = motores a 0.
  // Se quita con el siguiente M. No cambia el estado.
  if (millis() - ultimoComandoM > 500) {
    velocidadPedidaIzq = 0;
    velocidadPedidaDer = 0;
  }

  // Se parte de lo que pidio la Pi...
  velocidadIzq = velocidadPedidaIzq;
  velocidadDer = velocidadPedidaDer;
  turbinaObjetivo = turbinaPedida;
  bombaEncendida = (bombaPedida == 1);

  // Regla 4: reflejo de borde y choque (decision 5). Con un borde o el bumper
  // apretado ninguna rueda puede ir hacia adelante; hacia atras si.
  if (REFLEJO_BORDE_Y_CHOQUE && (piso != 0 || bump != 0)) {
    if (velocidadIzq > 0) velocidadIzq = 0;
    if (velocidadDer > 0) velocidadDer = 0;
  }

  // Regla 2: fuga. Bomba y turbina apagadas diga lo que diga C.
  // Los motores siguen obedeciendo M.
  if (fuga == 1) {
    turbinaObjetivo = 0;
    bombaEncendida = false;
  }

  // Regla 1: paro trabado. Todo a 0 hasta que llegue R.
  if (paro) {
    velocidadIzq = 0;
    velocidadDer = 0;
    turbinaObjetivo = 0;
    bombaEncendida = false;
  }

  if (paro) {
    estado = "paro";
  } else if (fuga == 1) {
    estado = "fuga";
  } else {
    estado = "ok";
  }
}


// =====================================================================
// Bloque 11: MQTT (solo manda cuando el valor cambia; ver mqtt_robot.h)
// =====================================================================
void publicarMqtt() {
  if (inaListo && inaResponde) {
    publicarBateriaSiCambia(bateria);
  }
  publicarEstadoSiCambia(estado);
  publicarAlertaSiCambia(alerta);

  // La menor de las distancias validas (0 = sensor sin datos, no cuenta)
  int menor = 0;
  for (int i = 0; i < 3; i++) {
    if (tof[i] > 0 && (menor == 0 || tof[i] < menor)) {
      menor = tof[i];
    }
  }
  if (menor > 0) {
    publicarDistancia(menor);
  }

  publicarCorrienteSiCambia(mA);
  publicarTurbinaSiCambia(round(turbinaActual));   // el % real (0 con fuga o paro)
}


// =====================================================================
// Bus I2C trabado y diagnostico (una linea "#" cada 5 s; la Pi la ignora)
// =====================================================================
// Si el ESP32 se reinicia a media lectura (al cargar el programa, por ejemplo),
// un sensor puede quedarse deteniendo SDA en bajo y nadie mas puede hablar.
// Esto da hasta 9 pulsos en SCL para que suelte SDA, y luego una condicion
// de STOP. Tambien avisa como estaban las lineas (1 = bien, 0 = pegada a GND).
void liberarBusI2c() {
  pinMode(PIN_SDA, INPUT_PULLUP);
  pinMode(PIN_SCL, INPUT_PULLUP);
  delayMicroseconds(10);
  int sdaAntes = digitalRead(PIN_SDA);
  int sclAntes = digitalRead(PIN_SCL);
  if (sdaAntes == 0 && sclAntes == 1) {
    pinMode(PIN_SCL, OUTPUT_OPEN_DRAIN);
    for (int i = 0; i < 9 && digitalRead(PIN_SDA) == 0; i++) {
      digitalWrite(PIN_SCL, LOW);  delayMicroseconds(5);
      digitalWrite(PIN_SCL, HIGH); delayMicroseconds(5);
    }
    // STOP: SDA sube mientras SCL esta en alto
    pinMode(PIN_SDA, OUTPUT_OPEN_DRAIN);
    digitalWrite(PIN_SDA, LOW);  delayMicroseconds(5);
    digitalWrite(PIN_SDA, HIGH); delayMicroseconds(5);
    pinMode(PIN_SDA, INPUT_PULLUP);
    pinMode(PIN_SCL, INPUT_PULLUP);
  }
  avisar("I2C antes: SDA=" + String(sdaAntes) + " SCL=" + String(sclAntes) +
         "  despues: SDA=" + String(digitalRead(PIN_SDA)) + " SCL=" + String(digitalRead(PIN_SCL)));
}

void reportarDiagnostico() {
  unsigned long ahora = millis();
  if (ahora - ultimoReporte < 5000) {
    return;
  }
  float segundos = (ahora - ultimoReporte) / 1000.0;
  ultimoReporte = ahora;
  String texto = "vueltas/s: " + String((long)(vueltas / segundos));
  texto += "  vuelta max: " + String(vueltaMasLargaUs / 1000) + " ms";
  texto += "  fuga cruda: " + String(fugaCruda);
  // Interrupciones por segundo de cada encoder: llegan (antes del filtro) / pasan
  // (las que contaron). Girando a mano deben ser casi iguales; si "llegan" es
  // mucho mayor, hay ruido. Con LIMITE_IRQ_ENC se corta la tormenta.
  texto += "  enc irq/s I: " + String((long)(sumaLlegan[0] / segundos)) + "/" +
           String((long)(sumaPasan[0] / segundos));
  texto += " D: " + String((long)(sumaLlegan[1] / segundos)) + "/" +
           String((long)(sumaPasan[1] / segundos));
#if USAR_WIFI
  if (WiFi.status() == WL_CONNECTED) {
    texto += "  wifi: " + WiFi.SSID() + " " + String(WiFi.RSSI()) + " dBm";
  } else {
    texto += "  wifi: no (estado " + String(WiFi.status()) + ", razon " + String(razonWifi) + ")";
  }
  texto += "  broker: " + String(mqtt.connected() ? "si" : "no");
#endif
  texto += "  ram min: " + String(ESP.getMinFreeHeap());
  avisar(texto);
  vueltas = 0;
  vueltaMasLargaUs = 0;
  for (int lado = 0; lado < 2; lado++) {
    sumaLlegan[lado] = 0;
    sumaPasan[lado] = 0;
  }
}
