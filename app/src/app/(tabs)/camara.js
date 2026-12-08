// Lo que ve el robot, casi en vivo (2026-11-28).
// La Pi (servidor/faro.py) sirve la última foto en :8080/foto.jpg, ya con los recuadros de
// obstáculos y el marcador del faro dibujados. Aquí se pide una foto tras otra: la nueva se
// carga escondida y solo cuando terminó reemplaza a la visible (así no parpadea).
import { useEffect, useRef, useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import Pantalla from '../../components/Pantalla';
import { Aviso, Pastilla, Tarjeta, Titulo } from '../../components/ui';
import { alCambiarConfig, leerConfig } from '../../lib/api';
import { color } from '../../lib/tema';

// La API va en :5000; la cámara, en :8080 de la misma Pi
function baseCamara(url) {
  return url.replace(/\/+$/, '').replace(/:\d+$/, '') + ':8080';
}

export default function Camara() {
  const [config, setConfig] = useState(leerConfig());
  const [visible, setVisible] = useState(null);     // foto que se ve
  const [siguiente, setSiguiente] = useState(null); // foto que se está cargando
  const [estado, setEstado] = useState(null);
  const [error, setError] = useState(null);
  const n = useRef(0);

  useEffect(() => alCambiarConfig(setConfig), []);
  const base = baseCamara(config.url);
  const demo = config.modo === 'demo';

  // Primera foto (y cada vez que cambia la dirección de la Pi)
  useEffect(() => {
    if (demo) return;
    setSiguiente(`${base}/foto.jpg?n=${n.current++}`);
  }, [base, demo]);

  // Qué está detectando (texto), cada segundo
  useEffect(() => {
    if (demo) return;
    let vivo = true;
    const pedir = async () => {
      try {
        const r = await fetch(`${base}/estado.json?n=${Date.now()}`);
        if (vivo) { setEstado(await r.json()); setError(null); }
      } catch {
        if (vivo) setError('No llega la cámara. ¿Está prendido el servicio roomba-faro?');
      }
    };
    pedir();
    const reloj = setInterval(pedir, 1000);
    return () => { vivo = false; clearInterval(reloj); };
  }, [base, demo]);

  const cargada = () => {
    setVisible(siguiente);
    setTimeout(() => setSiguiente(`${base}/foto.jpg?n=${n.current++}`), 250);
  };
  const fallo = () => setTimeout(() => setSiguiente(`${base}/foto.jpg?n=${n.current++}`), 1500);

  const m = estado?.marcador;
  const o = estado?.obstaculo;
  const marcadorVisto = m && m.hace_s < 1.5;
  const obstaculoCerca = o && o.hace_s < 1.5;

  return (
    <Pantalla>
      <Titulo>Lo que ve el robot</Titulo>
      {demo && <Aviso tipo="aviso" texto="En modo demo no hay cámara. Cambia a modo robot en Inicio." />}
      {!demo && error && <Aviso texto={error} />}
      {!demo && (
        <>
          <Tarjeta style={{ padding: 0, overflow: 'hidden' }}>
            <View style={est.marco}>
              {visible && <Image source={{ uri: visible }} style={est.foto} resizeMode="contain" fadeDuration={0} />}
              {!visible && <Text style={est.espera}>Conectando con la cámara…</Text>}
              {siguiente && (
                <Image source={{ uri: siguiente }} style={est.oculta} onLoad={cargada} onError={fallo} fadeDuration={0} />
              )}
            </View>
          </Tarjeta>

          <Tarjeta style={{ gap: 10 }}>
            <View style={est.fila}>
              <Text style={est.etiqueta}>Obstáculo</Text>
              <Pastilla
                texto={obstaculoCerca ? `${o.nombre} a ${Math.round(o.dist * 100)} cm` : 'Ninguno cerca'}
                tono={obstaculoCerca ? color.alerta : color.ok}
              />
            </View>
            <View style={est.fila}>
              <Text style={est.etiqueta}>Faro (marcador)</Text>
              <Pastilla
                texto={marcadorVisto ? `${m.dist.toFixed(2)} m · ${m.angulo > 0 ? '+' : ''}${m.angulo.toFixed(1)}°` : 'No se ve'}
                tono={marcadorVisto ? color.primario : color.suave}
              />
            </View>
            {estado?.objetos?.length > 0 && (
              <Text style={est.sub}>
                Ve: {estado.objetos.map((x) => (x.dist == null ? x.nombre : `${x.nombre} (${Math.round(x.dist * 100)} cm)`)).join(', ')}
              </Text>
            )}
            <Text style={est.sub}>Recuadro rojo = obstáculo enfrente a menos de 45 cm: el robot lo esquiva. Gris = lo ve, pero no cuenta como obstáculo.</Text>
          </Tarjeta>
        </>
      )}
    </Pantalla>
  );
}

const est = StyleSheet.create({
  marco: { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000', justifyContent: 'center' },
  foto: { width: '100%', height: '100%' },
  oculta: { position: 'absolute', width: 1, height: 1, opacity: 0 },
  espera: { color: '#fff', textAlign: 'center' },
  fila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  etiqueta: { color: color.texto, fontWeight: '600' },
  sub: { color: color.suave, fontSize: 13 },
});
