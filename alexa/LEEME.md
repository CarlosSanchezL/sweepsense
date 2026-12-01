# SweepSense · Skill de Alexa

Guía para **Javier** (responsable de Alexa) y **Carlos** (apoyo con la API, el túnel y la Pi).
Meta del charter: encender, pausar y regresar a la base con la voz, en **menos de 5 s (9 de 10 intentos)**.

> **Estado honesto:** el código, el modelo de voz y la clave de la API ya están escritos y **probados en la compu contra el robot simulado** (`python3 alexa/probar_skill_local.py --simulador`, 31 de 31 pruebas). **Todavía no se ha probado nada en la consola de Alexa, con un Echo/app Alexa, ni con el túnel real.** Eso es lo que sigue y lo que explica esta guía. Los nombres de los botones de la consola de Alexa cambian con el tiempo: si uno no se llama igual, busca el más parecido (y avísale a José para corregir esta guía).

---

## 1. Cómo funciona

```
 Voz ──► Echo / app Alexa ──► Nube de Alexa ──► Skill (Python, «Alexa-hosted»)
                                                    │
                                                    │ HTTPS  POST /api/comando
                                                    │ cabecera  X-API-Key: <clave>
                                                    ▼
                                         Túnel (ngrok): URL pública fija
                                                    │
                                                    ▼
                       Pi 10.42.0.1 ── API Flask :5000 ── tabla `comandos` (SQLite)
                                                    │
                                                    ▼
                          puente_robot.py ──USB──► ESP32 ──► motores, turbina, bomba
```

Qué hace cada pieza (y por qué existe):

| Pieza | Qué hace | Por qué hace falta |
|---|---|---|
| **Skill** (`alexa/lambda/`) | Recibe lo que Alexa entendió y manda la orden a la API | Alexa no sabe hablar con tu robot; la skill es el traductor |
| **Modelo de voz** (`alexa/skill-package/.../es-MX.json`) | Le enseña a Alexa qué frases significan cada orden | Sin esto Alexa no sabe que «limpia el lado izquierdo» es una orden |
| **Túnel (ngrok)** | Da una dirección de internet que llega a la Pi | La Pi está en una red local; la nube de Alexa no puede entrar sola |
| **Clave de la API** | Evita que cualquiera con la URL del túnel mande órdenes | Sin clave, un desconocido podría decirle «inicia» al robot |

**Vocabulario:**
- **Skill**: la «app» de voz de Alexa.
- **Nombre de invocación**: lo que dices para abrirla. Aquí: **«sweep sense»**.
- **Intent**: lo que el usuario quiere hacer (iniciar, pausar…).
- **Utterance** (frase de ejemplo): una forma de decir un intent. Alexa generaliza a partir de ellas.
- **Slot**: un dato que cambia dentro de la frase (la **zona**, el **tipo** de limpieza).
- **Endpoint**: la dirección a la que Alexa manda las peticiones (en una skill Alexa-hosted, la plataforma lo pone sola).
- **Etapa «Development»**: la skill funciona solo con las cuentas de Amazon del equipo; **no se publica ni se certifica**.

**Frases que entiende:**

| Quieres… | Di… |
|---|---|
| Abrir | «Alexa, abre sweep sense» |
| Iniciar | «Alexa, pídele a sweep sense que inicie la limpieza» · «…que limpie el lado izquierdo» · «…que aspire y trapee» |
| Pausar | «…que pause el robot» |
| Reanudar | «…que reanude la limpieza» |
| Detener | «…que detenga el robot» (siempre con «el robot» o «la limpieza») |
| Regresar | «…que regrese a la base» |
| Estado | «…cómo está el robot» · «…cuánta batería tiene» |

> **Importante:** si dices solo «para» o «stop», Alexa lo agarra como `AMAZON.StopIntent`, que **solo cierra la skill y NO detiene el robot**. Para detener el robot di «detén el robot».

---

## 2. Antes de empezar

1. Una **cuenta de Amazon** (la misma que usa el Echo o la app Alexa donde van a probar).
2. Una **cuenta de desarrollador de Alexa** (gratis) en <https://developer.amazon.com/alexa/console/ask>. Con esa cuenta se crea la skill.
3. El dispositivo o la app Alexa en **Español (México)**. Si está en otro idioma, la skill no responde.
4. La **Pi con internet** (ver `alexa/tunel/INTERNET_PARA_ALEXA.md`: la red propia `Roomba` deja a la Pi sin internet por Wi-Fi).
5. Quién hace qué: **Javier** crea la skill y la prueba; **Carlos** prepara la clave y el túnel en la Pi (con José si hace falta).

---

## 3. Paso 1 · Preparar la Pi (Carlos, con José)

Por qué: Alexa necesita llegar a la API de la Pi, y la API debe pedir clave cuando se abre a internet.

