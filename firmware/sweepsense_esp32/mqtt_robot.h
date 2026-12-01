// mqtt_robot.h  (ESP32 del robot, version E8)
// Funciones para hablar con el broker Mosquitto de la Pi.
// Se usan 3 funciones en el programa:
//   mqttIniciar()   -> una vez en setup()
//   mqttMantener()  -> en cada vuelta de loop() (reconecta sola si se cae)
//   publicar...()   -> cuando hay un dato que mandar
//
// Es una copia adaptada de firmware_mqtt/e1_esp32_mqtt/mqtt_robot.h
// (el de E1 no se toco). Cambios contra E1:
//   1. mqttIniciar() ya no se queda esperando el Wi-Fi (E1 esperaba hasta
//      15 s): el robot tiene que mandar la trama aunque no haya Wi-Fi.
//   2. Todos los avisos por el puerto serie empiezan con "#" y se callan con
//      MODO_DIAGNOSTICO = 0, porque el puerto serie es de la Pi.
//   3. Conectarse al broker espera como maximo ~1.5 s (0.5 s para abrir la
//      conexion + 1 s esperando la respuesta del broker; antes hasta 3 s).
//      Mientras espera, el ESP32 no lee comandos ni frena.
//   6. Publicar ya no se puede atorar (2026-11-25): el WiFiClient del nucleo
//      3.x, si la conexion TCP se traba (Wi-Fi debil, broker colgado), espera
//      hasta 10 s POR CADA publicacion. Con 4 o 5 por trama, el loop quedaba
//      parado mucho tiempo con los motores en el ultimo PWM. Ahora se usa
//      ClienteSinEspera: si el dato no cabe de inmediato, corta la conexion y
//      mqttMantener() reconecta a los 5 s.
//   4. El Wi-Fi se reintenta cada 10 s (no cada 5): conectarse a un hotspot
//      puede tardar mas de 5 s y reiniciarlo a medias no lo deja terminar.
//   5. Dos redes (decision 15): primero la red "Roomba" de la Pi y, si no
//      conecta en 10 s, la de respaldo (WIFI2_... en config.h), y asi
//      alternando. Cada red tiene su propia IP del broker. No se usa
//      WiFiMulti porque su escaneo deja al loop parado varios segundos.
//
// Libreria necesaria: PubSubClient (de Nick O'Leary).

#ifndef MQTT_ROBOT_H
#define MQTT_ROBOT_H

#include <WiFi.h>
#include <PubSubClient.h>
#include <lwip/sockets.h>
#include "config.h"

// Si config.h no trae red de respaldo, solo se usa la principal
#ifndef WIFI2_SSID
#define WIFI2_SSID    ""
#define WIFI2_PASS    ""
#define MQTT_BROKER2  MQTT_BROKER
#endif

// Si el programa principal no lo dijo, se imprimen los avisos
#ifndef MODO_DIAGNOSTICO
#define MODO_DIAGNOSTICO 1
#endif

// Igual que WiFiClient, pero write() nunca espera. El original reintenta
// 10 veces con 1 s de espera cada una si el buffer de TCP esta lleno.
// Aqui se manda con MSG_DONTWAIT: si no cabe todo de una vez, el mensaje
// MQTT quedaria cortado, asi que se cierra la conexion (se reconecta sola).
// PubSubClient llama a write() con el paquete completo, asi que "a medias"
// solo pasa cuando la conexion ya estaba trabada.
class ClienteSinEspera : public WiFiClient {
public:
  using WiFiClient::write;             // las demas versiones de write() siguen igual
  size_t write(const uint8_t *datos, size_t largo) override {
    int conexion = fd();
    if (conexion < 0 || largo == 0) {
      return 0;
    }
    int enviados = send(conexion, datos, largo, MSG_DONTWAIT);
    if (enviados == (int)largo) {
      return largo;
    }
    stop();                            // trabada: mejor cortar que bloquear el loop
    return 0;
  }
};

ClienteSinEspera clienteWifi;
PubSubClient mqtt(clienteWifi);

// Lo que llega del broker. El programa principal lo revisa y lo borra.
int  comandoRecibido = -1;     // -1 = no hay comando nuevo
bool paroRecibido = false;     // true si llego una X
bool reanudarRecibido = false; // true si llego una R (quita el paro)

// Ultimos valores mandados (para mandar solo cuando algo cambia)
int ultimaBateria = -1;
String ultimoEstado = "";
String ultimaAlerta = "#";     // "#" = todavia no se manda nada
int ultimaCorriente = -99999;
int ultimaTurbina = -1;
unsigned long ultimaDistancia = 0;

unsigned long ultimoIntentoWifi = 0;
unsigned long ultimoIntentoMqtt = 0;
bool wifiAvisado = false;      // para imprimir "Wi-Fi listo" una sola vez
int redActual = 0;             // 0 = principal (Roomba), 1 = respaldo
int razonWifi = 0;             // por que se cayo/fallo el Wi-Fi (codigo de ESP-IDF; 0 = nada)
                               // 201 = no encontro la red, 15 o 204 = clave mala, 2/200 = sin respuesta

// Imprime un aviso para las personas. Empieza con "#" para que la Pi
// sepa que no es la trama (su lector solo acepta lineas "S,..." de 16 campos).
void avisar(String texto) {
  if (MODO_DIAGNOSTICO == 1) {
    Serial.print("# ");
    Serial.println(texto);
  }
}

