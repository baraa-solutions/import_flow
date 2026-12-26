import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/customs_tariff/widgets/screen/customs_tariff_toolbar.dart';

class _TestLocalizationsDelegate extends LocalizationsDelegate<AppLocalizations> {
  final bool isArabic;
  const _TestLocalizationsDelegate({required this.isArabic});

  @override
  bool isSupported(Locale locale) => true;

  @override
  Future<AppLocalizations> load(Locale locale) async =>
      isArabic ? const AppLocalizationsAr() : const AppLocalizationsEn();

  @override
  bool shouldReload(covariant _TestLocalizationsDelegate old) => old.isArabic != isArabic;
}

CustomsTariffModel _makeTariff({
  required int id,
  required String hsCode,
  required DateTime effectiveFrom,
  DateTime? effectiveTo,
  bool isActive = true,
}) {
  return CustomsTariffModel(
    tariffId: id,
    hsCode: hsCode,
    hsDescription: 'Test Tariff $id',
    customsDutyRate: 5.0,
    vatRate: 14.0,
    scheduleTaxRate: 0.0,
    developmentFeeRate: 0.0,
    importFeeRate: 0.0,
    requiresCoo: false,
    requiresInspection: false,
    requiresAcid: true,
    effectiveFrom: effectiveFrom,
    effectiveTo: effectiveTo,
    isActive: isActive,
    createdAt: DateTime(2025, 1, 1),
    updatedAt: DateTime(2025, 1, 1),
  );
}

Widget _wrapToolbar({
  required Locale locale,
  required CustomsTariffValidityFilter filter,
  required ValueChanged<CustomsTariffValidityFilter> onChanged,
}) {
  final isArabic = locale.languageCode == 'ar';
  return ProviderScope(
    child: AppLocalizationsProvider(
      locale: locale,
      child: MaterialApp(
        locale: locale,
        supportedLocales: const [Locale('ar'), Locale('en')],
        localizationsDelegates: [
          _TestLocalizationsDelegate(isArabic: isArabic),
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: Scaffold(
          body: Directionality(
            textDirection: isArabic ? TextDirection.rtl : TextDirection.ltr,
            child: CustomsTariffToolbar(
              density: DisplayDensityMode.comfortable,
              searchController: TextEditingController(),
              showInactive: false,
              validityFilter: filter,
              hasTariffs: true,
              onAddManual: () {},
              onSmartNafeza: () {},
              onDutyCalculator: () {},
              onMoreActionSelected: (_) {},
              onSearchChanged: (_) {},
              onToggleShowInactive: (_) {},
              onValidityFilterChanged: onChanged,
              onRefresh: () {},
              onCopyTsv: () {},
            ),
          ),
        ),
      ),
    ),
  );
}

void main() {
  final today = DateTime(2026, 12, 26);

  group('TASK-TARIFF-001: matchesTariffValidityFilter', () {
    final activeOpenEnded = _makeTariff(
      id: 1,
      hsCode: '8415.10',
      effectiveFrom: DateTime(2025, 1, 1),
    );
    final activeEndsToday = _makeTariff(
      id: 2,
      hsCode: '8415.20',
      effectiveFrom: DateTime(2026, 1, 1),
      effectiveTo: DateTime(2026, 12, 26, 23, 59),
    );
    final activeStartsToday = _makeTariff(
      id: 3,
      hsCode: '8415.30',
      effectiveFrom: DateTime(2026, 12, 26, 18, 0),
    );
    final expiredYesterday = _makeTariff(
      id: 4,
      hsCode: '8415.40',
      effectiveFrom: DateTime(2024, 1, 1),
      effectiveTo: DateTime(2026, 12, 25),
    );
    final futureTariff = _makeTariff(
      id: 5,
      hsCode: '8415.50',
      effectiveFrom: DateTime(2026, 12, 27),
    );
    final inactiveOpenEnded = _makeTariff(
      id: 6,
      hsCode: '8415.60',
      effectiveFrom: DateTime(2025, 1, 1),
      isActive: false,
    );
    final inactiveExpired = _makeTariff(
      id: 7,
      hsCode: '8415.70',
      effectiveFrom: DateTime(2024, 1, 1),
      effectiveTo: DateTime(2025, 12, 31),
      isActive: false,
    );

    final all = [
      activeOpenEnded,
      activeEndsToday,
      activeStartsToday,
      expiredYesterday,
      futureTariff,
      inactiveOpenEnded,
      inactiveExpired,
    ];

    test('all returns every tariff unchanged', () {
      final result = filterTariffsByValidity(
        all,
        CustomsTariffValidityFilter.all,
        asOfDate: today,
      );
      expect(result.map((t) => t.tariffId).toList(), [1, 2, 3, 4, 5, 6, 7]);
    });

    test('active matches effective_from <= today && (effective_to == null || effective_to >= today) and isActive', () {
      final result = filterTariffsByValidity(
        all,
        CustomsTariffValidityFilter.active,
        asOfDate: today,
      );
      expect(result.map((t) => t.tariffId).toList(), [1, 2, 3]);
    });

    test('expired matches effective_to < today using date-only comparison', () {
      final result = filterTariffsByValidity(
        all,
        CustomsTariffValidityFilter.expired,
        asOfDate: today,
      );
      expect(result.map((t) => t.tariffId).toList(), [4, 7]);
    });
  });

  group('TASK-TARIFF-001: CustomsTariffToolbar validity control', () {
    testWidgets('renders Arabic RTL labels and switches selection', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      CustomsTariffValidityFilter? selected;
      await tester.pumpWidget(_wrapToolbar(
        locale: const Locale('ar'),
        filter: CustomsTariffValidityFilter.all,
        onChanged: (v) => selected = v,
      ));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('tariffValidityFilter')), findsOneWidget);
      expect(find.text('الكل'), findsOneWidget);
      expect(find.text('سارية'), findsOneWidget);
      expect(find.text('منتهية'), findsOneWidget);

      await tester.tap(find.text('منتهية'));
      await tester.pump();
      expect(selected, CustomsTariffValidityFilter.expired);
    });

    testWidgets('renders English LTR labels and switches selection', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      CustomsTariffValidityFilter? selected;
      await tester.pumpWidget(_wrapToolbar(
        locale: const Locale('en'),
        filter: CustomsTariffValidityFilter.active,
        onChanged: (v) => selected = v,
      ));
      await tester.pumpAndSettle();

      expect(find.text('All'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.text('Expired'), findsOneWidget);

      await tester.tap(find.text('All'));
      await tester.pump();
      expect(selected, CustomsTariffValidityFilter.all);
    });
  });
}
