import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Pantalla from '../../components/Pantalla';
import { Aviso, Boton, Cargando, Etiqueta, Segmentado, Tarjeta, Titulo } from '../../components/ui';
import { api, leerConfig } from '../../lib/api';
import { avisar } from '../../lib/avisar';
import { useDatos } from '../../lib/useDatos';
import { color, nombreTipo, nombreZona } from '../../lib/tema';

const PESTANAS = [
  { id: 'pendiente', t: 'Pendientes' },
  { id: 'en_proceso', t: 'En proceso' },
  { id: 'completada', t: 'Completadas' },
];
const iconoZona = { completa: 'square-outline', izquierda: 'arrow-back-circle-outline', derecha: 'arrow-forward-circle-outline' };
const areaZona = { completa: '9 m²', izquierda: '4.5 m²', derecha: '4.5 m²' };

export default function Tareas() {
  const { datos: tareas, error, refrescar } = useDatos(api.tareas, 2500);
  const [pestana, setPestana] = useState('pendiente');
  const [zona, setZona] = useState('completa');
  const [tipo, setTipo] = useState('aspirar');
  const [enviando, setEnviando] = useState(false);

  // Deja la limpieza en "Pendientes" para iniciarla después con el ▶
  const guardar = async (cuerpo) => {
    setEnviando(true);
    try { await api.crearTarea(cuerpo); await refrescar(); setPestana('pendiente'); }
    catch (e) { avisar('No se pudo guardar', e.message); }
    finally { setEnviando(false); }
  };

  const iniciar = async (cuerpo) => {
    setEnviando(true);
    try { await api.comando({ accion: 'iniciar', ...cuerpo }); await refrescar(); setPestana('en_proceso'); }
    catch (e) { avisar('No se pudo iniciar', e.message); }
    finally { setEnviando(false); }
  };

  const lista = (tareas ?? []).filter((t) => t.estado === pestana);

  return (
    <Pantalla alRefrescar={refrescar}>
      <Titulo>Tareas</Titulo>
      {error && <Aviso texto={`Sin conexión con el robot: ${error}`} />}

      <Tarjeta style={{ gap: 12 }}>
        <Text style={est.fuerte}>Nueva limpieza</Text>
        <Etiqueta>Zona</Etiqueta>
        <Segmentado valor={zona} cambiar={setZona} opciones={[['completa', 'Completa'], ['izquierda', 'Izquierda'], ['derecha', 'Derecha']]} />
        <Etiqueta>Tipo</Etiqueta>
        <Segmentado valor={tipo} cambiar={setTipo} opciones={leerConfig().modo === 'demo' ? Object.entries(nombreTipo) : [['aspirar', nombreTipo.aspirar]]} />
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Boton style={{ flex: 1 }} titulo="Iniciar ahora" icono="play" deshabilitado={enviando} onPress={() => iniciar({ zona, tipo })} />
          <Boton style={{ flex: 1 }} tipo="secundario" titulo="Guardar" icono="bookmark-outline" deshabilitado={enviando} onPress={() => guardar({ zona, tipo })} />
        </View>
      </Tarjeta>

      <Segmentado
        valor={pestana}
        cambiar={setPestana}
        opciones={PESTANAS.map((p) => [p.id, `${p.t} (${(tareas ?? []).filter((t) => t.estado === p.id).length})`])}
      />

      {!tareas && !error && <Cargando />}
      {tareas && !lista.length && <Text style={[est.sub, { textAlign: 'center', padding: 24 }]}>No hay tareas aquí.</Text>}
      {lista.map((t) => (
        <Tarjeta key={t.id} style={est.fila}>
          <View style={est.icono}><Ionicons name={iconoZona[t.zona]} size={22} color={color.primario} /></View>
          <View style={{ flex: 1 }}>
            <Text style={est.fuerte}>{nombreZona[t.zona]}</Text>
            <Text style={est.sub}>{nombreTipo[t.tipo]} · ~{areaZona[t.zona]}</Text>
          </View>
          {t.estado === 'pendiente' && (
            <Pressable onPress={() => iniciar({ zona: t.zona, tipo: t.tipo, tarea_id: t.id })} disabled={enviando} hitSlop={8} accessibilityLabel="Iniciar tarea">
              <Ionicons name="play-circle-outline" size={34} color={color.primario} />
            </Pressable>
          )}
          {t.estado === 'en_proceso' && <Ionicons name="sync" size={24} color={color.aviso} />}
          {t.estado === 'completada' && <Ionicons name="checkmark-circle" size={26} color={color.ok} />}
        </Tarjeta>
      ))}
    </Pantalla>
  );
}

const est = StyleSheet.create({
  fila: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  icono: { width: 44, height: 44, borderRadius: 22, backgroundColor: color.primarioClaro, alignItems: 'center', justifyContent: 'center' },
  fuerte: { fontSize: 15.5, fontWeight: '600', color: color.texto },
  sub: { fontSize: 13, color: color.suave },
});
