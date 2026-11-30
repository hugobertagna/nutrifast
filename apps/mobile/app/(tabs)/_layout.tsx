import { Tabs } from 'expo-router';
import { Text, useWindowDimensions, View } from 'react-native';

import { colors, fonts, WIDE } from '../../src/theme';

/** Text-only tab: the label itself, underlined in highlighter yellow when active. */
function TabLabel({ label, focused, wide }: { label: string; focused: boolean; wide: boolean }) {
  return (
    <View style={{ alignItems: wide ? 'flex-start' : 'center', paddingHorizontal: wide ? 4 : 0 }}>
      <Text
        style={{
          fontFamily: focused ? fonts.display : fonts.figureMedium,
          fontSize: wide ? 22 : 17,
          color: focused ? colors.ink : colors.inkSoft,
        }}
      >
        {label}
      </Text>
      <View
        style={{
          height: 5,
          alignSelf: 'stretch',
          marginTop: 1,
          borderRadius: 2,
          backgroundColor: focused ? colors.mustard : 'transparent',
        }}
      />
    </View>
  );
}

const TABS = [
  { name: 'index', title: 'Rechercher' },
  { name: 'top', title: 'Top' },
  { name: 'enseignes', title: 'Enseignes' },
  { name: 'a-propos', title: 'À propos' },
] as const;

export default function TabsLayout() {
  const { width } = useWindowDimensions();
  const wide = width >= WIDE;
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarPosition: wide ? 'left' : 'bottom',
        tabBarIconStyle: { display: 'none' },
        tabBarActiveBackgroundColor: 'transparent',
        tabBarInactiveBackgroundColor: 'transparent',
        tabBarStyle: wide
          ? { backgroundColor: colors.surface, borderRightColor: colors.ink, borderRightWidth: 3, width: 180, paddingTop: 24 }
          : { backgroundColor: colors.surface, borderTopColor: colors.ink, borderTopWidth: 3, height: 62 },
        tabBarItemStyle: wide ? { justifyContent: 'flex-start', paddingHorizontal: 20, maxHeight: 56 } : undefined,
        sceneStyle: { backgroundColor: colors.bg },
      }}
    >
      {TABS.map((t) => (
        <Tabs.Screen
          key={t.name}
          name={t.name}
          options={{
            title: t.title,
            tabBarLabel: ({ focused }) => <TabLabel label={t.title} focused={focused} wide={wide} />,
          }}
        />
      ))}
    </Tabs>
  );
}
