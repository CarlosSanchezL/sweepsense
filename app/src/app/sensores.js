// Sensores: lo que el robot reporta hoy a la Pi (batería INA219, sensor de fuga, enlace con el ESP32).
// Solo muestra datos que sí llegan por /api/estado y /api/lecturas.
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import Pantalla from '../components/Pantalla';
import Grafica from '../components/Grafica';
import { Aviso, Cargando, Seccion } from '../components/ui';
import { SensoresDemo, alertasSensores } from '../components/ControlDemo';
import { api, leerConfig } from '../lib/api';
import { useDatos } from '../lib/useDatos';
import { color, fuente, nombreModo, sombra } from '../lib/tema';

export default function Sensores() {
  const { datos: e, error, refrescar } = useDatos(api.estado, 2000);
  const { datos: lecturas } = useDatos(() => api.lecturas(30), 5000);

  const demo = leerConfig().modo === 'demo';
  const bateria = e?.bateria;
  const baja = bateria != null && bateria < 20;
  const amperes = e?.corriente_ma != null ? Math.abs(e.corriente_ma) / 1000 : null;
  const watts = amperes != null && e?.voltaje != null ? e.voltaje * amperes : null;

  return (
    <Pantalla alRefrescar={refrescar}>
      <View style={est.cabecera}>
        <Pressable onPress={() => router.back()} hitSlop={10} accessibilityLabel="Volver" style={est.atras}>
          <Ionicons name="chevron-back" size={24} color={color.texto} />
        </Pressable>
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={est.titulo}>Sensores</Text>
          <View style={est.fila}>
            <View style={[est.punto, { backgroundColor: e?.online ? color.ok : color.suave }]} />
            <Text style={est.sub}>{!e ? 'Conectando…' : e.online ? 'En vivo · se actualiza cada 2 s' : 'Sin lecturas del robot'}</Text>
          </View>
        </View>
      </View>

      {error && <Aviso texto={`Sin conexión con el robot: ${error}`} />}
      {!e && !error && <Cargando />}

      {e && (
        <>
          {e.fuga && <Aviso texto="¡Agua detectada! La bomba y la turbina se apagaron. Revisa el robot." />}

          <View style={est.tarjeta}>
            <View style={est.fila2}>
              <View style={{ gap: 2 }}>
                <Text style={est.etiqueta}>Batería</Text>
                <Text style={[est.grande, baja && { color: color.alerta }]}>{bateria != null ? `${bateria} %` : '—'}</Text>
              </View>
              <View style={est.chip}><Text style={est.chipTxt}>INA219</Text></View>
            </View>
            <View style={est.barra}>
              <View style={[est.barraLlena, { width: `${Math.max(0, Math.min(100, bateria ?? 0))}%`, backgroundColor: baja ? color.alerta : color.primario }]} />
            </View>
            <View style={est.tres}>
              <Cifra etiqueta="Voltaje" valor={e.voltaje != null ? `${e.voltaje} V` : '—'} />
              <Cifra etiqueta="Corriente" valor={amperes != null ? `${amperes.toFixed(2)} A` : '—'} />
              <Cifra etiqueta="Potencia" valor={watts != null ? `${watts.toFixed(1)} W` : '—'} />
            </View>
            {e.corriente_ma != null && e.corriente_ma < 0 && <Text style={est.nota}>Corriente negativa: la batería se está cargando.</Text>}
          </View>

          <Seccion>Estado</Seccion>
          <View style={est.grid}>
            <Tile etiqueta="Fuga de agua">
              <View style={est.tileFila}>
                <Text style={[est.tileValor, { color: e.fuga ? color.alerta : color.ok }]}>{e.fuga ? 'Fuga' : 'Sin fuga'}</Text>
                <View style={[est.icoCirculo, { backgroundColor: e.fuga ? color.alerta + '1A' : color.okClaro }]}>
                  <Ionicons name="water-outline" size={22} color={e.fuga ? color.alerta : color.ok} />
                </View>
              </View>
            </Tile>
            <Tile etiqueta="Enlace · ESP32">
              <View style={est.fila}>
                <View style={[est.punto, { backgroundColor: e.online ? color.ok : color.alerta }]} />
                <Text style={est.tileValor}>{e.online ? 'En línea' : 'Sin datos'}</Text>
              </View>
            </Tile>
            <Tile etiqueta="Modo del robot">
              <Text style={est.tileValor} numberOfLines={1} adjustsFontSizeToFit>{e.cargando ? 'Cargando' : (nombreModo[e.modo] ?? e.modo)}</Text>
            </Tile>
            <Tile etiqueta="Cámara Pi">
              <Pressable onPress={() => router.push('/camara')} hitSlop={8} style={est.fila}>
                <Text style={est.enlace}>Ver cámara</Text>
                <Ionicons name="arrow-forward" size={16} color={color.primario} />
              </Pressable>
            </Tile>
          </View>

          {demo && alertasSensores(e).map((a) => <Aviso key={a} texto={a} />)}
          {demo && <SensoresDemo e={e} />}

          <Seccion>Batería · últimos 30 min (%)</Seccion>
          <View style={est.tarjeta}>
            <Grafica datos={lecturas} campo="bateria" unidad="%" paso={10} max={100} />
          </View>
        </>
      )}
    </Pantalla>
  );
}

function Cifra({ etiqueta, valor }) {
  return (
    <View style={{ flex: 1, gap: 2 }}>
      <Text style={est.sub}>{etiqueta}</Text>
      <Text style={est.cifra}>{valor}</Text>
    </View>
  );
}

function Tile({ etiqueta, children }) {
  return (
    <View style={est.tile}>
      <Text style={est.etiqueta}>{etiqueta}</Text>
      {children}
    </View>
  );
}

const est = StyleSheet.create({
  cabecera: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 56 },
  atras: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center', ...sombra, shadowOpacity: 0.05, shadowRadius: 8, shadowOffset: { width: 0, height: 2 } },
  titulo: { fontSize: 28, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.5 },
  fila: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  fila2: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between' },
  punto: { width: 8, height: 8, borderRadius: 4 },
  sub: { fontSize: 12.5, color: color.suave },
  tarjeta: { backgroundColor: '#fff', borderRadius: 24, padding: 18, gap: 14, ...sombra },
  etiqueta: { fontSize: 12.5, fontWeight: '600', color: color.texto2 },
  grande: { fontSize: 36, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.5 },
  chip: { height: 26, paddingHorizontal: 10, borderRadius: 999, backgroundColor: color.suave2, alignItems: 'center', justifyContent: 'center' },
  chipTxt: { fontSize: 11, fontWeight: '600', color: color.texto2 },
  barra: { height: 8, borderRadius: 4, backgroundColor: color.pendiente, overflow: 'hidden' },
  barraLlena: { height: 8, borderRadius: 4 },
  tres: { flexDirection: 'row', gap: 8 },
  cifra: { fontSize: 18, fontFamily: fuente.titulo, color: color.texto },
  nota: { fontSize: 12.5, color: color.suave },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  tile: { flexBasis: '47%', flexGrow: 1, minHeight: 100, padding: 14, borderRadius: 20, backgroundColor: '#fff', justifyContent: 'space-between', gap: 10 },
  tileFila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  tileValor: { fontSize: 18, fontFamily: fuente.titulo, color: color.texto },
  icoCirculo: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  enlace: { fontSize: 14, fontWeight: '600', color: color.primario },
});
