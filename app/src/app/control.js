// Control manual: manejar el robot con un joystick desde el celular.
// Al entrar se manda la orden «manual» (POST /api/comando). Mientras el modo es «manual»,
// la app manda el joystick ~7 veces por segundo (POST /api/manual). Si deja de llegar
// (se suelta el dedo, se cierra la app o se pierde el Wi-Fi), la Pi frena el robot en 0.4 s.
import { useEffect, useRef, useState } from 'react';
import { PanResponder, Pressable, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { router, useIsFocused } from 'expo-router';
import { Aviso, Boton, Pastilla, Segmentado, Tarjeta } from '../components/ui';
import VistaCamara from '../components/VistaCamara';
import { api } from '../lib/api';
import { avisar } from '../lib/avisar';
import { useDatos } from '../lib/useDatos';
import { color, fuente, nombreModo, sombra } from '../lib/tema';

const CADA_MS = 150;      // cada cuánto se manda el joystick
const TAM = 210;          // diámetro del joystick (más chico para que quepa la cámara arriba)
const PERILLA = 84;
const RADIO = (TAM - PERILLA) / 2;
const ZONA_MUERTA = 0.12; // movimientos chiquitos del dedo no mueven el robot
const VELOCIDADES = [
  ['Lento', 0.45],
  ['Normal', 0.7],
  ['Rápido', 1],
];

export default function Control() {
  const enfocada = useIsFocused();
  const { datos: e, error, refrescar } = useDatos(api.estado, 1000);
  const [vel, setVel] = useState(0.7);
  const [aspirar, setAspirar] = useState(false);
  const [perilla, setPerilla] = useState({ x: 0, y: 0 });
  const [cambiando, setCambiando] = useState(false);
  const [arrastrando, setArrastrando] = useState(false); // mientras se usa el joystick la pantalla no se desplaza

  // Lo último del joystick y de los ajustes, para el envío periódico
  const palanca = useRef({ avance: 0, giro: 0 });
  const ajustes = useRef({ vel, aspirar });
  ajustes.current = { vel, aspirar };
  const enviando = useRef(false);

  const manual = e?.modo === 'manual';
  const sinRobot = !e?.online;
  const limpiando = e && ['limpiando', 'regresando'].includes(e.modo);

  const enviar = async () => {
    if (enviando.current) return; // si la Pi tarda, no se amontonan
    enviando.current = true;
    const { avance, giro } = palanca.current;
    const { vel: v, aspirar: a } = ajustes.current;
    try {
      await api.manual({ avance: avance * v, giro: giro * v, turbina: a });
    } catch {
      // Un envío perdido no importa: llega otro en 150 ms, y si no llegan, la Pi frena sola
    } finally {
      enviando.current = false;
    }
  };

  // Envío periódico solo mientras la pantalla está abierta y el robot está en manual
  useEffect(() => {
    if (!enfocada || !manual) return undefined;
    const t = setInterval(enviar, CADA_MS);
    return () => {
      clearInterval(t);
      palanca.current = { avance: 0, giro: 0 };
      api.manual({ avance: 0, giro: 0, turbina: false }).catch(() => {});
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enfocada, manual]);

  const mover = (dx, dy) => {
    const largo = Math.hypot(dx, dy);
    const k = largo > RADIO ? RADIO / largo : 1;
    const x = dx * k;
    const y = dy * k;
    setPerilla({ x, y });
    let giro = x / RADIO;
    let avance = -y / RADIO;
    if (Math.abs(giro) < ZONA_MUERTA) giro = 0;
    if (Math.abs(avance) < ZONA_MUERTA) avance = 0;
    palanca.current = { avance, giro };
  };
  const soltar = () => {
    setArrastrando(false);
    setPerilla({ x: 0, y: 0 });
    palanca.current = { avance: 0, giro: 0 };
    enviando.current = false;
    enviar(); // frena de inmediato, sin esperar al siguiente envío
  };

  // El dedo puede caer en cualquier parte del círculo: se mide desde el centro
  const inicio = useRef({ x: 0, y: 0 });
  const gesto = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: (ev) => {
        setArrastrando(true);
        inicio.current = { x: ev.nativeEvent.locationX - TAM / 2, y: ev.nativeEvent.locationY - TAM / 2 };
        mover(inicio.current.x, inicio.current.y);
      },
      onPanResponderMove: (_, g) => mover(inicio.current.x + g.dx, inicio.current.y + g.dy),
      onPanResponderRelease: soltar,
      onPanResponderTerminate: soltar,
    }),
  ).current;

  const orden = async (cuerpo) => {
    setCambiando(true);
    try { await api.comando(cuerpo); await refrescar(true); }
    catch (err) { avisar('No se pudo', err.message); }
    finally { setCambiando(false); }
  };

  const tono = manual ? color.primario : limpiando ? color.aviso : color.suave;

  return (
    <SafeAreaView style={est.pantalla} edges={['top', 'bottom']}>
      <ScrollView contentContainerStyle={est.contenido} scrollEnabled={!arrastrando} bounces={false} alwaysBounceVertical={false}>
        <View style={est.encabezado}>
          <Pressable onPress={() => router.back()} hitSlop={10} accessibilityLabel="Volver" style={est.atras}>
            <Ionicons name="chevron-back" size={24} color={color.texto} />
          </Pressable>
          <Text style={est.titulo}>Control manual</Text>
          <View style={{ width: 44 }} />
        </View>

        {e && (
          <View style={est.fila}>
            <Pastilla texto={nombreModo[e.modo] ?? e.modo} tono={tono} />
            <Text style={est.sub}>Batería {e.bateria != null ? `${e.bateria}%` : '—'}</Text>
          </View>
        )}
        {error && <Aviso texto={`Sin conexión con el robot: ${error}`} />}
        {e && sinRobot && !error && <Aviso texto="La Pi responde, pero el robot no le manda datos." />}
        {e?.fuga && <Aviso texto="¡Agua detectada! Revisa el robot antes de manejarlo." />}

        {e && !manual && (
          <Tarjeta style={{ gap: 12 }}>
            <Text style={est.fuerte}>Maneja el robot con el dedo</Text>
            <Text style={est.sub}>
              Al activarlo, la limpieza automática se detiene y el robot obedece al joystick. Si sueltas el dedo,
              cierras la app o se pierde el Wi-Fi, el robot frena solo.
            </Text>
            {limpiando && <Aviso tipo="aviso" texto="Primero detén la limpieza en Inicio." />}
            <Boton titulo="Activar control manual" icono="game-controller" deshabilitado={cambiando || sinRobot || limpiando || e.fuga}
              onPress={() => orden({ accion: 'manual' })} />
          </Tarjeta>
        )}

        {manual && (
          <>
            {/* Lo que ve el robot, para manejarlo aunque no esté a la vista */}
            <VistaCamara alto={190} />

            <View style={est.centro}>
              <View style={est.base} {...gesto.panHandlers}>
                {/* Todo lo de adentro ignora el toque: así locationX/Y se miden siempre desde el círculo */}
                <View pointerEvents="none" style={est.capa}>
                  <Ionicons name="chevron-up" size={22} color={color.suave} style={[est.flecha, { top: 8 }]} />
                  <Ionicons name="chevron-down" size={22} color={color.suave} style={[est.flecha, { bottom: 8 }]} />
                  <Ionicons name="chevron-back" size={22} color={color.suave} style={[est.flechaLado, { left: 8 }]} />
                  <Ionicons name="chevron-forward" size={22} color={color.suave} style={[est.flechaLado, { right: 8 }]} />
                  <View style={[est.perilla, { transform: [{ translateX: perilla.x }, { translateY: perilla.y }] }]}>
                    <Ionicons name="disc" size={40} color="#fff" />
                  </View>
                </View>
              </View>
              <Text style={est.sub}>Arriba avanza, abajo retrocede, a los lados gira. Suelta para frenar.</Text>
            </View>

            <Tarjeta style={{ gap: 12 }}>
              <Text style={est.fuerte}>Velocidad</Text>
              <Segmentado valor={vel} cambiar={setVel} opciones={VELOCIDADES.map(([n, v]) => [v, n])} />
              <View style={est.fila}>
                <View style={{ flex: 1 }}>
                  <Text style={est.fuerte}>Aspirar mientras manejo</Text>
                  <Text style={est.sub}>Prende la turbina y el cepillo.</Text>
                </View>
                <Switch value={aspirar} onValueChange={setAspirar} trackColor={{ true: color.primario }} disabled={e?.fuga} />
              </View>
            </Tarjeta>

            <Boton tipo="peligro" titulo="Detener y salir del control" icono="stop" deshabilitado={cambiando}
              onPress={async () => { await orden({ accion: 'detener' }); router.back(); }} />
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const est = StyleSheet.create({
  pantalla: { flex: 1, backgroundColor: color.fondo },
  contenido: { padding: 16, paddingBottom: 32, gap: 14, width: '100%', maxWidth: 560, alignSelf: 'center' },
  encabezado: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  atras: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center', ...sombra, shadowOpacity: 0.05, shadowRadius: 8, shadowOffset: { width: 0, height: 2 } },
  titulo: { fontSize: 28, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.5 },
  fila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  sub: { fontSize: 13.5, color: color.suave, textAlign: 'left' },
  fuerte: { fontSize: 15, fontWeight: '600', color: color.texto },
  centro: { alignItems: 'center', gap: 10, paddingVertical: 6 },
  base: {
    width: TAM, height: TAM, borderRadius: TAM / 2,
    backgroundColor: '#fff', ...sombra, alignItems: 'center', justifyContent: 'center',
  },
  capa: { ...StyleSheet.absoluteFillObject, alignItems: 'center', justifyContent: 'center' },
  flecha: { position: 'absolute', alignSelf: 'center' },
  flechaLado: { position: 'absolute', top: TAM / 2 - 13 },
  perilla: {
    width: PERILLA, height: PERILLA, borderRadius: PERILLA / 2, backgroundColor: color.primario,
    alignItems: 'center', justifyContent: 'center',
    shadowColor: '#000', shadowOpacity: 0.2, shadowRadius: 6, shadowOffset: { width: 0, height: 3 }, elevation: 4,
  },
});
