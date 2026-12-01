import { Tabs } from 'expo-router/js-tabs';
import { Ionicons } from '@expo/vector-icons';
import { color } from '../../lib/tema';

const icono = (normal, activo) => ({ color: c, size, focused }) => (
  <Ionicons name={focused ? activo : normal} size={size} color={c} />
);

// Las 5 pestañas de abajo: barra blanca con línea superior, activo en verde azulado
export default function LayoutPestanas() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: color.primario,
        tabBarInactiveTintColor: color.suave,
        tabBarLabelStyle: { fontSize: 11, fontWeight: '600' },
        tabBarStyle: { backgroundColor: '#fff', borderTopColor: color.borde, borderTopWidth: 1 },
        sceneStyle: { backgroundColor: color.fondo },
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Inicio', tabBarIcon: icono('home-outline', 'home') }} />
      <Tabs.Screen name="mapa" options={{ title: 'Mapa', tabBarIcon: icono('map-outline', 'map') }} />
      <Tabs.Screen name="camara" options={{ title: 'Cámara', tabBarIcon: icono('videocam-outline', 'videocam') }} />
      <Tabs.Screen name="tareas" options={{ title: 'Tareas', tabBarIcon: icono('list-outline', 'list') }} />
      <Tabs.Screen name="historial" options={{ title: 'Historial', tabBarIcon: icono('time-outline', 'time') }} />
    </Tabs>
  );
}