// Esta funcion se llama sola cuando llega un mensaje al tema de comando
void alRecibir(char* tema, byte* datos, unsigned int largo) {
  String mensaje = "";
  for (unsigned int i = 0; i < largo; i++) {
    mensaje += (char)datos[i];
  }
  mensaje.trim();
  avisar("MQTT recibido: " + String(tema) + " = " + mensaje);

  if (String(tema) == T_COMANDO) {
    if (mensaje == "X" || mensaje == "x") {
      paroRecibido = true;
    } else if (mensaje == "R" || mensaje == "r") {
      reanudarRecibido = true;
    } else if (mensaje.length() > 0 && isDigit(mensaje.charAt(0))) {
      comandoRecibido = mensaje.toInt();
    }
  }
}

// Empieza a conectarse a la red que toca (redActual) con la IP de su broker
void conectarRed() {
  if (redActual == 0) {
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    mqtt.setServer(MQTT_BROKER, MQTT_PUERTO);
    avisar(String("Probando red ") + WIFI_SSID);
  } else {
    WiFi.begin(WIFI2_SSID, WIFI2_PASS);
    mqtt.setServer(MQTT_BROKER2, MQTT_PUERTO);
    avisar(String("Probando red de respaldo ") + WIFI2_SSID);
  }
}

// Empieza a conectarse y regresa enseguida (no espera al Wi-Fi)
void mqttIniciar() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);  // las redes las alterna mqttMantener()
  WiFi.onEvent([](WiFiEvent_t evento, WiFiEventInfo_t info) {
    razonWifi = info.wifi_sta_disconnected.reason;
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  clienteWifi.setConnectionTimeout(500);  // ms como maximo para abrir la conexion
  conectarRed();
  ultimoIntentoWifi = millis();
  mqtt.setCallback(alRecibir);
  mqtt.setSocketTimeout(1);   // s como maximo esperando la respuesta del broker
}

// Llamar en cada vuelta de loop(). No se queda atorada: el robot sigue
// manejando aunque el Wi-Fi o el broker se caigan.
void mqttMantener() {
  unsigned long ahora = millis();

  if (WiFi.status() != WL_CONNECTED) {
    wifiAvisado = false;
    if (ahora - ultimoIntentoWifi > 10000) {
      ultimoIntentoWifi = ahora;
      WiFi.disconnect();
      if (strlen(WIFI2_SSID) > 0) {
        redActual = 1 - redActual;   // le toca a la otra red
      }
      conectarRed();
    }
    return;
  }

  if (!wifiAvisado) {
    wifiAvisado = true;
    avisar("Wi-Fi listo en " + WiFi.SSID() + " " + WiFi.localIP().toString());
  }

  if (!mqtt.connected()) {
    if (ahora - ultimoIntentoMqtt > 5000) {
      ultimoIntentoMqtt = ahora;
      // El "ultimo deseo" (LWT): si el ESP32 se desconecta mal, el broker
      // publica solo "offline" en en_linea.
      bool ok = mqtt.connect(MQTT_ID, MQTT_USUARIO, MQTT_CLAVE,
                             T_EN_LINEA, 1, true, "offline");
      if (ok) {
        avisar("Broker listo");
        mqtt.publish(T_EN_LINEA, "online", true);
        mqtt.subscribe(T_COMANDO);
        // Para que despues de reconectar se vuelva a mandar todo
        ultimaBateria = -1;
        ultimoEstado = "";
        ultimaAlerta = "#";
        ultimaCorriente = -99999;
        ultimaTurbina = -1;
      } else {
        avisar("Broker fallo, codigo " + String(mqtt.state()));
      }
    }
    return;
  }

  mqtt.loop();
}

// ---------- Funciones para publicar ----------

void publicarBateriaSiCambia(int bateria) {
  if (bateria != ultimaBateria && mqtt.connected()) {
    if (mqtt.publish(T_BATERIA, String(bateria).c_str(), true)) {
      ultimaBateria = bateria;
    }
  }
}

void publicarEstadoSiCambia(String estado) {
  if (estado != ultimoEstado && mqtt.connected()) {
    if (mqtt.publish(T_ESTADO, estado.c_str(), true)) {
      ultimoEstado = estado;
    }
  }
}

// alerta = "ninguna" significa que no hay alerta.
// (No se manda un texto vacio: en MQTT un mensaje retenido vacio BORRA el
// mensaje guardado en el broker.)
void publicarAlertaSiCambia(String alerta) {
  if (alerta != ultimaAlerta && mqtt.connected()) {
    if (mqtt.publish(T_ALERTA, alerta.c_str(), true)) {
      ultimaAlerta = alerta;
    }
  }
}

// La distancia cambia muy seguido: se manda como maximo 1 vez por segundo
void publicarDistancia(int milimetros) {
  if (millis() - ultimaDistancia > 1000 && mqtt.connected()) {
    ultimaDistancia = millis();
    mqtt.publish(T_DISTANCIA, String(milimetros).c_str());
  }
}

void publicarCorrienteSiCambia(int miliamperes) {
  if (abs(miliamperes - ultimaCorriente) >= 20 && mqtt.connected()) {
    if (mqtt.publish(T_CORRIENTE, String(miliamperes).c_str())) {
      ultimaCorriente = miliamperes;
    }
  }
}

void publicarTurbinaSiCambia(int porcentaje) {
  if (porcentaje != ultimaTurbina && mqtt.connected()) {
    if (mqtt.publish(T_TURBINA, String(porcentaje).c_str(), true)) {
      ultimaTurbina = porcentaje;
    }
  }
}

#endif
