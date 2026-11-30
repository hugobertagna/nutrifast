import { StatusBar } from 'expo-status-bar';
import { StyleSheet, Text, View } from 'react-native';

/**
 * Phase 0 placeholder. Real navigation (Expo Router), search and product screens arrive in
 * phase 3 (see PLAN.md §7 and §10).
 */
export default function App() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>NutriFast</Text>
      <Text style={styles.subtitle}>Valeurs nutritionnelles des fast-foods en France</Text>
      <Text style={styles.disclaimer}>
        Valeurs indicatives, issues des informations publiées par l&apos;enseigne. Se référer à
        l&apos;enseigne pour toute information officielle.
      </Text>
      <StatusBar style="auto" />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
    padding: 24,
    backgroundColor: '#fff',
  },
  title: { fontSize: 32, fontWeight: '700' },
  subtitle: { fontSize: 16, textAlign: 'center' },
  disclaimer: { fontSize: 12, color: '#666', textAlign: 'center', marginTop: 24 },
});
