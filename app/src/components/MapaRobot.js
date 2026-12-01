import { useState } from 'react';
import { View } from 'react-native';
import Svg, { Rect, Polyline, Circle, Path, G, Defs, Pattern } from 'react-native-svg';
import { color } from '../lib/tema';

// Dibuja la cuadrícula del área (10×10 celdas de 30 cm) con lo limpio, la ruta, obstáculos, base y robot.
// `mini` es la versión chica del Historial (celdas sueltas); la grande sigue el diseño de "Limpieza en curso":
// piso con contorno, zona limpia en un solo bloque, ruta, obstáculos naranja, inicio y robot con rumbo.
export default function MapaRobot({ mapa, mini = false }) {
  const [ancho, setAncho] = useState(0);
  if (!mapa) return <View style={{ aspectRatio: 1 }} />;
  const { ancho: nx, alto: ny, celdas = [], ruta = [], obstaculos = [], base, robot } = mapa;
  const limpio = new Set(celdas.map(([x, y]) => `${x},${y}`));

  if (mini) {
    const c = ancho / nx;
    const gap = 2.5;
    return (
      <View style={{ width: '100%', aspectRatio: nx / ny }} onLayout={(e) => setAncho(e.nativeEvent.layout.width)}>
        {ancho > 0 && (
          <Svg width={ancho} height={(ancho * ny) / nx}>
            {Array.from({ length: ny }).map((_, y) =>
              Array.from({ length: nx }).map((__, x) => (
                <Rect key={`${x}-${y}`} x={x * c + gap / 2} y={y * c + gap / 2} width={c - gap} height={c - gap} rx={4}
                  fill={limpio.has(`${x},${y}`) ? color.limpio : color.pendiente} />
              ))
            )}
            {obstaculos.map(([x, y]) => (
              <Rect key={`o${x}-${y}`} x={x * c + c * 0.18} y={y * c + c * 0.18} width={c * 0.64} height={c * 0.64} rx={c * 0.12} fill={color.obstaculo} />
            ))}
            {base && (
              <G x={base[0] * c + c / 2} y={base[1] * c + c / 2}>
                <Circle r={c * 0.42} fill="#fff" stroke={color.primario} strokeWidth={1} />
                <Path d={`M ${-c * 0.2} ${c * 0.02} L 0 ${-c * 0.2} L ${c * 0.2} ${c * 0.02} L ${c * 0.2} ${c * 0.2} L ${-c * 0.2} ${c * 0.2} Z`} fill={color.primario} />
              </G>
            )}
          </Svg>
        )}
      </View>
    );
  }

  // Versión grande
  const pad = 12;
  const c = Math.max(0, (ancho - pad * 2) / nx);
  const alto = c * ny + pad * 2;
  const P = ([x, y]) => [pad + x * c + c / 2, pad + y * c + c / 2];
  const camino = ruta.map(P);
  // Rumbo: del penúltimo al último punto del recorrido
  let rumbo = -90;
  if (camino.length > 1) {
    const [x0, y0] = camino[camino.length - 2];
    const [x1, y1] = camino[camino.length - 1];
    if (x0 !== x1 || y0 !== y1) rumbo = (Math.atan2(y1 - y0, x1 - x0) * 180) / Math.PI;
  }

  return (
    <View style={{ width: '100%' }} onLayout={(e) => setAncho(e.nativeEvent.layout.width)}>
      {ancho > 0 && (
        <Svg width={ancho} height={alto}>
          <Defs>
            <Pattern id="puntos" width="13" height="13" patternUnits="userSpaceOnUse">
              <Circle cx="1.5" cy="1.5" r="1" fill="#E6E0D7" />
            </Pattern>
          </Defs>
          <Rect x="0" y="0" width={ancho} height={alto} fill="url(#puntos)" />
          <Rect x={pad} y={pad} width={c * nx} height={c * ny} rx="8" fill="#FBF9F6" stroke="#B9B0A3" strokeWidth="3" />
          {Array.from({ length: ny }).map((_, y) =>
            Array.from({ length: nx }).map((__, x) =>
              limpio.has(`${x},${y}`) ? (
                <Rect key={`${x}-${y}`} x={pad + x * c - 0.3} y={pad + y * c - 0.3} width={c + 0.6} height={c + 0.6} fill={color.limpio} />
              ) : null
            )
          )}
          <Rect x={pad} y={pad} width={c * nx} height={c * ny} rx="8" fill="none" stroke="#B9B0A3" strokeWidth="3" />
          {camino.length > 1 && (
            <Polyline points={camino.map(([x, y]) => `${x},${y}`).join(' ')} fill="none" stroke={color.primario} strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round" />
          )}
          {obstaculos.map(([x, y]) => {
            const [px, py] = P([x, y]);
            return <Circle key={`o${x}-${y}`} cx={px} cy={py} r={Math.max(5, c * 0.22)} fill={color.obstaculo} stroke="#fff" strokeWidth="2" />;
          })}
          {base && (() => {
            const [px, py] = P(base);
            return (
              <G>
                <Circle cx={px} cy={py} r="6" fill="#fff" stroke={color.texto} strokeWidth="2" />
                <Circle cx={px} cy={py} r="2" fill={color.texto} />
              </G>
            );
          })()}
          {robot && (() => {
            const [px, py] = P(robot);
            return (
              <G>
                <Circle cx={px} cy={py} r="18" fill={color.primario} opacity="0.14" />
                <Circle cx={px} cy={py} r="9" fill={color.primario} stroke="#fff" strokeWidth="3" />
                <G transform={`translate(${px} ${py}) rotate(${rumbo + 90})`}>
                  <Path d="M0 -6.5 L4 1 L0 -1 L-4 1 Z" fill="#fff" />
                </G>
              </G>
            );
          })()}
        </Svg>
      )}
    </View>
  );
}
