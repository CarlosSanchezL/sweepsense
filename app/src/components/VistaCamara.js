// Vista chica de la cámara del robot para la pantalla de Control manual.
// Igual que la pestaña Cámara: la Pi (servidor/faro.py, servicio roomba-faro) sirve la última
// foto en :8080/foto.jpg; se pide una tras otra y la nueva se carga escondida para no parpadear.
// Solo pide fotos mientras la pantalla está visible.
import { useEffect, useRef, useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { useIsFocused } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { alCambiarConfig, leerConfig } from '../lib/api';
import { color, radio } from '../lib/tema';

// La API va en :5000; la cámara, en :8080 de la misma Pi
const baseCamara = (url) => url.replace(/\/+$/, '').replace(/:\d+$/, '') + ':8080';

export default function VistaCamara({ alto = 190 }) {
  const enfocada = useIsFocused();
  const [config, setConfig] = useState(leerConfig());
  const [visible, setVisible] = useState(null);
  const [siguiente, setSiguiente] = useState(null);
  const [obstaculo, setObstaculo] = useState(null);
  const [sinCamara, setSinCamara] = useState(false);
  const n = useRef(0);

  useEffect(() => alCambiarConfig(setConfig), []);
  const base = baseCamara(config.url);
  const demo = config.modo === 'demo';
  const activa = enfocada && !demo;

  useEffect(() => {
    if (!activa) { setSiguiente(null); return; }
    setSiguiente(`${base}/foto.jpg?n=${n.current++}`);
  }, [base, activa]);

  // Obstáculo cercano (texto), cada segundo
  useEffect(() => {
    if (!activa) return undefined;
    let vivo = true;
    const pedir = async () => {
      try {
        const r = await fetch(`${base}/estado.json?n=${Date.now()}`);
        const d = await r.json();
        if (vivo) { setObstaculo(d?.obstaculo && d.obstaculo.hace_s < 1.5 ? d.obstaculo : null); setSinCamara(false); }
      } catch {
        if (vivo) setSinCamara(true);
      }
    };
    pedir();
    const reloj = setInterval(pedir, 1000);
    return () => { vivo = false; clearInterval(reloj); };
  }, [base, activa]);

  const cargada = () => {
    setVisible(siguiente);
    if (activa) setTimeout(() => setSiguiente(`${base}/foto.jpg?n=${n.current++}`), 150);
  };
  const fallo = () => {
    if (activa) setTimeout(() => setSiguiente(`${base}/foto.jpg?n=${n.current++}`), 1500);
  };

  let texto = null;
  if (demo) texto = 'En modo demo no hay cámara';
  else if (!visible) texto = sinCamara ? 'No llega la cámara (¿está prendido roomba-faro?)' : 'Conectando con la cámara…';

  return (
    <View style={[est.marco, { height: alto }]}>
      {visible && !demo && <Image source={{ uri: visible }} style={est.foto} resizeMode="contain" fadeDuration={0} />}
      {texto && (
        <View style={est.centro}>
          <Ionicons name="videocam-off-outline" size={26} color="#ffffffaa" />
          <Text style={est.texto}>{texto}</Text>
        </View>
      )}
      {siguiente && <Image source={{ uri: siguiente }} style={est.oculta} onLoad={cargada} onError={fallo} fadeDuration={0} />}
      {!demo && visible && (
        <View style={[est.etiqueta, { backgroundColor: obstaculo ? color.alerta : '#00000088' }]}>
          <Ionicons name={obstaculo ? 'warning' : 'videocam'} size={13} color="#fff" />
          <Text style={est.etiquetaTxt}>
            {obstaculo ? `${obstaculo.nombre} a ${Math.round(obstaculo.dist * 100)} cm` : 'En vivo'}
          </Text>
        </View>
      )}
    </View>
  );
}

const est = StyleSheet.create({
  marco: { width: '100%', borderRadius: radio, overflow: 'hidden', backgroundColor: '#111', justifyContent: 'center' },
  foto: { width: '100%', height: '100%' },
  oculta: { position: 'absolute', width: 1, height: 1, opacity: 0 },
  centro: { alignItems: 'center', gap: 6, paddingHorizontal: 16 },
  texto: { color: '#ffffffcc', textAlign: 'center', fontSize: 13 },
  etiqueta: { position: 'absolute', top: 10, left: 10, flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 4, paddingHorizontal: 9, borderRadius: 999 },
  etiquetaTxt: { color: '#fff', fontSize: 12, fontWeight: '600' },
});
