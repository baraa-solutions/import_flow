// Wave F1 verification suite:
// - `palette_tokens` (beige light + 3-layer navy dark) exact tokens & WCAG AA
//   mathematical contrast (>= 4.5:1) across every text/surface/severity pair.
// - All 3 DisplayDensityMode levels integrated into AppTheme.buildTheme with
//   strict >= 11.0px font floor.
// - Bundled Cairo & JetBrainsMono fonts (real TrueType headers + OFL licenses)
//   and AppTypography.numericStyle / tabularNumbers.
// - ThemeModeNotifier (Light <-> Dark) & ThemePaletteNotifier
//   (beigePalette <-> classic) toggling + secure-storage persistence.
import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/theme/theme_provider.dart';
import 'package:frontend/core/widgets/system_settings/settings_theme_section.dart';

const double _aa = 4.5;

double _contrastRatio(Color a, Color b) {
  final double la = a.computeLuminance();
  final double lb = b.computeLuminance();
  final double lighter = la > lb ? la : lb;
  final double darker = la > lb ? lb : la;
  return (lighter + 0.05) / (darker + 0.05);
}

String _hex(Color c) =>
    '#${c.toARGB32().toRadixString(16).padLeft(8, '0').toUpperCase()}';

void _expectAA(Color fg, Color bg, String label) {
  final double ratio = _contrastRatio(fg, bg);
  expect(
    ratio,
    greaterThanOrEqualTo(_aa),
    reason:
        '$label: ${_hex(fg)} on ${_hex(bg)} = ${ratio.toStringAsFixed(2)}:1 (< 4.5:1)',
  );
}

