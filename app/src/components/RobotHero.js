import { View } from 'react-native';
import Svg, { Defs, LinearGradient, Stop, Ellipse, Path, Rect, G, Circle, Text as SvgText } from 'react-native-svg';
import { fuente } from '../lib/tema';

// Disco del robot en perspectiva: bumper frontal, cámara y tres ventanas ToF (del diseño)
export default function RobotHero() {
  return (
    <View style={{ height: 322, alignItems: 'center' }}>
      <View style={{ position: 'absolute', top: 14, width: 320, height: 320, borderRadius: 160, backgroundColor: '#EEE6DA' }} />
      <View style={{ position: 'absolute', top: -6, width: 360, height: 360, borderRadius: 180, borderWidth: 1, borderColor: '#E7DFD3' }} />
      <Svg style={{ position: 'absolute', top: 60 }} width={330} height={260} viewBox="0 0 300 236" accessibilityLabel="Robot SweepSense">
        <Defs>
          <LinearGradient id="sideG" x1="0" y1="0" x2="1" y2="0">
            <Stop offset="0" stopColor="#CBC2B5" />
            <Stop offset="0.45" stopColor="#ECE6DD" />
            <Stop offset="1" stopColor="#C4BBAE" />
          </LinearGradient>
          <LinearGradient id="topG" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor="#FFFFFF" />
            <Stop offset="1" stopColor="#F0ECE5" />
          </LinearGradient>
          <LinearGradient id="bumpG" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor="#34383E" />
            <Stop offset="1" stopColor="#1C1F23" />
          </LinearGradient>
        </Defs>
        <Ellipse cx="150" cy="212" rx="130" ry="18" fill="#5A4E3E" opacity="0.06" />
        <Ellipse cx="150" cy="210" rx="112" ry="12" fill="#5A4E3E" opacity="0.1" />
        <Path d="M15 130 L15 164 A135 48 0 0 0 285 164 L285 130 Z" fill="url(#sideG)" />
        <Path d="M15 141 A135 48 0 0 0 285 141 L285 158 A135 48 0 0 1 15 158 Z" fill="url(#bumpG)" />
        <Path d="M15 141 A135 48 0 0 0 285 141" fill="none" stroke="#0E6B63" strokeWidth="1.6" opacity="0.9" />
        <Rect x="142" y="194.5" width="16" height="6" rx="3" fill="#0A0C0E" />
        <Rect x="144" y="195.6" width="5" height="1.4" rx="0.7" fill="#7FC6BD" opacity="0.8" />
        <G transform="rotate(16.6 63.2 186.3)"><Rect x="55.2" y="183.3" width="16" height="6" rx="3" fill="#0A0C0E" /><Rect x="57.2" y="184.4" width="5" height="1.4" rx="0.7" fill="#7FC6BD" opacity="0.8" /></G>
        <G transform="rotate(-16.6 236.8 186.3)"><Rect x="228.8" y="183.3" width="16" height="6" rx="3" fill="#0A0C0E" /><Rect x="230.8" y="184.4" width="5" height="1.4" rx="0.7" fill="#7FC6BD" opacity="0.8" /></G>
        <Ellipse cx="150" cy="130" rx="135" ry="48" fill="url(#topG)" stroke="#DED6CA" strokeWidth="1" />
        <Ellipse cx="150" cy="128" rx="127" ry="44" fill="none" stroke="#FFFFFF" strokeWidth="1.5" opacity="0.9" />
        <Ellipse cx="150" cy="125" rx="92" ry="31" fill="none" stroke="#E4DDD2" strokeWidth="1.4" />
        <Path d="M70 140 Q150 160 230 140" fill="none" stroke="#E4DDD2" strokeWidth="1" />
        <G transform="translate(150 102) scale(1 0.42)">
          <SvgText x="0" y="0" textAnchor="middle" fontFamily={fuente.titulo} fontSize="12" letterSpacing="3.5" fill="#A39A8C">SWEEPSENSE</SvgText>
        </G>
        <Ellipse cx="150" cy="122" rx="21" ry="7.5" fill="#F3EFE8" stroke="#D8D0C4" strokeWidth="1" />
        <Ellipse cx="150" cy="121" rx="7" ry="2.2" fill="#0E6B63" />
        <Rect x="135" y="158" width="30" height="11" rx="5.5" fill="#1B1E22" />
        <Circle cx="150" cy="163.5" r="3.4" fill="#2C4C55" />
        <Circle cx="151" cy="162.6" r="1.1" fill="#FFFFFF" opacity="0.75" />
        <G fill="#D9D1C5"><Rect x="214" y="104" width="22" height="2" rx="1" /><Rect x="217" y="109" width="22" height="2" rx="1" /><Rect x="220" y="114" width="22" height="2" rx="1" /></G>
      </Svg>
    </View>
  );
}
