import { Linking, ScrollView, StyleSheet, Text } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Column, DISCLAIMER } from '../../src/components/ui';
import { colors, fonts, space } from '../../src/theme';

const REPO = 'https://github.com/hugobertagna/nutrifast';

export default function AboutScreen() {
  return (
    <SafeAreaView style={{ flex: 1 }} edges={['top']}>
      <ScrollView contentContainerStyle={{ paddingBottom: space.xxl }}>
        <Column style={styles.body}>
          <Text style={styles.title} accessibilityRole="header">
            À propos
          </Text>
          <Text style={styles.p}>
            NutriFast rassemble les valeurs nutritionnelles publiées par les chaînes de fast-food en France :
            énergie, matières grasses, glucides, sucres, protéines, fibres et sel, par portion et pour 100 g
            quand l'enseigne les donne.
          </Text>
          <Text style={styles.h2}>D'où viennent les chiffres</Text>
          <Text style={styles.p}>
            Chaque fiche indique sa source et la date du relevé. Les valeurs sont reprises telles que
            publiées, puis contrôlées automatiquement (cohérence des calories avec les macronutriments,
            valeurs impossibles). Une ligne incohérente n'est pas affichée.
          </Text>
          <Text style={styles.p}>
            Les teneurs « faible / moyen / élevé » reprennent les seuils du code couleur britannique (Food
            Standards Agency), calculés pour 100 g.
          </Text>
          <Text style={styles.h2}>Avertissement</Text>
          <Text style={styles.p}>{DISCLAIMER}</Text>
          <Text style={styles.p}>
            NutriFast n'est affilié à aucune des enseignes citées. Les noms et images de produits
            appartiennent à leurs propriétaires ; les images sont affichées depuis les sites des enseignes.
          </Text>
          <Text style={styles.h2}>Code source</Text>
          <Text style={styles.link} accessibilityRole="link" onPress={() => Linking.openURL(REPO)}>
            github.com/hugobertagna/nutrifast
          </Text>
        </Column>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  body: { paddingTop: space.xl, gap: space.md, maxWidth: 640 },
  title: { fontFamily: fonts.display, fontSize: 40, color: colors.ink },
  h2: { fontFamily: fonts.bodyBold, fontSize: 18, color: colors.ink, marginTop: space.md },
  p: { fontFamily: fonts.body, fontSize: 16, lineHeight: 24, color: colors.ink },
  link: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.protein, textDecorationLine: 'underline' },
});