1. **Genera una clave larga** (en tu compu o en la Pi) y no la compartas por chat público:
   ```
   python3 -c "import secrets; print(secrets.token_urlsafe(24))"
   ```
2. En la Pi: `cd ~/sweepsense/servidor`, copia `.env.ejemplo` como `.env` si aún no existe (`cp -n .env.ejemplo .env`) y pon la clave en la línea `API_CLAVE=...`. El `.env` **no se sube a GitHub**.
3. **Reinicia la API** para que lea la clave (`python3 app.py` otra vez, o `sudo systemctl restart roomba-api` si ya usan el servicio).
4. Prueba en la Pi que la clave funciona (el `X-Forwarded-For` finge ser el túnel):
   ```
   curl -s -i http://localhost:5000/api/estado -H "X-Forwarded-For: 1.2.3.4"
   ```
   Debe responder **401**. Con la clave correcta debe responder 200:
   ```
   curl -s http://localhost:5000/api/estado -H "X-Forwarded-For: 1.2.3.4" -H "X-API-Key: TU_CLAVE"
   ```
   Sin cabecera de túnel (como la app), `curl http://localhost:5000/api/estado` debe seguir respondiendo 200 sin clave.
5. **Túnel:** sigue `alexa/tunel/INTERNET_PARA_ALEXA.md` (internet de la Pi) y luego `alexa/tunel/instalar_tunel.sh`. Al final tendrás una URL como `https://algo-raro.ngrok-free.dev`.
6. **Comprueba la URL desde fuera de la red de la Pi** (por ejemplo con los datos del celular):
   ```
   curl -s -i https://TU-URL/api/estado
   ```
   Debe dar **401** (sin clave) y con `-H "X-API-Key: TU_CLAVE"` debe dar **200**. Si sin clave da 200, **no sigas**: la clave no se está exigiendo (avisa a José).

---

## 4. Paso 2 · Crear la skill en la consola de Alexa (Javier)

Por qué «Alexa-hosted»: Alexa guarda y corre el código gratis, sin cuenta de AWS ni servidor propio.

1. Entra a <https://developer.amazon.com/alexa/console/ask> con la cuenta de desarrollador y pulsa **Create Skill**.
2. Nombre: `SweepSense`. Idioma principal: **Spanish (MX)**.
3. Tipo de experiencia: **Other**. Modelo: **Custom**. Hosting: **Alexa-hosted (Python)**.
4. Plantilla: **Start from scratch** (en blanco). Espera a que termine de crear la skill.
5. En **Build → Invocation** pon el nombre de invocación **`sweep sense`** (dos palabras, minúsculas).

> Si Alexa no deja usar `sweep sense` como nombre, prueba otro de dos palabras (por ejemplo `robot sweep`) y cámbialo también en `es-MX.json` (`invocationName`).

---

## 5. Paso 3 · Pegar el modelo de voz (Javier)

1. En **Build → Interaction Model → JSON Editor**, borra lo que haya y pega **todo** el contenido de `alexa/skill-package/interactionModels/custom/es-MX.json`.
2. Pulsa **Save** y luego **Build Model** (o **Save and Build**). Espera a que diga que terminó.
3. Si marca error, casi siempre es una de estas:
   - Una frase repetida en dos intents (`probar_skill_local.py` lo revisa, así que no debería pasar si no cambiaron el archivo).
   - Un slot usado en una frase que no está declarado.
   - Que la consola no acepte alguno de los intents integrados (`AMAZON.FallbackIntent`, por ejemplo) en `es-MX`: si pasa, bórralo del JSON y avisa a José.

Por qué se hace en este orden: el modelo se tiene que construir antes de poder probar la skill, porque ahí Alexa «aprende» las frases.

---

## 6. Paso 4 · Pegar el código (Javier)

1. En la pestaña **Code** verás `lambda/lambda_function.py` y `lambda/requirements.txt`. El archivo **debe llamarse `lambda_function.py`** (Alexa-hosted lo exige).
2. Reemplaza el contenido de `lambda_function.py` con el de `alexa/lambda/lambda_function.py` de este repo.
3. Crea un archivo nuevo `api_robot.py` junto a él y pega `alexa/lambda/api_robot.py`.
4. Crea un archivo nuevo `config.py` (no `config.ejemplo.py`) y escribe tu `URL_API`, tu `API_CLAVE` (la misma de la Pi) y `TIEMPO_LIMITE_S = 3`, como en `alexa/lambda/config.ejemplo.py`.
   **`config.py` nunca se sube a GitHub**: queda solo dentro de la skill.
5. `requirements.txt` puede quedar como está (la skill no instala nada: usa solo la biblioteca estándar).
6. Pulsa **Save** y **Deploy**. **Sin Deploy no cambia nada**: Alexa sigue usando el código anterior.