List<TextStyle?> _allTextStyles(TextTheme t) => [
      t.displayLarge,
      t.displayMedium,
      t.displaySmall,
      t.headlineLarge,
      t.headlineMedium,
      t.headlineSmall,
      t.titleLarge,
      t.titleMedium,
      t.titleSmall,
      t.bodyLarge,
      t.bodyMedium,
      t.bodySmall,
      t.labelLarge,
      t.labelMedium,
      t.labelSmall,
    ];

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('palette_tokens Light WCAG AA contrast', () {
    const Map<String, Color> lightSurfaces = {
      'cardBg (#FFFFFF)': PaletteTokens.lightCardBg,
      'surfaceSub (#F3EFE6)': PaletteTokens.lightSurfaceSub,
      'frameBg (#EAE6DC)': PaletteTokens.lightFrameBg,
    };

    test('exact owner-approved light hex values & crisp 2px radius', () {
      final s = AppSemanticColors.beigeLight();
      expect(s.navBg, const Color(0xFF1E293B));
      expect(s.brand, const Color(0xFF0A192F));
      expect(s.accent, const Color(0xFF0B68A6));
      expect(s.cardBg, const Color(0xFFFFFFFF));
      expect(s.surfaceSub, const Color(0xFFF3EFE6));
      expect(s.frameBg, const Color(0xFFEAE6DC));
      expect(s.tableHeaderBg, const Color(0xFFF3EFE6));
      expect(s.tableHeaderFg, const Color(0xFF1E293B));
      expect(s.textPrimary, const Color(0xFF0F172A));
      expect(s.textMuted, const Color(0xFF526071));
      expect(s.border, const Color(0xFFCBD5E1));
      expect(s.successBg, const Color(0xFFECFDF5));
      expect(s.successFg, const Color(0xFF047857));
      expect(s.successBorder, const Color(0xFFA7F3D0));
      expect(s.warningBg, const Color(0xFFFFFBEB));
      expect(s.warningFg, const Color(0xFF92400E));
      expect(s.warningBorder, const Color(0xFFFDE68A));
      expect(s.dangerBg, const Color(0xFFFEF2F2));
      expect(s.dangerFg, const Color(0xFFB91C1C));
      expect(s.dangerBorder, const Color(0xFFFECACA));
      expect(s.radius, 2.0);
      expect(s.radiusSm, 2.0);
      expect(s.radiusMd, 2.0);
      expect(s.radiusLg, 2.0);
    });

    test('guard confirms rejected legacy pairs truly fail AA on beige', () {
      expect(
        _contrastRatio(const Color(0xFFB45309), PaletteTokens.lightSurfaceSub),
        lessThan(_aa),
      );
      expect(
        _contrastRatio(const Color(0xFF64748B), PaletteTokens.lightSurfaceSub),
        lessThan(_aa),
      );
      expect(
        _contrastRatio(const Color(0xFF64748B), PaletteTokens.lightFrameBg),
        lessThan(_aa),
      );
    });

    for (final entry in lightSurfaces.entries) {
      test('text & accent pairs on ${entry.key}', () {
        _expectAA(PaletteTokens.lightTextPrimary, entry.value, 'textPrimary');
        _expectAA(PaletteTokens.lightTableHeaderFg, entry.value, 'tableHeaderFg');
        _expectAA(PaletteTokens.lightTextMuted, entry.value, 'textMuted (#526071)');
        _expectAA(PaletteTokens.lightAccent, entry.value, 'accent (#0B68A6)');
        _expectAA(PaletteTokens.lightWarningFg, entry.value, 'warningFg (#92400E)');
        _expectAA(PaletteTokens.lightDangerFg, entry.value, 'dangerFg (#B91C1C)');
      });
    }

    test('severity foregrounds on their own tints & card/beige surfaces', () {
      _expectAA(PaletteTokens.lightSuccessFg, PaletteTokens.lightSuccessBg, 'success fg/bg');
      _expectAA(PaletteTokens.lightSuccessFg, PaletteTokens.lightCardBg, 'success fg/card');
      _expectAA(PaletteTokens.lightSuccessFg, PaletteTokens.lightSurfaceSub, 'success fg/beige');
      _expectAA(PaletteTokens.lightWarningFg, PaletteTokens.lightWarningBg, 'warning fg/bg');
      _expectAA(PaletteTokens.lightDangerFg, PaletteTokens.lightDangerBg, 'danger fg/bg');
      _expectAA(PaletteTokens.lightInfoFg, PaletteTokens.lightInfoBg, 'info fg/bg');
    });

    test('white text on light nav, brand, and solid fills', () {
      _expectAA(Colors.white, PaletteTokens.lightNavBg, 'white on navBg');
      _expectAA(Colors.white, PaletteTokens.lightBrand, 'white on brand');
      _expectAA(Colors.white, PaletteTokens.lightAccent, 'white on accent fill');
      _expectAA(Colors.white, PaletteTokens.lightSuccessFg, 'white on success fill');
      _expectAA(Colors.white, PaletteTokens.lightWarningFg, 'white on warning fill');
      _expectAA(Colors.white, PaletteTokens.lightDangerFg, 'white on danger fill');
    });
  });

  group('palette_tokens Dark (3-Layer Navy) WCAG AA contrast', () {
    const Map<String, Color> darkLayers = {
      'layer1 (#0A192F)': PaletteTokens.darkFrameBg,
      'layer2 (#13233A)': PaletteTokens.darkCardBg,
      'layer3 (#1A2F4C)': PaletteTokens.darkSurfaceSub,
    };

    test('exact owner-approved 3-layer dark hex values & crisp 2px radius', () {
      final s = AppSemanticColors.beigeDark();
      expect(s.frameBg, const Color(0xFF0A192F));
      expect(s.navBg, const Color(0xFF0A192F));
      expect(s.tableHeaderBg, const Color(0xFF0A192F));
      expect(s.cardBg, const Color(0xFF13233A));
      expect(s.surfaceSub, const Color(0xFF1A2F4C));
      expect(s.border, const Color(0xFF1F3554));
      expect(s.textPrimary, const Color(0xFFF8FAFC));
      expect(s.textMuted, const Color(0xFF8DA2BA));
      expect(s.accentText, const Color(0xFF38BDF8));
      expect(s.buttonFill, const Color(0xFF0B68A6));
      expect(s.successBg, const Color(0xFF0B2E24));
      expect(s.successFg, const Color(0xFF34D399));
      expect(s.successBorder, const Color(0xFF065F46));
      expect(s.warningBg, const Color(0xFF332409));
      expect(s.warningFg, const Color(0xFFFBBF24));
      expect(s.warningBorder, const Color(0xFF92400E));
      expect(s.dangerBg, const Color(0xFF361414));
      expect(s.dangerFg, const Color(0xFFF87171));
      expect(s.dangerBorder, const Color(0xFF991B1B));
      expect(s.radius, 2.0);
    });

    test('guard confirms rejected #64748B fails AA on all 3 dark layers', () {
      for (final entry in darkLayers.entries) {
        expect(
          _contrastRatio(const Color(0xFF64748B), entry.value),
          lessThan(_aa),
          reason: '#64748B should fail AA on ${entry.key}',
        );
      }
    });

    for (final entry in darkLayers.entries) {
      test('text & accent pairs on ${entry.key}', () {
        _expectAA(PaletteTokens.darkTextPrimary, entry.value, 'textPrimary');
        _expectAA(PaletteTokens.darkTextMuted, entry.value, 'textMuted (#8DA2BA)');
        _expectAA(PaletteTokens.darkAccentText, entry.value, 'accent (#38BDF8)');
        _expectAA(PaletteTokens.darkSuccessFg, entry.value, 'successFg');
        _expectAA(PaletteTokens.darkWarningFg, entry.value, 'warningFg');
        _expectAA(PaletteTokens.darkDangerFg, entry.value, 'dangerFg');
      });
    }

    test('dark severity foregrounds on their own tints & white on buttonFill', () {
      _expectAA(PaletteTokens.darkSuccessFg, PaletteTokens.darkSuccessBg, 'dark success fg/bg');
      _expectAA(PaletteTokens.darkWarningFg, PaletteTokens.darkWarningBg, 'dark warning fg/bg');
      _expectAA(PaletteTokens.darkDangerFg, PaletteTokens.darkDangerBg, 'dark danger fg/bg');
      _expectAA(PaletteTokens.darkInfoFg, PaletteTokens.darkInfoBg, 'dark info fg/bg');
      _expectAA(Colors.white, PaletteTokens.darkButtonFill, 'white on dark buttonFill');
    });
  });

  group('Built ThemeData WCAG AA (buttons, inputs, tabs) for beigePalette', () {
    for (final brightness in [Brightness.light, Brightness.dark]) {
      final isDark = brightness == Brightness.dark;
      final theme = AppTheme.buildTheme(brightness, palette: ThemePalette.beigePalette);
      final surfaces = isDark
          ? {
              'layer1': PaletteTokens.darkFrameBg,
              'layer2': PaletteTokens.darkCardBg,
              'layer3': PaletteTokens.darkSurfaceSub,
            }
          : {
              'cardBg': PaletteTokens.lightCardBg,
              'surfaceSub': PaletteTokens.lightSurfaceSub,
              'frameBg': PaletteTokens.lightFrameBg,
            };

      test('buttons, inputs, and tabs pass AA (${brightness.name})', () {
        final elevated = theme.elevatedButtonTheme.style!;
        final filled = theme.filledButtonTheme.style!;
        _expectAA(
          elevated.foregroundColor!.resolve({})!,
          elevated.backgroundColor!.resolve({})!,
          'ElevatedButton',
        );
        _expectAA(
          filled.foregroundColor!.resolve({})!,
          filled.backgroundColor!.resolve({})!,
          'FilledButton',
        );

        final textFg = theme.textButtonTheme.style!.foregroundColor!.resolve({})!;
        final outlinedFg = theme.outlinedButtonTheme.style!.foregroundColor!.resolve({})!;
        final inputFill = theme.inputDecorationTheme.fillColor!;
        _expectAA(theme.inputDecorationTheme.labelStyle!.color!, inputFill, 'labelStyle');
        _expectAA(theme.inputDecorationTheme.floatingLabelStyle!.color!, inputFill, 'floatingLabelStyle');
        _expectAA(theme.inputDecorationTheme.helperStyle!.color!, inputFill, 'helperStyle');
        _expectAA(theme.inputDecorationTheme.errorStyle!.color!, inputFill, 'errorStyle');

        for (final s in surfaces.entries) {
          _expectAA(textFg, s.value, 'TextButton on ${s.key}');
          _expectAA(outlinedFg, s.value, 'OutlinedButton on ${s.key}');
          _expectAA(theme.tabBarTheme.labelColor!, s.value, 'Tab label on ${s.key}');
          _expectAA(theme.tabBarTheme.unselectedLabelColor!, s.value, 'Tab unselected on ${s.key}');
        }
      });

      test('ThemeExtension<AppSemanticColors> is attached (${brightness.name})', () {
        final ext = theme.extension<AppSemanticColors>();
        expect(ext, isNotNull);
        expect(ext!.palette, ThemePalette.beigePalette);
        expect(ext.brightness, brightness);
      });
    }
  });

  group('3 DisplayDensityMode levels & >= 11px strict floor', () {
    test('all 3 densities produce distinct heights, padding, and font sizes', () {
      final comfortable = AppTheme.buildTheme(
        Brightness.light,
        palette: ThemePalette.beigePalette,
        density: DisplayDensityMode.comfortable,
      );
      final compact = AppTheme.buildTheme(
        Brightness.light,
        palette: ThemePalette.beigePalette,
        density: DisplayDensityMode.compact,
      );
      final ultra = AppTheme.buildTheme(
        Brightness.light,
        palette: ThemePalette.beigePalette,
        density: DisplayDensityMode.ultraCompact,
      );

      // Distinct DataTable row & heading heights.
      expect(comfortable.dataTableTheme.dataRowMaxHeight, greaterThan(compact.dataTableTheme.dataRowMaxHeight!));
      expect(compact.dataTableTheme.dataRowMaxHeight, greaterThan(ultra.dataTableTheme.dataRowMaxHeight!));
      expect(comfortable.dataTableTheme.headingRowHeight, greaterThan(compact.dataTableTheme.headingRowHeight!));
      expect(compact.dataTableTheme.headingRowHeight, greaterThan(ultra.dataTableTheme.headingRowHeight!));

      // Distinct visual densities.
      expect(comfortable.visualDensity, isNot(equals(compact.visualDensity)));
      expect(compact.visualDensity, isNot(equals(ultra.visualDensity)));

      // Distinct bodyMedium sizes.
      expect(comfortable.textTheme.bodyMedium!.fontSize, greaterThan(compact.textTheme.bodyMedium!.fontSize!));
      expect(compact.textTheme.bodyMedium!.fontSize, greaterThan(ultra.textTheme.bodyMedium!.fontSize!));

      // Distinct semantic extension metrics.
      expect(comfortable.extension<AppSemanticColors>()!.rowHeight, 56.0);
      expect(compact.extension<AppSemanticColors>()!.rowHeight, 48.0);
      expect(ultra.extension<AppSemanticColors>()!.rowHeight, 40.0);
    });

    for (final brightness in [Brightness.light, Brightness.dark]) {
      for (final density in DisplayDensityMode.values) {
        test('every TextTheme style >= 11.0px (${brightness.name}, ${density.name})', () {
          final theme = AppTheme.buildTheme(
            brightness,
            palette: ThemePalette.beigePalette,
            density: density,
          );
          for (final style in _allTextStyles(theme.textTheme)) {
            expect(style, isNotNull);
            expect(
              style!.fontSize,
              greaterThanOrEqualTo(11.0),
              reason: '${brightness.name}/${density.name} fontSize ${style.fontSize} < 11.0',
            );
            expect(style.letterSpacing, 0);
            expect(style.fontFamily, AppTypography.uiFontFamily);
          }
          expect(theme.dataTableTheme.headingTextStyle!.fontSize, greaterThanOrEqualTo(11.0));
          expect(theme.dataTableTheme.dataTextStyle!.fontSize, greaterThanOrEqualTo(11.0));
          expect(theme.inputDecorationTheme.helperStyle!.fontSize, greaterThanOrEqualTo(11.0));
          expect(theme.inputDecorationTheme.errorStyle!.fontSize, greaterThanOrEqualTo(11.0));
        });
      }
    }
  });

  group('Cairo & JetBrainsMono font configuration & bundled assets', () {
    test('ThemeData uses Cairo and AppTypography.numericStyle uses JetBrainsMono + tnum', () {
      final light = AppTheme.beigeLightTheme;
      final dark = AppTheme.beigeDarkTheme;
      expect(light.textTheme.bodyMedium!.fontFamily, 'Cairo');
      expect(dark.textTheme.bodyMedium!.fontFamily, 'Cairo');
      expect(light.textTheme.titleLarge!.fontFamily, 'Cairo');
      expect(light.appBarTheme.titleTextStyle!.fontFamily, 'Cairo');

      final numStyle = AppTypography.numericStyle(fontSize: 13);
      expect(numStyle.fontFamily, 'JetBrainsMono');
      expect(numStyle.fontFeatures, contains(const FontFeature.tabularFigures()));

      final clamped = AppTypography.numericStyle(fontSize: 9);
      expect(clamped.fontSize, 11.0);

      final converted = AppTypography.tabularNumbers(const TextStyle(fontSize: 14));
      expect(converted.fontFamily, 'JetBrainsMono');
      expect(converted.fontFeatures, contains(const FontFeature.tabularFigures()));
    });

    test('bundled TTF files exist with valid TrueType headers and OFL licenses', () {
      const files = [
        'assets/fonts/cairo/Cairo-Regular.ttf',
        'assets/fonts/cairo/Cairo-SemiBold.ttf',
        'assets/fonts/cairo/Cairo-Bold.ttf',
        'assets/fonts/cairo/Cairo-ExtraBold.ttf',
        'assets/fonts/jetbrains_mono/JetBrainsMono-Regular.ttf',
        'assets/fonts/jetbrains_mono/JetBrainsMono-SemiBold.ttf',
      ];
      for (final path in files) {
        final f = File(path);
        expect(f.existsSync(), isTrue, reason: 'Missing font file: $path');
        final bytes = f.readAsBytesSync();
        expect(bytes.length, greaterThan(50000), reason: 'Unexpectedly small font: $path');
        // TrueType sfnt version header: 0x00 0x01 0x00 0x00.
        expect(bytes.sublist(0, 4), equals([0x00, 0x01, 0x00, 0x00]),
            reason: 'Invalid TTF header in $path');
      }

      for (final lic in [
        'assets/fonts/cairo/OFL.txt',
        'assets/fonts/jetbrains_mono/OFL.txt',
      ]) {
        final f = File(lic);
        expect(f.existsSync(), isTrue, reason: 'Missing OFL license: $lic');
        expect(f.readAsStringSync(), contains('SIL OPEN FONT LICENSE'));
      }
    });
  });

  group('Theme mode & palette toggle + persistence', () {
    const channel = MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
    final Map<String, String> fakeStorage = {};

    setUp(() {
      fakeStorage.clear();
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (MethodCall call) async {
        final args = (call.arguments as Map?)?.cast<String, dynamic>() ?? {};
        final key = args['key'] as String?;
        switch (call.method) {
          case 'read':
            return key != null ? fakeStorage[key] : null;
          case 'write':
            if (key != null && args['value'] != null) {
              fakeStorage[key] = args['value'] as String;
            }
            return null;
          case 'delete':
            if (key != null) fakeStorage.remove(key);
            return null;
          default:
            return null;
        }
      });
    });

    tearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null);
    });

    test('ThemeModeNotifier toggles Light <-> Dark and persists to storage', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final notifier = container.read(themeModeProvider.notifier);
      expect(container.read(themeModeProvider), ThemeMode.light);

      await notifier.toggleTheme();
      expect(container.read(themeModeProvider), ThemeMode.dark);
      expect(fakeStorage['importflow_theme_mode'], 'dark');

      await notifier.toggleTheme();
      expect(container.read(themeModeProvider), ThemeMode.light);
      expect(fakeStorage['importflow_theme_mode'], 'light');

      // Simulate restart: new notifier loads persisted 'dark'.
      fakeStorage['importflow_theme_mode'] = 'dark';
      final reloaded = ThemeModeNotifier();
      await Future<void>.delayed(Duration.zero);
      expect(reloaded.state, ThemeMode.dark);
      reloaded.dispose();
    });

    test('ThemePaletteNotifier defaults to beigePalette, toggles, and persists', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final notifier = container.read(themePaletteProvider.notifier);
      expect(container.read(themePaletteProvider), ThemePalette.beigePalette);
      expect(notifier.isBeigePalette, isTrue);

      await notifier.togglePalette();
      expect(container.read(themePaletteProvider), ThemePalette.classic);
      expect(fakeStorage['importflow_theme_palette'], 'classic');

      // Simulate restart: new notifier restores persisted 'classic'.
      final reloaded = ThemePaletteNotifier();
      await Future<void>.delayed(Duration.zero);
      expect(reloaded.state, ThemePalette.classic);
      reloaded.dispose();

      await notifier.setPalette(ThemePalette.beigePalette);
      expect(container.read(themePaletteProvider), ThemePalette.beigePalette);
      expect(fakeStorage['importflow_theme_palette'], 'beigePalette');
    });

    testWidgets('context.semanticColors resolves beigePalette in MaterialApp', (tester) async {
      late AppSemanticColors lightExt;
      late AppSemanticColors darkExt;

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.beigeLightTheme,
          darkTheme: AppTheme.beigeDarkTheme,
          themeMode: ThemeMode.light,
          home: Builder(builder: (context) {
            lightExt = context.semanticColors;
            return const SizedBox.shrink();
          }),
        ),
      );
      expect(lightExt.frameBg, PaletteTokens.lightFrameBg);
      expect(lightExt.warningFg, PaletteTokens.lightWarningFg);

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.beigeLightTheme,
          darkTheme: AppTheme.beigeDarkTheme,
          themeMode: ThemeMode.dark,
          home: Builder(builder: (context) {
            darkExt = context.semanticColors;
            return const SizedBox.shrink();
          }),
        ),
      );
      await tester.pumpAndSettle();
      expect(darkExt.frameBg, PaletteTokens.darkFrameBg);
      expect(darkExt.cardBg, PaletteTokens.darkCardBg);
      expect(darkExt.surfaceSub, PaletteTokens.darkSurfaceSub);
      expect(darkExt.textMuted, PaletteTokens.darkTextMuted);
    });

    testWidgets('context.semanticColors fallback returns beigeLight / beigeDark', (tester) async {
      late AppSemanticColors lightFallback;
      late AppSemanticColors darkFallback;

      await tester.pumpWidget(
        MaterialApp(
          theme: ThemeData.light(),
          darkTheme: ThemeData.dark(),
          themeMode: ThemeMode.light,
          home: Builder(builder: (context) {
            lightFallback = context.semanticColors;
            return const SizedBox.shrink();
          }),
        ),
      );
      expect(lightFallback.palette, ThemePalette.beigePalette);
      expect(lightFallback.frameBg, PaletteTokens.lightFrameBg);
      expect(lightFallback.cardBg, PaletteTokens.lightCardBg);

      await tester.pumpWidget(
        MaterialApp(
          theme: ThemeData.light(),
          darkTheme: ThemeData.dark(),
          themeMode: ThemeMode.dark,
          home: Builder(builder: (context) {
            darkFallback = context.semanticColors;
            return const SizedBox.shrink();
          }),
        ),
      );
      await tester.pumpAndSettle();
      expect(darkFallback.palette, ThemePalette.beigePalette);
      expect(darkFallback.frameBg, PaletteTokens.darkFrameBg);
      expect(darkFallback.surfaceSub, PaletteTokens.darkSurfaceSub);
    });

    test('AppSemanticColors copyWith and lerp behave accurately', () {
      final light = AppSemanticColors.beigeLight();
      final dark = AppSemanticColors.beigeDark();

      final copied = light.copyWith(
        accent: const Color(0xFF123456),
        rowHeight: 44.0,
      );
      expect(copied.accent, const Color(0xFF123456));
      expect(copied.rowHeight, 44.0);
      expect(copied.frameBg, light.frameBg);

      expect(identical(light.lerp(null, 0.5), light), isTrue);

      final start = light.lerp(dark, 0.0);
      final mid = light.lerp(dark, 0.5);
      final end = light.lerp(dark, 1.0);
      expect(start.frameBg, light.frameBg);
      expect(start.brightness, Brightness.light);
      expect(mid.frameBg, Color.lerp(light.frameBg, dark.frameBg, 0.5));
      expect(end.frameBg, dark.frameBg);
      expect(end.brightness, Brightness.dark);
    });

    test('beigeDarkTheme tooltip and snackBar use Layer 3 surface, border, and pass AA', () {
      final dark = AppTheme.beigeDarkTheme;
      final tooltipDeco = dark.tooltipTheme.decoration! as BoxDecoration;
      expect(tooltipDeco.color, PaletteTokens.darkSurfaceSub);
      expect(tooltipDeco.border, equals(Border.all(color: PaletteTokens.darkBorder)));
      _expectAA(dark.tooltipTheme.textStyle!.color!, tooltipDeco.color!, 'dark tooltip text');

      final snackBg = dark.snackBarTheme.backgroundColor!;
      final snackShape = dark.snackBarTheme.shape! as RoundedRectangleBorder;
      expect(snackBg, PaletteTokens.darkSurfaceSub);
      expect(snackShape.side, equals(const BorderSide(color: PaletteTokens.darkBorder)));
      _expectAA(dark.snackBarTheme.contentTextStyle!.color!, snackBg, 'dark snackBar text');
      _expectAA(dark.snackBarTheme.actionTextColor!, snackBg, 'dark snackBar action');
    });

    test('ThemePaletteNotifier delayed read cannot overwrite explicit setPalette()', () async {
      final readCompleter = Completer<String?>();
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (MethodCall call) async {
        if (call.method == 'read') return readCompleter.future;
        return null;
      });

      final notifier = ThemePaletteNotifier();
      await notifier.setPalette(ThemePalette.beigePalette);
      readCompleter.complete(ThemePalette.classic.name);
      await Future<void>.delayed(Duration.zero);

      expect(notifier.state, ThemePalette.beigePalette);
      notifier.dispose();
    });
  });

  group('SettingsThemeSection l10n & no internal token leak', () {
    test('Arabic palette strings are pure Arabic with 0 Latin characters', () {
      const ar = AppLocalizationsAr();
      final latinRegex = RegExp(r'[a-zA-Z]');
      final strings = [
        ar.settingsColorPaletteLabel,
        ar.settingsPaletteBeigeTitle,
        ar.settingsPaletteBeigeBadge,
        ar.settingsPaletteBeigeSubtitle,
        ar.settingsPaletteClassicTitle,
        ar.settingsPaletteClassicBadge,
        ar.settingsPaletteClassicSubtitle,
        ar.settingsPaletteBadgePrimary,
        ar.settingsPaletteBadgeBrand,
        ar.settingsPaletteBadgeSuccess,
        ar.settingsPaletteBadgeWarning,
        ar.settingsPaletteBadgeDanger,
      ];
      for (final s in strings) {
        expect(s.isNotEmpty, isTrue);
        expect(s.contains('palette_tokens'), isFalse);
        expect(latinRegex.hasMatch(s), isFalse, reason: 'Unexpected Latin in AR string: $s');
      }
    });

    for (final locale in [const Locale('ar'), const Locale('en')]) {
      testWidgets('renders localized palette cards and tooltips (${locale.languageCode})', (tester) async {
        final isAr = locale.languageCode == 'ar';
        final expected = isAr ? const AppLocalizationsAr() : const AppLocalizationsEn() as AppLocalizations;

        await tester.pumpWidget(
          ProviderScope(
            child: AppLocalizationsProvider(
              locale: locale,
              child: MaterialApp(
                locale: locale,
                theme: AppTheme.beigeLightTheme,
                home: Scaffold(
                  body: Consumer(
                    builder: (context, ref, _) => SettingsThemeSection(
                      isDark: false,
                      isArabic: isAr,
                      currentThemeMode: ThemeMode.light,
                      cardBg: PaletteTokens.lightCardBg,
                      borderColor: PaletteTokens.lightBorder,
                      ref: ref,
                    ),
                  ),
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();

        expect(find.textContaining('palette_tokens'), findsNothing);
        expect(find.text(expected.settingsColorPaletteLabel), findsOneWidget);
        expect(find.text(expected.settingsPaletteBeigeTitle), findsOneWidget);
        expect(find.text(expected.settingsPaletteBeigeBadge), findsOneWidget);
        expect(find.text(expected.settingsPaletteBeigeSubtitle), findsOneWidget);
        expect(find.text(expected.settingsPaletteClassicTitle), findsOneWidget);
        expect(find.text(expected.settingsPaletteClassicBadge), findsOneWidget);
        expect(find.text(expected.settingsPaletteClassicSubtitle), findsOneWidget);

        final tooltips = tester
            .widgetList<Tooltip>(find.byType(Tooltip))
            .map((t) => t.message)
            .toList();
        expect(
          tooltips,
          containsAll([
            expected.settingsPaletteBadgePrimary,
            expected.settingsPaletteBadgeBrand,
            expected.settingsPaletteBadgeSuccess,
            expected.settingsPaletteBadgeWarning,
            expected.settingsPaletteBadgeDanger,
          ]),
        );
      });
    }
  });
}
