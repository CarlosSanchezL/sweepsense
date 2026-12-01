// Potencia de la turbina, control manual y alertas de bumper / desnivel / inclinación (MPU).
// Funcionan con el robot simulado y con el real (la API manda estos campos en /api/estado;
// si el servidor es viejo y no los manda, los widgets no se muestran).
import { useEffect, useRef } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Segmentado, Seccion, Tarjeta } from './ui';
import { api } from '../lib/api';
import { avisar } from '../lib/avisar';
import { color, fuente } from '../lib/tema';

const POTENCIAS = [[0, 'Apagada'], [50, 'Baja'], [75, 'Media'], [100, 'Alta']];

export function Turbina({ e, alCambiar }) {
  const sel = e.turbina ?? 75;
  const poner = async (p) => {
    try { await api.comando({ accion: 'turbina', potencia: p }); await alCambiar?.(); }
    catch (err) { avisar('No se pudo', err.message); }
  };
  return (
    <Tarjeta style={{ gap: 10 }}>
      <View style={est.fila}>
        <Ionicons name="aperture-outline" size={20} color={color.primario} />
        <Text style={est.titulo}>Potencia de la turbina</Text>
      </View>
      <Segmentado valor={sel} cambiar={poner} opciones={POTENCIAS} />
    </Tarjeta>
  );
}

const PERMITE_MANUAL = ['en_espera', 'pausado'];
const REPITE_MS = 300; // el robot se mueve 0.6 s por orden: se repite mientras se mantiene el botón

export function ControlManual({ e, alCambiar }) {
  const reloj = useRef(null);
  const parar = () => { if (reloj.current) { clearInterval(reloj.current); reloj.current = null; } };
  useEffect(() => parar, []);

  const mandar = async (direccion) => {
    try { await api.comando({ accion: 'manual', direccion }); }
    catch (err) { parar(); avisar('No se pudo mover', err.message); }
  };
  const empezar = (direccion) => {
    parar();
    mandar(direccion);
    reloj.current = setInterval(() => mandar(direccion), REPITE_MS);
  };
  const soltar = async () => { parar(); await mandar('parar'); await alCambiar?.(); };

  const off = e.fuga || !PERMITE_MANUAL.includes(e.modo);
  return (
    <Tarjeta style={{ gap: 12 }}>
      <View style={est.fila}>
        <Ionicons name="game-controller-outline" size={20} color={color.primario} />
        <Text style={est.titulo}>Control manual</Text>
      </View>
      <Text style={est.sub}>
        {off ? 'Pausa o detén la limpieza para manejarlo a mano.' : 'Mantén presionado para mover. Al soltar se detiene; no avanza hacia un borde o un choque.'}
      </Text>
      <View style={est.cruz}>
        <Tecla icono="chevron-up" off={off} alEmpezar={() => empezar('adelante')} alSoltar={soltar} />
        <View style={est.cruzFila}>
          <Tecla icono="chevron-back" off={off} alEmpezar={() => empezar('izquierda')} alSoltar={soltar} />
          <Tecla icono="stop" alerta alEmpezar={soltar} />
          <Tecla icono="chevron-forward" off={off} alEmpezar={() => empezar('derecha')} alSoltar={soltar} />
        </View>
        <Tecla icono="chevron-down" off={off} alEmpezar={() => empezar('atras')} alSoltar={soltar} />
      </View>
    </Tarjeta>
  );
}

function Tecla({ icono, alEmpezar, alSoltar, off, alerta }) {
  return (
    <Pressable onPressIn={alEmpezar} onPressOut={alSoltar} disabled={off} accessibilityLabel={icono}
      style={({ pressed }) => [est.tecla, alerta && { backgroundColor: color.alerta + '1A' }, (pressed || off) && { opacity: off ? 0.4 : 0.7 }]}>
      <Ionicons name={icono} size={26} color={alerta ? color.alerta : color.primario} />
    </Pressable>
  );
}

// Lista de alertas activas (vacía si todo está bien)
export function alertasSensores(e) {
  const a = [];
  if (e.bumper?.izq || e.bumper?.der) a.push(`Bumper: choque ${e.bumper.izq && e.bumper.der ? 'frontal' : e.bumper.izq ? 'a la izquierda' : 'a la derecha'}.`);
  if (e.desnivel) a.push('Desnivel detectado: el robot se detiene para no caerse.');
  if (e.inclinacion != null && Math.abs(e.inclinacion) >= 10) a.push(`Inclinación de ${Math.abs(e.inclinacion)}° (MPU): el robot podría estar subido en algo.`);
  return a;
}

// Tarjetas de bumper, piso y MPU para la pantalla Sensores
export function SensoresMpu({ e }) {
  const b = e.bumper ?? {};
  const inclinado = Math.abs(e.inclinacion ?? 0) >= 10;
  return (
    <>
      <Seccion>Choques y piso</Seccion>
      <View style={est.grid}>
        <Cuadro etiqueta="Bumper" valor={b.izq || b.der ? (b.izq && b.der ? 'Frontal' : b.izq ? 'Izquierdo' : 'Derecho') : 'Libre'} tono={b.izq || b.der ? color.alerta : color.ok} icono="shield-outline" />
        <Cuadro etiqueta="Desnivel" valor={e.desnivel == null ? '—' : e.desnivel ? 'Detectado' : 'Piso firme'} tono={e.desnivel ? color.alerta : color.ok} icono="trending-down-outline" />
        <Cuadro etiqueta="Inclinación · MPU" valor={e.inclinacion != null ? `${e.inclinacion}°` : '—'} tono={inclinado ? color.alerta : color.ok} icono="speedometer-outline" />
        <Cuadro etiqueta="Giro · MPU" valor={e.giro != null ? `${e.giro} °/s` : '—'} tono={color.primario} icono="sync-outline" />
      </View>
    </>
  );
}

function Cuadro({ etiqueta, valor, tono, icono }) {
  return (
    <View style={est.cuadro}>
      <Text style={est.sub}>{etiqueta}</Text>
      <View style={est.fila}>
        <Ionicons name={icono} size={20} color={tono} />
        <Text style={[est.valor, { color: tono }]} numberOfLines={1}>{valor}</Text>
      </View>
    </View>
  );
}

const est = StyleSheet.create({
  fila: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  titulo: { flex: 1, fontSize: 15, fontWeight: '600', color: color.texto },
  sub: { fontSize: 12.5, color: color.suave },
  cruz: { alignItems: 'center', gap: 8 },
  cruzFila: { flexDirection: 'row', gap: 8 },
  tecla: { width: 64, height: 64, borderRadius: 20, backgroundColor: color.primarioClaro, alignItems: 'center', justifyContent: 'center' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  cuadro: { flexBasis: '47%', flexGrow: 1, padding: 14, borderRadius: 20, backgroundColor: '#fff', gap: 8 },
  valor: { fontSize: 17, fontFamily: fuente.titulo },
});