> ¿Por qué no importar este repo directo? Importar una skill desde Git espera la estructura de carpetas en la raíz del repositorio; aquí la skill vive dentro de `alexa/`, así que lo más simple es copiar y pegar estos 3 archivos.

---

## 7. Paso 5 · Probar en la consola (sin Echo)

1. Ve a la pestaña **Test** y cambia el interruptor de **Off** a **Development**.
2. Escribe o di: `abre sweep sense`. Debe contestar «Hola, soy SweepSense…».
3. Luego: `pausa el robot`, `cómo está el robot`, `inicia la limpieza`, etc.
4. **La primera vez que mandes `inicia la limpieza`, el robot debe estar levantado del piso** (con las ruedas en el aire) o la Pi debe estar con el simulador (`python3 puente_robot.py --simular`).
5. Si la skill dice «No puedo comunicarme con el robot», revisa el paso 3.6 (URL y túnel). Si dice «no aceptó la clave», la clave de `config.py` no es la del `.env` de la Pi.

## 8. Paso 6 · Probar con un dispositivo real

1. Usa un Echo o la app Alexa del celular **con la misma cuenta de Amazon** de la cuenta de desarrollador y en Español (México).
2. Di las frases de la tabla de la sección 1.
3. Para medir el criterio del charter (< 5 s, 9 de 10) llena `alexa/PRUEBAS.md`.

## 9. Cómo ver errores

En la consola, pestaña **Code** → **CloudWatch Logs** (el nombre puede variar). La skill escribe una línea por orden: `intent=PausarIntent http=200 ms=412`.
- `http=0`: no hubo respuesta (túnel apagado, Pi sin internet, URL mal escrita o tiempo agotado).
- `http=401`: clave equivocada. `http=503`: la API no tiene `API_CLAVE`.
- `http=409`: la API rechazó la orden por el estado del robot (ya viene el motivo en español, y Alexa lo dice).
La clave **no** se imprime nunca.

---

## 10. Seguridad antes de la demo

- La primera vez que se mande «inicia» por voz con la Pi real, el robot va **levantado**.
- Si la voz se equivoca, el robot se detiene con el **interruptor físico**, no con Alexa.
- Si la clave se filtra: genera otra, cámbiala en `servidor/.env` de la Pi (y reinicia la API) y en `config.py` de la skill (y **Deploy**).
- Cierra el túnel cuando no lo uses (`sudo systemctl stop roomba-tunel`).

## 11. Problemas frecuentes

| Qué pasa | Causa probable | Qué hacer |
|---|---|---|
| «Hubo un problema con la skill solicitada» | Error de Python o no se desplegó | Mira CloudWatch; revisa que hayas pulsado **Deploy** y que `api_robot.py` y `config.py` existan |
| «La skill no está configurada» | Falta `config.py` | Créalo (paso 4.4) y Deploy |
| «No puedo comunicarme con el robot» | Túnel apagado, Pi sin internet o URL mal escrita | Pasos 3.5 y 3.6; `INTERNET_PARA_ALEXA.md` |
| «El robot no aceptó la clave de acceso» | Claves distintas | Igualar `API_CLAVE` en `.env` y en `config.py` |
| Alexa no abre la skill | Idioma del dispositivo, otra cuenta, o la skill no está en Development | Español (México), misma cuenta, interruptor Development |
| Alexa entendió otra cosa | Frase muy distinta a las del modelo | Agrega frases al intent en `es-MX.json`, Save y Build Model |
| El túnel cambió de URL | No se usó el dominio fijo | `ngrok http 5000` usa tu dominio fijo; actualiza `URL_API` si cambió |
| «Solo se puede reanudar si el robot está en pausa…» | Orden que no aplica al modo actual | Es normal: Alexa dice el motivo |

## 12. Qué falta todavía

- [ ] Crear la skill en la consola, pegar modelo y código, y probar (Javier).
- [ ] Poner la clave en la Pi y activar el túnel (Carlos / José).
- [ ] Probar con un Echo o app Alexa y llenar `PRUEBAS.md` (10 intentos).
- [ ] Confirmar que la Pi tendrá internet el día de la demo (`INTERNET_PARA_ALEXA.md`). Si no, la demo de Alexa se hace con el simulador y un video de respaldo.
- [ ] Avisar al patrocinador que Alexa pasó a «extra» (decisión de José; el charter todavía la cuenta en el núcleo).

## 13. Pruebas locales (sin Alexa)

```
cd alexa
python3 probar_skill_local.py               # API falsa, sin red
python3 probar_skill_local.py --simulador   # además, API real + robot simulado
cd ../servidor && python3 probar_clave.py   # prueba de la clave de la API
```
