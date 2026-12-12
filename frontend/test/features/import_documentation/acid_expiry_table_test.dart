import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/widgets/acid_expiry_metric_cards.dart';
import 'package:frontend/features/import_documentation/widgets/acid_expiry_table.dart';

AcidTrackerItemModel _item({
  required String acidNumber,
  required int daysRemaining,
  required String status,
  required bool isCustomsReleased,
}) {
  return AcidTrackerItemModel(
    importFileId: 1,
    importFileCode: 'IMP-2026-900',
    acidNumber: acidNumber,
    importerName: 'Delta Importer',
    supplierName: 'Shanghai Supplier',
    acidExpiryDate: '2027-02-01',
    daysRemaining: daysRemaining,
    validityPercentage: isCustomsReleased ? 100.0 : 50.0,
    isCustomsReleased: isCustomsReleased,
    status: status,
    statusLabelAr: isCustomsReleased ? 'صُرفت من الجمرك (معفى من التنبيه)' : 'ساري وصالح',
    alertRequired: false,
  );
}

Widget _wrap(Widget child, {Locale locale = const Locale('ar')}) {
  return MaterialApp(
    locale: locale,
    home: AppLocalizationsProvider(
      locale: locale,
      child: Directionality(
        textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
        child: Scaffold(
          body: LayoutBuilder(
            builder: (context, constraints) => SingleChildScrollView(child: child),
          ),
        ),
      ),
    ),
  );
}

void main() {
  group('G-23 AcidExpiryTable customs released status', () {
    testWidgets('renders customs released badge instead of valid or expired in Arabic', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final releasedWithDaysLeft = _item(
        acidNumber: '1111222233334444555',
        daysRemaining: 60,
        status: 'Customs Released',
        isCustomsReleased: true,
      );
      final releasedFlagOnly = _item(
        acidNumber: '2222333344445555666',
        daysRemaining: -5,
        status: 'Expired',
        isCustomsReleased: true,
      );
      final activeValid = _item(
        acidNumber: '3333444455556666777',
        daysRemaining: 45,
        status: 'Valid',
        isCustomsReleased: false,
      );

      await tester.pumpWidget(
        _wrap(
          AcidExpiryTable(
            filtered: [releasedWithDaysLeft, releasedFlagOnly, activeValid],
            importFiles: const [],
            constraints: const BoxConstraints(maxWidth: 1200),
            isMobile: false,
            isDark: false,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Two customs-released rows show the released badge (contains 'صُرفت من الجمرك'),
      // while only the non-released row shows 'ساري وصالح'.
      expect(find.text('صُرفت من الجمرك (معفى من التنبيهات)'), findsNWidgets(2));
      expect(find.text('ساري وصالح'), findsOneWidget);
      expect(find.text('منتهي الصلاحية'), findsNothing);
    });

    testWidgets('renders Customs Released badge in English locale', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final releasedItem = _item(
        acidNumber: '4444555566667777888',
        daysRemaining: 75,
        status: 'Customs Released',
        isCustomsReleased: true,
      );

      await tester.pumpWidget(
        _wrap(
          AcidExpiryTable(
            filtered: [releasedItem],
            importFiles: const [],
            constraints: const BoxConstraints(maxWidth: 1200),
            isMobile: false,
            isDark: false,
          ),
          locale: const Locale('en'),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Customs Released (Alerts Exempt)'), findsOneWidget);
      expect(find.text('Valid & Active'), findsNothing);
    });

    testWidgets('AcidExpiryMetricCards excludes customs-released items from active/expired fallback counts', (tester) async {
      tester.view.physicalSize = const Size(1400, 400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final items = [
        _item(acidNumber: '1', daysRemaining: 50, status: 'Customs Released', isCustomsReleased: true),
        _item(acidNumber: '2', daysRemaining: -3, status: 'Customs Released', isCustomsReleased: true),
        _item(acidNumber: '3', daysRemaining: 30, status: 'Valid', isCustomsReleased: false),
      ];

      await tester.pumpWidget(
        _wrap(
          AcidExpiryMetricCards(
            trackerSummary: null,
            trackerItems: items,
            isMobile: false,
            isDark: false,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Total = 3, Valid = 1, Expiring = 0, Expired = 0
      expect(find.text('3'), findsOneWidget);
      expect(find.text('1'), findsOneWidget);
      expect(find.text('0'), findsNWidgets(2));
    });
  });
}
