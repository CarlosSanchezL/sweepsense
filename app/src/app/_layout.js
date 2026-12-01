import { useEffect, useState } from 'react';
import Stack from 'expo-router/stack';
import { StatusBar } from 'expo-status-bar';
import { useFonts, SpaceGrotesk_600SemiBold } from '@expo-google-fonts/space-grotesk';
import { cargarConfig } from '../lib/api';
import { color } from '../lib/tema';

// Raíz: las pestañas y, encima, Ajustes (modal) y Control manual
export default function Layout() {
  const [listo, setListo] = useState(false);
  useEffect(() => { cargarConfig().finally(() => setListo(true)); }, []);
  const [fuentesListas, errorFuentes] = useFonts({ SpaceGrotesk_600SemiBold });
  if (!listo || !(fuentesListas || errorFuentes)) return null;

  return (
    <>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.fondo } }}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="sensores" />
        <Stack.Screen name="ajustes" options={{ presentation: 'modal' }} />
        <Stack.Screen name="control" />
      </Stack>
    </>
  );
}
