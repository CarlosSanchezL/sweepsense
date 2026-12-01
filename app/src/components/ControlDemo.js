// Widgets que solo existen en el modo demo: potencia de la turbina, control manual y alertas
// de bumper / desnivel / inclinación (MPU). Con el robot real no se muestran porque todavía
// no están en el hardware (sin bomba, sin control manual en el puente).
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Etiqueta, Pastilla, Segmentado, Tarjeta } from './ui';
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
        <Pastilla texto="Demo" tono={color.suave} />
      </View>
      <Segmentado valor={sel} cambiar={poner} opciones={POTENCIAS} />
    </Tarjeta>
  );
}

export function ControlManual({ e, alCambiar }) {
  const [ocupado, setOcupado] = useState(false);
  const ir = async (direccion) => {
    setOcupado(true);
    try { await api.comando({ accion: 'manual', direccion }); await alCambiar?.(); }
    catch (err) { avisar('No se pudo mover', err.message); }
    finally { setOcupado(false); }
  };
  const off = ocupado || e.fuga || e.modo === 'limpiando';
  return (
    <Tarjeta style={{ gap: 12 }}>
      <View style={est.fila}>
        <Ionicons name="game-controller-outline" size={20} color={color.primario} />
        <Text style={est.titulo}>Control manual</Text>
        <Pastilla texto="Demo" tono={color.suave} />
      </View>
      {e.modo === 'limpiando' && <Text style={est.sub}>Pausa la limpieza para manejarlo a mano.</Text>}
      <View style={est.cruz}>
        <Tecla icono="chevron-up" off={off} onPress={() => ir('adelante')} />
        <View style={est.cruzFila}>
          <Tecla icono="chevron-back" off={off} onPress={() => ir('izquierda')} />
          <Tecla icono="stop" off={ocupado} onPress={() => ir('parar')} alerta />
          <Tecla icono="chevron-forward" off={off} onPress={() => ir('derecha')} />
        </View>
        <Tecla icono="chevron-down" off={off} onPress={() => ir('atras')} />
      </View>
    </Tarjeta>
  );
}

function Tecla({ icono, onPress, off, alerta }) {
  return (
    <Pressable onPress={onPress} disabled={off} accessibilityLabel={icono}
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

// Tarjetas de sensores (MPU y bumper) para la pantalla Sensores
export function SensoresDemo({ e }) {
  const b = e.bumper ?? {};
  const inclinado = Math.abs(e.inclinacion ?? 0) >= 10;
  return (
    <>
      <Etiqueta>Solo demo</Etiqueta>
      <View style={est.grid}>
        <Cuadro etiqueta="Bumper" valor={b.izq || b.der ? (b.izq && b.der ? 'Frontal' : b.izq ? 'Izquierdo' : 'Derecho') : 'Libre'} tono={b.izq || b.der ? color.alerta : color.ok} icono="shield-outline" />
        <Cuadro etiqueta="Desnivel" valor={e.desnivel ? 'Detectado' : 'Piso firme'} tono={e.desnivel ? color.alerta : color.ok} icono="trending-down-outline" />
        <Cuadro etiqueta="Inclinación · MPU" valor={`${e.inclinacion ?? 0}°`} tono={inclinado ? color.alerta : color.ok} icono="speedometer-outline" />
        <Cuadro etiqueta="Giro · MPU" valor={`${e.giro ?? 0} °/s`} tono={color.primario} icono="sync-outline" />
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
