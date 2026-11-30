import { Tabs } from 'expo-router';
import { Text } from 'react-native';

import { colors, fonts } from '../../src/theme';

function TabIcon({ glyph, focused }: { glyph: string; focused: boolean }) {
  return <Text style={{ fontSize: 18, opacity: focused ? 1 : 0.55 }}>{glyph}</Text>;
}

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.ink,
        tabBarInactiveTintColor: colors.inkFaint,
        tabBarLabelStyle: { fontFamily: fonts.bodyMedium, fontSize: 12 },
        tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.line },
        sceneStyle: { backgroundColor: colors.bg },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{ title: 'Rechercher', tabBarIcon: ({ focused }) => <TabIcon glyph="🔎" focused={focused} /> }}
      />
      <Tabs.Screen
        name="top"
        options={{ title: 'Top', tabBarIcon: ({ focused }) => <TabIcon glyph="🏆" focused={focused} /> }}
      />
      <Tabs.Screen
        name="enseignes"
        options={{ title: 'Enseignes', tabBarIcon: ({ focused }) => <TabIcon glyph="🏪" focused={focused} /> }}
      />
      <Tabs.Screen
        name="a-propos"
        options={{ title: 'À propos', tabBarIcon: ({ focused }) => <TabIcon glyph="ℹ️" focused={focused} /> }}
      />
    </Tabs>
  );
}
