import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import Pantalla from '../../components/Pantalla';
import RobotHero from '../../components/RobotHero';
import { Turbina, alertasSensores } from '../../components/ControlRobot';
import { Aviso, Cargando, Indicador, Medida, Seccion, Tarjeta } from '../../components/ui';
import { api, leerConfig } from '../../lib/api';
import { useDatos, duracion, fechaCorta, minutosEntre } from '../../lib/useDatos';
import { color, nombreModo, nombreTipo, nombreZona, fuente, sombra } from '../../lib/tema';
import { avisar } from '../../lib/avisar';

const iconoBateria = (b, carga) => (carga ? 'battery-charging' : b == null ? 'battery-dead' : b > 60 ? 'battery-full' : b > 25 ? 'battery-half' : 'battery-dead');

export default function Inicio() {
  const { datos: e, error, refrescar } = useDatos(api.estado, 2000);
  const { datos: ev, refrescar: refEv } = useDatos(() => api.eventos(5), 3000);
  const [enviando, setEnviando] = useState(false);

  const mandar = async (cuerpo) => {
    setEnviando(true);
    try { await api.comando(cuerpo); await refrescar(); await refEv(); }
    catch (err) { avisar('No se pudo', err.message); }
    finally { setEnviando(false); }
  };

  const demo = leerConfig().modo === 'demo';
  const se = e?.sesion;
  const ult = e?.ultima_sesion;
  // Hay algo que detener mientras limpia, está en pausa o va de regreso a la base
  const activo = e && ['limpiando', 'pausado', 'regresando', 'manual'].includes(e.modo);
  const manual = e?.modo === 'manual';
  // Sin conexión con el robot los comandos no llegarían (la Pi los guardaría para después)
  const sinRobot = !e?.online;
  const bajaBateria = e?.bateria != null && e.bateria < 20;

  const dato = se ?? ult;
  const estado = !e ? '' : e.cargando ? 'Cargando' : (nombreModo[e.modo] ?? e.modo);

  return (
    <Pantalla alRefrescar={refrescar}>
      <View style={est.cabecera}>
        <Text style={est.casa}>Mi casa</Text>
        <Pressable onPress={() => router.push('/ajustes')} hitSlop={10} accessibilityLabel="Ajustes" style={est.ajustes}>
          <Ionicons name="settings-outline" size={24} color={color.texto} />
        </Pressable>
      </View>

      {demo && <Aviso tipo="info" texto="Modo demo: datos simulados. Cámbialo en Ajustes para usar el robot." />}
      {error && <Aviso texto={`Sin conexión con el robot: ${error}`} />}
      {!e && !error && <Cargando />}

      {e && (
        <>
          <View>
            <RobotHero />
            <View style={est.conexion}>
              <View style={[est.punto, { backgroundColor: e.online ? color.ok : color.suave }]} />
              <Text style={est.conexionTxt}>{e.online ? 'Conectado' : 'Sin conexión'}</Text>
            </View>
          </View>

          <View style={est.estadoFila}>
            <View style={{ flex: 1, gap: 8, minWidth: 0 }}>
              <Text style={est.nombre}>SweepSense</Text>
              <View style={est.fila}>
                <View style={est.fila}>
                  <Ionicons name={iconoBateria(e.bateria, e.cargando)} size={20} color={bajaBateria ? color.alerta : color.texto} />
                  <Text style={[est.bateria, bajaBateria && { color: color.alerta }]}>{e.bateria != null ? `${e.bateria} %` : '—'}</Text>
                </View>
                <View style={est.sep} />
                <Text style={est.sub} numberOfLines={1}>{estado}</Text>
              </View>
            </View>
            <Pressable onPress={() => router.push('/mapa')} style={({ pressed }) => [est.abrir, pressed && { opacity: 0.8 }]}>
              <Text style={est.abrirTxt}>Abrir</Text>
              <Ionicons name="chevron-forward" size={20} color={color.texto} />
            </Pressable>
          </View>

          {e.fuga && <Aviso texto="¡Agua detectada! La bomba y la turbina se apagaron. Revisa el robot." />}
          {!e.online && !error && <Aviso texto="La Pi responde, pero el robot no le manda datos (revisa el USB del ESP32). Los controles están desactivados." />}
          {alertasSensores(e).map((a) => <Aviso key={a} texto={a} />)}
          {bajaBateria && !e.cargando && <Aviso tipo="info" texto="Batería baja: regrésalo al inicio y cárgalo con el eliminador." />}

          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={est.rail} contentContainerStyle={est.railDentro}>
            {manual ? (
              <Modo principal icono="game-controller" titulo="Control manual" sub="Volver al joystick" onPress={() => router.push('/control')} />
            ) : !activo || e.modo === 'regresando' ? (
              <Modo principal icono="play" titulo="Iniciar limpieza" sub="Área completa · Aspirar" off={enviando || sinRobot} onPress={() => mandar({ accion: 'iniciar', zona: 'completa', tipo: 'aspirar' })} />
            ) : e.modo === 'limpiando' ? (
              <Modo principal icono="pause" titulo="Pausar" sub={se ? `${nombreZona[se.zona]} · ${nombreTipo[se.tipo]}` : 'Limpieza en curso'} off={enviando || sinRobot} onPress={() => mandar({ accion: 'pausar' })} />
            ) : (
              <Modo principal icono="play" titulo="Reanudar" sub="Continuar limpieza" off={enviando || sinRobot || e.fuga} onPress={() => mandar({ accion: 'reanudar' })} />
            )}
            <Modo icono="stop" titulo="Detener" sub="Cancelar la limpieza" off={enviando || sinRobot || !activo} onPress={() => mandar({ accion: 'detener' })} />
            <Modo icono="home" titulo="Regresar" sub="Volver a la base" off={enviando || sinRobot || ['regresando', 'cargando', 'manual'].includes(e.modo)} onPress={() => mandar({ accion: 'regresar' })} />
            {!manual && (
              <Modo icono="game-controller-outline" titulo="Manejar" sub="Control manual" off={enviando || sinRobot || e.fuga || e.modo === 'limpiando' || e.modo === 'regresando'} onPress={() => router.push('/control')} />
            )}
          </ScrollView>

          {e.turbina != null && <Turbina e={e} alCambiar={refrescar} />}

          <Seccion>{se ? 'Limpieza en curso' : 'Resumen'}</Seccion>
          <View style={est.tres}>
            <Medida etiqueta="Área" valor={dato?.area_m2 ?? 0} unidad="m²" />
            <Medida etiqueta="Tiempo" valor={se ? duracion(se.tiempo_s) : ult ? `${minutosEntre(ult.hora_inicio, ult.hora_fin)} min` : '—'} />
            <Medida etiqueta="Cobertura" valor={dato?.cobertura ?? 0} unidad="%" />
          </View>

          <View style={est.seccionFila}>
            <Seccion>Estado del robot</Seccion>
            <Pressable onPress={() => router.push('/sensores')} hitSlop={8} style={est.verTodo}>
              <Text style={est.verTodoTxt}>Ver sensores</Text>
              <Ionicons name="chevron-forward" size={14} color={color.primario} />
            </Pressable>
          </View>
          <View style={est.grid}>
            <Indicador icono={iconoBateria(e.bateria, e.cargando)} valor={e.bateria != null ? `${e.bateria}%` : '—'} etiqueta={e.cargando ? 'Batería · cargando' : 'Batería'}
              tono={bajaBateria ? color.alerta : color.primario} />
            <Indicador icono="flash" valor={e.voltaje != null ? `${e.voltaje} V` : '—'} etiqueta={e.corriente_ma != null ? `${Math.abs(e.corriente_ma)} mA` : '— mA'} />
            <Indicador icono="alert-circle-outline" valor={`${dato?.obstaculos ?? 0}`} etiqueta={se ? 'Obstáculos' : 'Obstáculos (última)'} tono={color.obstaculo} />
            <Indicador icono="water-outline" valor={e.fuga ? 'Fuga' : 'Seco'} etiqueta="Sensor de fuga" tono={e.fuga ? color.alerta : color.ok} />
          </View>

          {ult && (
            <>
              <Seccion>Última limpieza</Seccion>
              <Tarjeta style={est.fila}>
                <View style={[est.icoCirculo, { backgroundColor: color.okClaro }]}>
                  <Ionicons name="checkmark" size={20} color={color.ok} />
                </View>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={est.fuerte}>{nombreZona[ult.zona]} · {nombreTipo[ult.tipo]}</Text>
                  <Text style={est.sub}>{fechaCorta(ult.hora_inicio)} · {minutosEntre(ult.hora_inicio, ult.hora_fin)} min · {ult.area_m2} m²</Text>
                </View>
              </Tarjeta>
            </>
          )}

          {ev?.length ? (
            <>
              <Seccion>Eventos recientes</Seccion>
              <Tarjeta style={{ gap: 12 }}>
                {ev.map((x) => (
                  <View key={x.id} style={est.fila}>
                    <Ionicons name={iconoEvento[x.tipo] ?? 'ellipse-outline'} size={16} color={x.tipo === 'fuga' ? color.alerta : color.suave} />
                    <Text style={[est.sub, { flex: 1, color: color.texto }]}>{x.detalle}</Text>
                    <Text style={est.hora}>{new Date(x.momento).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</Text>
                  </View>
                ))}
              </Tarjeta>
            </>
          ) : null}
        </>
      )}
    </Pantalla>
  );
}

// Tarjeta de acción de 170 × 150: la principal va en verde azulado, las demás en blanco
function Modo({ icono, titulo, sub, onPress, off, principal }) {
  return (
    <Pressable onPress={onPress} disabled={off} style={({ pressed }) => [est.modo, principal ? est.modoPrin : est.modoSec, (pressed || off) && { opacity: off ? 0.45 : 0.85 }]}>
      <View style={[est.modoIco, principal ? { backgroundColor: 'rgba(255,255,255,0.16)' } : { backgroundColor: color.primarioClaro }]}>
        <Ionicons name={icono} size={22} color={principal ? '#fff' : color.primario} />
      </View>
      <View style={{ gap: 4 }}>
        <Text style={[est.modoTitulo, principal && { color: '#fff' }]} numberOfLines={1}>{titulo}</Text>
        <Text style={[est.modoSub, principal && { color: '#D3EAE6' }]} numberOfLines={1}>{sub}</Text>
      </View>
    </Pressable>
  );
}

// Un ícono por cada tipo de evento que guarda el servidor (db.evento) y el modo demo
const iconoEvento = {
  obstaculo: 'alert-circle-outline', fuga: 'water', bateria_baja: 'battery-dead', comando: 'phone-portrait-outline',
  voz: 'mic-outline', base: 'home-outline', fin: 'checkmark-done', regreso: 'return-down-back',
  objeto: 'eye-outline', sistema: 'information-circle-outline',
};

const est = StyleSheet.create({
  fila: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  cabecera: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 52, paddingLeft: 4 },
  casa: { fontSize: 26, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.5 },
  ajustes: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  conexion: { position: 'absolute', left: 4, top: 4, flexDirection: 'row', alignItems: 'center', gap: 8, height: 30, paddingHorizontal: 12, borderRadius: 999, backgroundColor: '#fff', ...sombra, shadowOpacity: 0.05, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 1 },
  conexionTxt: { fontSize: 12, fontWeight: '500', color: '#3F444A' },
  punto: { width: 8, height: 8, borderRadius: 4 },
  estadoFila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, paddingHorizontal: 4 },
  nombre: { fontSize: 32, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.8 },
  bateria: { fontSize: 15, fontWeight: '600', color: color.texto },
  sep: { width: 1, height: 16, backgroundColor: '#D3CBBF' },
  sub: { fontSize: 14, color: color.texto2 },
  abrir: { flexDirection: 'row', alignItems: 'center', gap: 2, height: 56, paddingLeft: 24, paddingRight: 16, borderRadius: 999, backgroundColor: '#fff', ...sombra },
  abrirTxt: { fontSize: 18, fontFamily: fuente.titulo, color: color.texto },

  rail: { marginHorizontal: -16 },
  railDentro: { gap: 12, paddingHorizontal: 16, paddingVertical: 8 },
  modo: { width: 170, height: 150, padding: 18, borderRadius: 24, justifyContent: 'space-between' },
  modoPrin: { backgroundColor: color.primario, shadowColor: color.primario, shadowOpacity: 0.22, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, elevation: 5 },
  modoSec: { backgroundColor: '#fff', ...sombra },
  modoIco: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  modoTitulo: { fontSize: 18, fontFamily: fuente.titulo, color: color.texto },
  modoSub: { fontSize: 12, color: color.suave },

  tres: { flexDirection: 'row', gap: 10 },
  seccionFila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingRight: 4 },
  verTodo: { flexDirection: 'row', alignItems: 'center', gap: 2, marginTop: 6 },
  verTodoTxt: { fontSize: 13, fontWeight: '600', color: color.primario },

  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  icoCirculo: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  fuerte: { fontSize: 15, fontWeight: '600', color: color.texto },
  hora: { fontSize: 12, color: color.suave, fontVariant: ['tabular-nums'] },
});
