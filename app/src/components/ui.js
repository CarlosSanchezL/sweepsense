import { Pressable, StyleSheet, Text, View, ActivityIndicator } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { color, fuente, radio, sombra } from '../lib/tema';

export function Tarjeta({ children, style }) {
  return <View style={[est.tarjeta, style]}>{children}</View>;
}

// Indicador: etiqueta arriba y valor grande (Space Grotesk), con ícono tintado
export function Indicador({ icono, valor, etiqueta, tono = color.primario, style }) {
  return (
    <View style={[est.indicador, style]}>
      <View style={est.indicadorTop}>
        <Text style={est.etiqueta} numberOfLines={1}>{etiqueta}</Text>
        <Ionicons name={icono} size={18} color={tono} />
      </View>
      <Text style={est.valor} numberOfLines={1} adjustsFontSizeToFit>{valor}</Text>
    </View>
  );
}

export function Boton({ titulo, icono, onPress, tipo = 'primario', deshabilitado, style }) {
  const prim = tipo === 'primario';
  const peligro = tipo === 'peligro';
  return (
    <Pressable
      onPress={onPress}
      disabled={deshabilitado}
      style={({ pressed }) => [
        est.boton,
        prim && est.botonPrim,
        peligro && { backgroundColor: color.alerta + '14' },
        (pressed || deshabilitado) && { opacity: deshabilitado ? 0.4 : 0.85 },
        style,
      ]}
    >
      {icono ? <Ionicons name={icono} size={18} color={prim ? '#fff' : peligro ? color.alerta : color.texto} /> : null}
      <Text style={[est.botonTxt, prim && { color: '#fff' }, peligro && { color: color.alerta }]}>{titulo}</Text>
    </Pressable>
  );
}

export function Titulo({ children, derecha }) {
  return (
    <View style={est.tituloFila}>
      <Text style={est.titulo}>{children}</Text>
      {derecha}
    </View>
  );
}

export function Seccion({ children }) {
  return <Text style={est.seccion}>{children}</Text>;
}

export function Aviso({ texto, tipo = 'error' }) {
  const c = tipo === 'error' ? color.alerta : color.aviso;
  return (
    <View style={[est.aviso, { backgroundColor: tipo === 'error' ? color.alerta + '14' : color.avisoClaro }]}>
      <Ionicons name={tipo === 'error' ? 'warning' : 'information-circle'} size={18} color={c} />
      <Text style={[est.avisoTxt, { color: tipo === 'error' ? color.alerta : '#7A3606' }]}>{texto}</Text>
    </View>
  );
}

export function Cargando() {
  return (
    <View style={{ padding: 40, alignItems: 'center' }}>
      <ActivityIndicator color={color.primario} />
    </View>
  );
}

export function Pastilla({ texto, tono = color.primario }) {
  return (
    <View style={[est.pastilla, { backgroundColor: tono + '1A' }]}>
      <View style={[est.punto, { backgroundColor: tono }]} />
      <Text style={[est.pastillaTxt, { color: tono }]}>{texto}</Text>
    </View>
  );
}


// Tarjeta chica con etiqueta arriba y cifra grande (Área, Tiempo, Cobertura…)
export function Medida({ etiqueta, valor, unidad, style }) {
  return (
    <View style={[est.medida, style]}>
      <Text style={est.medidaEtiqueta}>{etiqueta}</Text>
      <Text style={est.medidaValor} numberOfLines={1} adjustsFontSizeToFit>
        {valor}{unidad ? <Text style={est.medidaUnidad}> {unidad}</Text> : null}
      </Text>
    </View>
  );
}

// Etiqueta pequeña en mayúsculas para encabezar un grupo dentro de una tarjeta
export function Etiqueta({ children }) {
  return <Text style={est.etiquetaMin}>{children}</Text>;
}

// Control segmentado: opciones = [[id, texto], ...]
export function Segmentado({ valor, cambiar, opciones }) {
  return (
    <View style={est.segmentado} accessibilityRole="radiogroup">
      {opciones.map(([id, texto]) => {
        const sel = id === valor;
        return (
          <Pressable key={id} onPress={() => cambiar(id)} accessibilityState={{ selected: sel }} style={[est.seg, sel && est.segSel]}>
            <Text style={[est.segTxt, sel && { color: color.texto }]} numberOfLines={1} adjustsFontSizeToFit>{texto}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export const est = StyleSheet.create({
  tarjeta: { backgroundColor: color.tarjeta, borderRadius: radio, padding: 18, ...sombra },
  indicador: { flexGrow: 1, flexBasis: '45%', minWidth: 140, gap: 10, padding: 14, borderRadius: 20, backgroundColor: color.tarjeta, ...sombra, shadowOpacity: 0.04, shadowRadius: 12, shadowOffset: { width: 0, height: 4 } },
  indicadorTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 },
  valor: { fontSize: 22, fontFamily: fuente.titulo, color: color.texto },
  etiqueta: { fontSize: 12, fontWeight: '600', color: color.texto2, flexShrink: 1 },
  boton: { flexDirection: 'row', gap: 8, alignItems: 'center', justifyContent: 'center', height: 56, paddingHorizontal: 18, borderRadius: 18, backgroundColor: color.suave2 },
  botonPrim: { backgroundColor: color.primario, shadowColor: color.primario, shadowOpacity: 0.22, shadowRadius: 24, shadowOffset: { width: 0, height: 10 } },
  botonTxt: { fontSize: 16, fontFamily: fuente.titulo, color: color.texto },
  tituloFila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 2 },
  titulo: { fontSize: 28, fontFamily: fuente.titulo, color: color.texto, letterSpacing: -0.5 },
  seccion: { fontSize: 12, fontWeight: '600', color: color.etiqueta, textTransform: 'uppercase', letterSpacing: 0.7, marginTop: 6, marginLeft: 4 },
  aviso: { flexDirection: 'row', gap: 10, alignItems: 'center', padding: 14, borderRadius: 18 },
  avisoTxt: { flex: 1, fontSize: 13.5, fontWeight: '500', lineHeight: 18 },
  medida: { flex: 1, padding: 12, paddingHorizontal: 14, borderRadius: 18, backgroundColor: color.tarjeta, gap: 2 },
  medidaEtiqueta: { fontSize: 12, color: color.suave },
  medidaValor: { fontSize: 22, fontFamily: fuente.titulo, color: color.texto },
  medidaUnidad: { fontSize: 13, fontWeight: '500', color: color.texto2 },
  etiquetaMin: { fontSize: 12, fontWeight: '600', color: color.etiqueta, textTransform: 'uppercase', letterSpacing: 0.7 },
  segmentado: { flexDirection: 'row', gap: 4, padding: 4, borderRadius: 14, backgroundColor: color.suave2 },
  seg: { flex: 1, height: 40, borderRadius: 11, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 4 },
  segSel: { backgroundColor: '#fff', shadowColor: '#17191C', shadowOpacity: 0.14, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 1 },
  segTxt: { fontSize: 13, fontWeight: '600', color: color.texto2 },
  pastilla: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, paddingHorizontal: 12, borderRadius: 999, alignSelf: 'flex-start' },
  punto: { width: 8, height: 8, borderRadius: 4 },
  pastillaTxt: { fontSize: 13, fontWeight: '600' },
});
