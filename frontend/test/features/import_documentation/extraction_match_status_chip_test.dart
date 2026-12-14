import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/import_documentation/widgets/extraction_match_status_chip.dart';

void main() {
  Future<Container> pumpChip(
    WidgetTester tester,
    String status,
    Object? severity, {
    Locale locale = const Locale('ar'),
  }) async {
    await tester.pumpWidget(
      AppLocalizationsProvider(
        locale: locale,
        child: MaterialApp(
          locale: locale,
          supportedLocales: const [Locale('ar'), Locale('en')],
          localizationsDelegates: const [
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: Scaffold(
            body: ExtractionMatchStatusChip(matchStatus: status, severity: severity),
          ),
        ),
      ),
    );
    return tester.widget<Container>(
      find.descendant(
        of: find.byType(ExtractionMatchStatusChip),
        matching: find.byType(Container),
      ),
    );
  }

  Color? chipBg(Container container) => (container.decoration as BoxDecoration?)?.color;

  group('ExtractionMatchStatusChip', () {
    testWidgets('EXTRACTION_FAILED shows missing label with charcoal when non-blocking and crimson when BLOCKING', (tester) async {
      final nonBlocking = await pumpChip(tester, 'EXTRACTION_FAILED', null);
      expect(find.text('ناقص'), findsOneWidget);
      expect(chipBg(nonBlocking), AppTheme.charcoal);

      final blocking = await pumpChip(tester, 'EXTRACTION_FAILED', 'BLOCKING');
      expect(find.text('ناقص'), findsOneWidget);
      expect(chipBg(blocking), AppTheme.crimson);
    });

    testWidgets('labels follow the active locale', (tester) async {
      await pumpChip(tester, 'EXTRACTION_FAILED', null, locale: const Locale('en'));
      expect(find.text('Not extracted'), findsOneWidget);
      await pumpChip(tester, 'MISSING', null, locale: const Locale('en'));
      expect(find.text('Missing'), findsOneWidget);
      await pumpChip(tester, 'MATCH', null, locale: const Locale('en'));
      expect(find.text('Matched'), findsOneWidget);
      await pumpChip(tester, 'MISMATCH', 'BLOCKING', locale: const Locale('en'));
      expect(find.text('Different (Material - Blocked)'), findsOneWidget);
      await pumpChip(tester, 'MISMATCH', 'WARNING', locale: const Locale('en'));
      expect(find.text('Different (Minor)'), findsOneWidget);
    });

    testWidgets('MATCH shows localized matched label and emerald colour when no severity', (tester) async {
      final chip = await pumpChip(tester, 'MATCH', null);
      expect(find.text('مطابق'), findsOneWidget);
      expect(chipBg(chip), AppTheme.emerald);
      expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
    });

    testWidgets('BLOCKING mismatch shows material-blocked label and crimson colour', (tester) async {
      final chip = await pumpChip(tester, 'MISMATCH', 'BLOCKING');
      expect(find.text('مختلف (جوهري - يمنع الاعتماد)'), findsOneWidget);
      expect(chipBg(chip), AppTheme.crimson);
      expect(find.byIcon(Icons.block), findsOneWidget);
    });

    testWidgets('WARNING severity shows minor difference label and orange colour', (tester) async {
      final chip = await pumpChip(tester, 'MISMATCH', 'WARNING');
      expect(find.text('مختلف (غير جوهري)'), findsOneWidget);
      expect(chipBg(chip), AppTheme.orange);
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
    });

    testWidgets('MATCH with BLOCKING severity stays emerald (MATCH status takes precedence)', (tester) async {
      final chip = await pumpChip(tester, 'MATCH', 'BLOCKING');
      expect(find.text('مطابق'), findsOneWidget);
      expect(chipBg(chip), AppTheme.emerald);
    });

    testWidgets('non-string severity on unknown status falls back to orange minor difference', (tester) async {
      final chip = await pumpChip(tester, '', 42);
      expect(find.text('مختلف (غير جوهري)'), findsOneWidget);
      expect(chipBg(chip), AppTheme.orange);
    });

    testWidgets('label style is 11px white', (tester) async {
      await pumpChip(tester, 'MATCH', null);
      final text = tester.widget<Text>(find.text('مطابق'));
      expect(text.style?.fontSize, 11);
      expect(text.style?.color, AppTheme.white);
    });
  });
}
