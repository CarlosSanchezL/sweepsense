// Mapa de limpieza (diseño "Limpieza en curso"): estado, mapa con ruta, medidas y acciones.
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import Pantalla from '../../components/Pantalla';
import MapaRobot from '../../components/MapaRobot';
import { Aviso, Cargando, Medida, Titulo } from '../../components/ui';
import { api } from '../../lib/api';
import { avisar } from '../../lib/avisar';
import { useDatos, duracion } from '../../lib/useDatos';
import { color, fuente, nombreModo, nombreTipo, nombreZona, sombra } from '../../lib/tema';

export default function Mapa() {
  const { datos: m, error } = useDatos(() => api.mapa(), 1500);
  const { datos: e, refrescar } = useDatos(api.estado, 1500);
  const [enviando, setEnviando] = useState(false);
  const se = e?.sesion;
  const ult = e?.ultima_sesion;
  const dato = se ?? ult;

  const mandar = async (cuerpo) => {
    setEnviando(true);
    try { await api.comando(cuerpo); await refrescar(); }
    catch (err) { avisar('No se pudo', err.message); }
    finally { setEnviando(false); }
  };

  const activo = e && ['limpiando', 'pausado', 'regresando'].includes(e.modo);
  const sinRobot = !e?.online;
  const tono = !e ? color.suave : e.modo === 'limpiando' ? color.primario : e.modo === 'pausado' || e.modo === 'regresando' ? color.aviso : color.suave;
  const fondoPastilla = !e ? color.suave2 : e.modo === 'limpiando' ? color.primarioClaro : e.modo === 'pausado' || e.modo === 'regresando' ? color.avisoClaro : color.suave2;

  return (
    <Pantalla alRefrescar={refrescar}>
      <Titulo>Mapa</Titulo>
      {error && <Aviso texto={`Sin conexión con el robot: ${error}`} />}
      {!m && !error && <Cargando />}
      {m && e && (
        <>
          <View style={est.estado}>
            <View style={[est.pastilla, { backgroundColor: fondoPastilla }]}>
              <View style={[est.punto, { backgroundColor: tono }]} />
              <Text style={[est.pastillaTxt, { color: tono === color.suave ? color.texto2 : tono }]}>{nombreModo[e.modo] ?? e.modo}</Text>
            </View>
            <Text style={est.sub} numberOfLines={1}>
              {se ? `${nombreZona[se.zona]} · ${nombreTipo[se.tipo]}` : ult ? `Última: ${nombreZona[ult.zona]}` : 'Sin limpiezas'}
            </Text>
            <Text style={est.porc}>{dato?.cobertura ?? 0}<Text style={est.porcUnidad}> %</Text></Text>
          </View>

          <View style={est.mapa}>
            <MapaRobot mapa={m} />
            <View style={est.leyenda}>
              <Item t="Ruta"><View style={{ width: 14, height: 3, borderRadius: 2, backgroundColor: color.primario }} /></Item>
              <Item t="Limpio"><View style={{ width: 12, height: 12, borderRadius: 3, backgroundColor: color.limpio }} /></Item>
              <Item t="Obstáculo"><View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.obstaculo }} /></Item>
              <Item t="Inicio"><View style={{ width: 8, height: 8, borderRadius: 5, borderWidth: 2, borderColor: color.texto }} /></Item>
            </View>
          </View>

          <View style={{ flexDirection: 'row', gap: 10 }}>
            <Medida etiqueta="Área" valor={dato?.area_m2 ?? 0} unidad="m²" />
            <Medida etiqueta="Tiempo" valor={se ? duracion(se.tiempo_s) : '—'} />
            <Medida etiqueta="Batería" valor={e.bateria ?? '—'} unidad={e.bateria != null ? '%' : undefined} />
          </View>

          <View style={est.acciones}>
            <Lado icono="stop" texto="Detener" off={enviando || sinRobot || !activo} onPress={() => mandar({ accion: 'detener' })} />
            {!activo || e.modo === 'regresando' ? (
              <Grande icono="play" texto="Iniciar" off={enviando || sinRobot} onPress={() => mandar({ accion: 'iniciar', zona: 'completa', tipo: 'aspirar' })} />
            ) : e.modo === 'limpiando' ? (
              <Grande icono="pause" texto="Pausar" off={enviando || sinRobot} onPress={() => mandar({ accion: 'pausar' })} />
            ) : (
              <Grande icono="play" texto="Reanudar" off={enviando || sinRobot || e.fuga} onPress={() => mandar({ accion: 'reanudar' })} />
            )}
            <Lado icono="home" texto="Base" off={enviando || sinRobot || ['regresando', 'cargando'].includes(e.modo)} onPress={() => mandar({ accion: 'regresar' })} />
          </View>
        </>
      )}
    </Pantalla>
  );
}

function Item({ t, children }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      {children}
      <Text style={est.leyendaTxt}>{t}</Text>
    </View>
  );
}

function Grande({ icono, texto, onPress, off }) {
  return (
    <Pressable onPress={onPress} disabled={off} style={({ pressed }) => [est.grande, (pressed || off) && { opacity: off ? 0.45 : 0.85 }]}>
      <Ionicons name={icono} size={20} color="#fff" />
      <Text style={est.grandeTxt}>{texto}</Text>
    </Pressable>
  );
}

function Lado({ icono, texto, onPress, off }) {
  return (
    <Pressable onPress={onPress} disabled={off} style={({ pressed }) => [est.lado, (pressed || off) && { opacity: off ? 0.4 : 0.85 }]}>
      <Ionicons name={icono} size={20} color={color.texto} />
      <Text style={est.ladoTxt}>{texto}</Text>
    </Pressable>
  );
}

const est = StyleSheet.create({
  estado: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 4 },
  pastilla: { flexDirection: 'row', alignItems: 'center', gap: 8, height: 30, paddingHorizontal: 12, borderRadius: 999 },
  punto: { width: 8, height: 8, borderRadius: 4 },
  pastillaTxt: { fontSize: 13, fontWeight: '600' },
  sub: { flex: 1, fontSize: 14, color: color.texto2 },
  porc: { fontSize: 22, fontFamily: fuente.titulo, color: color.texto },
  porcUnidad: { fontSize: 13, fontWeight: '500', color: color.texto2 },
  mapa: { backgroundColor: '#fff', borderRadius: 24, padding: 12, gap: 10, overflow: 'hidden', ...sombra },
  leyenda: { flexDirection: 'row', flexWrap: 'wrap', gap: 16, paddingHorizontal: 4 },
  leyendaTxt: { fontSize: 12, color: color.texto2 },
  acciones: { flexDirection: 'row', gap: 10 },
  grande: { flex: 1, height: 60, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, borderRadius: 18, backgroundColor: color.primario, shadowColor: color.primario, shadowOpacity: 0.22, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, elevation: 5 },
  grandeTxt: { fontSize: 18, fontFamily: fuente.titulo, color: '#fff' },
  lado: { width: 60, height: 60, borderRadius: 18, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center', gap: 2 },
  ladoTxt: { fontSize: 11, fontWeight: '500', color: color.texto },
});
