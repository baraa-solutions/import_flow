import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/comprehensive_report/models/comprehensive_dossier_model.dart';
import 'package:frontend/features/comprehensive_report/services/comprehensive_report_export_service.dart';
import 'package:frontend/features/comprehensive_report/widgets/report_fx_reconciliation_card.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/file_details/financial_fx_reconciliation_card.dart';

ImportFileModel _sampleFile() => ImportFileModel(
      importFileId: 90,
      importFileCode: 'IMP-2026-0090',
      companyName: 'Sorour Trading Co.',
      supplierName: 'Global Supplier Ltd.',
      currentStage: 'Stage 9: Landed Cost & File Closure',
      currentModule: 'CLO-03 Comprehensive Dossier Export',
      nextAction: 'Review FX',
      createdAt: '2026-12-01T10:00:00Z',
      updatedAt: '2026-12-02T10:00:00Z',
    );

ComprehensiveShipmentDossierModel _dossierWithFx(Map<String, dynamic> fx) =>
    ComprehensiveShipmentDossierModel(
      importFileId: 90,
      importFileCode: 'IMP-2026-0090',
      status: 'Open',
      currentStage: 'Stage 9',
      currentModule: 'CLO-03',
      progressPercent: 90,
      nextAction: 'Review FX',
      createdAt: '2026-12-01T10:00:00Z',
      updatedAt: '2026-12-02T10:00:00Z',
      companyName: 'Sorour Trading Co.',
      supplierName: 'Global Supplier Ltd.',
      shipmentMode: 'Sea FCL',
      incotermCode: 'FOB',
      shipmentCategory: 'Raw Materials',
      priority: 'High',
      fxReconciliation: fx,
    );

Map<String, dynamic> _mixedFxPayload() => {
      'import_file_id': 90,
      'customs_exchange_rate': 50.0,
      'commercial_bank_exchange_rate': null,
      'fx_variance_rate': null,
      'fx_variance_total_egp': null,
      'has_variance': null,
      'total_foreign_currency_paid': null,
      'mixed_currencies': true,
      'by_currency': {
        'EUR': {
          'currency_code': 'EUR',
          'commercial_bank_exchange_rate': 52.5,
          'fx_variance_rate': 2.5,
          'fx_variance_total_egp': 2500.0,
          'has_variance': true,
          'total_foreign_currency_paid': 1000.0,
          'total_egp_paid': 52500.0,
        },
        'USD': {
          'currency_code': 'USD',
          'commercial_bank_exchange_rate': 50.0,
          'fx_variance_rate': 0.0,
          'fx_variance_total_egp': 0.0,
          'has_variance': false,
          'total_foreign_currency_paid': 2000.0,
          'total_egp_paid': 100000.0,
        },
      },
    };

Map<String, dynamic> _mixedFxMissingCustomsPayload() => {
      'import_file_id': 90,
      'customs_exchange_rate': null,
      'commercial_bank_exchange_rate': null,
      'fx_variance_rate': null,
      'fx_variance_total_egp': null,
      'has_variance': null,
      'total_foreign_currency_paid': null,
      'mixed_currencies': true,
      'by_currency': {
        'EUR': {
          'currency_code': 'EUR',
          'commercial_bank_exchange_rate': 52.5,
          'fx_variance_rate': null,
          'fx_variance_total_egp': null,
          'has_variance': null,
          'total_foreign_currency_paid': 1000.0,
          'total_egp_paid': 52500.0,
        },
        'GBP': {
          'currency_code': 'GBP',
          'commercial_bank_exchange_rate': 63.0,
          'fx_variance_rate': null,
          'fx_variance_total_egp': null,
          'has_variance': null,
          'total_foreign_currency_paid': 500.0,
          'total_egp_paid': 31500.0,
        },
      },
    };

Widget _wrapWithLocale(Widget child, {Locale locale = const Locale('ar')}) =>
    MaterialApp(
      home: Directionality(
        textDirection: locale.languageCode == 'ar'
            ? TextDirection.rtl
            : TextDirection.ltr,
        child: Scaffold(
          body: SingleChildScrollView(
            child: AppLocalizationsProvider(
              locale: locale,
              child: child,
            ),
          ),
        ),
      ),
    );

void main() {
  group('ReportFxReconciliationCard', () {
    testWidgets('single-currency matched keeps 0.00 and green check', (tester) async {
      final dossier = _dossierWithFx({
        'customs_exchange_rate': 50.0,
        'commercial_bank_exchange_rate': 50.0,
        'fx_variance_rate': 0.0,
        'fx_variance_total_egp': 0.0,
        'has_variance': false,
        'mixed_currencies': false,
        'by_currency': {},
      });

      await tester.pumpWidget(
        _wrapWithLocale(
          ReportFxReconciliationCard(file: _sampleFile(), dossier: dossier),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('0.00 ج.م'), findsOneWidget);
      expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
      expect(
        find.text('أسعار الصرف مطابقة تماماً أو لم يتم تسجيل تسويات بنكية بالعملة الأجنبية بعد.'),
        findsOneWidget,
      );
      expect(find.text('عملات متعددة'), findsNothing);
    });

    testWidgets('single-currency variance keeps crimson warning', (tester) async {
      final dossier = _dossierWithFx({
        'customs_exchange_rate': 50.0,
        'commercial_bank_exchange_rate': 51.5,
        'fx_variance_rate': 1.5,
        'fx_variance_total_egp': 1500.0,
        'has_variance': true,
        'mixed_currencies': false,
        'by_currency': {},
      });

      await tester.pumpWidget(
        _wrapWithLocale(
          ReportFxReconciliationCard(file: _sampleFile(), dossier: dossier),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('1500.00 ج.م'), findsOneWidget);
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
      expect(
        find.text('يوجد فروق أسعار صرف بين تقييم الجمارك والتحويل البنكي الفعلي تؤثر على تكلفة الوصول.'),
        findsOneWidget,
      );
    });

    testWidgets('single-currency missing customs rate shows dash and warning instead of 0.00', (tester) async {
      final dossier = _dossierWithFx({
        'customs_exchange_rate': null,
        'commercial_bank_exchange_rate': 51.5,
        'fx_variance_rate': null,
        'fx_variance_total_egp': null,
        'has_variance': null,
        'mixed_currencies': false,
      });

      await tester.pumpWidget(
        _wrapWithLocale(
          ReportFxReconciliationCard(file: _sampleFile(), dossier: dossier),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('0.00 ج.م'), findsNothing);
      expect(find.byIcon(Icons.check_circle_outline), findsNothing);
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
      expect(find.text('تعذر احتساب فروق أسعار الصرف لعدم توفر سعر الصرف الجمركي.'), findsOneWidget);
    });

    testWidgets('mixed_currencies hides fake top-level 0.00/matched and renders by_currency', (tester) async {
      final dossier = _dossierWithFx(_mixedFxPayload());

      await tester.pumpWidget(
        _wrapWithLocale(
          ReportFxReconciliationCard(file: _sampleFile(), dossier: dossier),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('عملات متعددة'), findsOneWidget);
      expect(
        find.text('أسعار الصرف مطابقة تماماً أو لم يتم تسجيل تسويات بنكية بالعملة الأجنبية بعد.'),
        findsNothing,
      );
      expect(find.text('إجمالي فروق العملة التقديرية:'), findsNothing);
      expect(
        find.text('توجد مدفوعات بعملات أجنبية متعددة؛ لا يتم تجميع فروق الصرف عبر العملات، ويعرض تفصيل كل عملة بشكل منفصل أدناه.'),
        findsOneWidget,
      );
      expect(find.text('EUR'), findsOneWidget);
      expect(find.text('1000.00 EUR'), findsOneWidget);
      expect(find.text('52.5 ج.م'), findsOneWidget);
      expect(find.text('2.5 ج.م'), findsOneWidget);
      expect(find.text('2500.00 ج.م'), findsOneWidget);
      expect(find.text('يوجد فرق صرف'), findsOneWidget);

      expect(find.text('USD'), findsOneWidget);
      expect(find.text('2000.00 USD'), findsOneWidget);
      expect(find.text('مطابق'), findsOneWidget);
    });

    testWidgets('mixed_currencies without customs rate shows no 0.00 and no green check', (tester) async {
      final dossier = _dossierWithFx(_mixedFxMissingCustomsPayload());

      await tester.pumpWidget(
        _wrapWithLocale(
          ReportFxReconciliationCard(file: _sampleFile(), dossier: dossier),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('عملات متعددة'), findsOneWidget);
      expect(find.text('0.00 ج.م'), findsNothing);
      expect(find.byIcon(Icons.check_circle_outline), findsNothing);
      expect(find.text('EUR'), findsOneWidget);
      expect(find.text('GBP'), findsOneWidget);
      expect(find.text('غير محدد'), findsNWidgets(2));
    });
  });

  group('FinancialFxReconciliationCard', () {
    testWidgets('single-currency matched and variance remain unchanged', (tester) async {
      final matchedDossier = _dossierWithFx({
        'customs_exchange_rate': 50.0,
        'commercial_bank_exchange_rate': 50.0,
        'fx_variance_rate': 0.0,
        'fx_variance_total_egp': 0.0,
        'has_variance': false,
        'mixed_currencies': false,
      });

      await tester.pumpWidget(
        _wrapWithLocale(
          FinancialFxReconciliationCard(
            dossier: matchedDossier,
            isDark: false,
            isAr: false,
          ),
          locale: const Locale('en'),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('0.00 EGP'), findsOneWidget);
      expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
      expect(
        find.text('Exchange rates are fully matched or pending foreign settlement.'),
        findsOneWidget,
      );

      final varianceDossier = _dossierWithFx({
        'customs_exchange_rate': 50.0,
        'commercial_bank_exchange_rate': 51.0,
        'fx_variance_rate': 1.0,
        'fx_variance_total_egp': 1000.0,
        'has_variance': true,
        'mixed_currencies': false,
      });

      await tester.pumpWidget(
        _wrapWithLocale(
          FinancialFxReconciliationCard(
            dossier: varianceDossier,
            isDark: true,
            isAr: true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('1000.00 ج.م'), findsOneWidget);
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
    });

    testWidgets('mixed_currencies renders warning badge and by_currency rows in AR and EN', (tester) async {
      final dossier = _dossierWithFx(_mixedFxMissingCustomsPayload());

      await tester.pumpWidget(
        _wrapWithLocale(
          FinancialFxReconciliationCard(
            dossier: dossier,
            isDark: false,
            isAr: true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('عملات متعددة'), findsOneWidget);
      expect(find.textContaining('0.00 ج.م'), findsNothing);
      expect(find.byIcon(Icons.check_circle_outline), findsNothing);
      expect(
        find.text('أسعار الصرف مطابقة تماماً أو لم يتم تسجيل تسويات بنكية بالعملة الأجنبية بعد.'),
        findsNothing,
      );
      expect(find.text('EUR'), findsOneWidget);
      expect(find.text('GBP'), findsOneWidget);
      expect(find.text('غير محدد'), findsNWidgets(2));

      await tester.pumpWidget(
        _wrapWithLocale(
          FinancialFxReconciliationCard(
            dossier: _dossierWithFx(_mixedFxPayload()),
            isDark: true,
            isAr: false,
          ),
          locale: const Locale('en'),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Mixed Currencies'), findsOneWidget);
      expect(
        find.text('Multiple foreign currencies detected; FX variances are not summed across currencies and are shown per currency below.'),
        findsOneWidget,
      );
      expect(find.text('EUR'), findsOneWidget);
      expect(find.text('USD'), findsOneWidget);
      expect(find.text('Paid: 1000.00 EUR'), findsOneWidget);
      expect(find.text('Total Variance: 2500.00 EGP'), findsOneWidget);
      expect(find.text('Variance'), findsOneWidget);
      expect(find.text('Paid: 2000.00 USD'), findsOneWidget);
      expect(find.text('Matched'), findsOneWidget);
    });
  });

  group('ComprehensiveReportExportService FX mixed currencies', () {
    testWidgets('buildDossierText and buildDossierRowsForTest handle mixed_currencies without fake 0.00', (tester) async {
      late String mixedText;
      late List<List<String>> mixedRows;
      late String singleMissingRateText;
      late String singleMatchedText;

      final file = _sampleFile();
      await tester.pumpWidget(
        _wrapWithLocale(
          Builder(
            builder: (context) {
              mixedText = ComprehensiveReportExportService.buildDossierText(
                context: context,
                file: file,
                dossier: _dossierWithFx(_mixedFxMissingCustomsPayload()),
              );
              mixedRows = ComprehensiveReportExportService.buildDossierRowsForTest(
                context,
                file,
                dossier: _dossierWithFx(_mixedFxPayload()),
              );
              singleMissingRateText = ComprehensiveReportExportService.buildDossierText(
                context: context,
                file: file,
                dossier: _dossierWithFx({
                  'customs_exchange_rate': null,
                  'commercial_bank_exchange_rate': 51.5,
                  'fx_variance_rate': null,
                  'fx_variance_total_egp': null,
                  'has_variance': null,
                  'mixed_currencies': false,
                }),
              );
              singleMatchedText = ComprehensiveReportExportService.buildDossierText(
                context: context,
                file: file,
                dossier: _dossierWithFx({
                  'customs_exchange_rate': 50.0,
                  'commercial_bank_exchange_rate': 50.0,
                  'fx_variance_rate': 0.0,
                  'fx_variance_total_egp': 0.0,
                  'has_variance': false,
                  'mixed_currencies': false,
                }),
              );
              return const SizedBox();
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Mixed without customs rate: no 0.0 / 0.00 / مطابق
      expect(mixedText, contains('عملات متعددة'));
      expect(mixedText, contains('• EUR | المدفوع: 1000.00 EUR'));
      expect(mixedText, contains('• GBP | المدفوع: 500.00 GBP'));
      expect(mixedText, contains('الحالة: غير محدد'));
      expect(mixedText, isNot(contains('إجمالي فروق العملة التقديرية: 0.0')));
      expect(mixedText, isNot(contains('فرق سعر الصرف للوحدة: 0.0')));
      expect(mixedText, isNot(contains('الحالة: مطابق')));

      // Mixed rows in Excel/CSV/TSV
      final fxRows = mixedRows
          .where((r) => r.first == 'فروق أسعار الصرف (FX Variance)')
          .toList();
      expect(fxRows.any((r) => r[1] == 'حالة العملات' && r[2].contains('عملات متعددة')), isTrue);
      expect(fxRows.any((r) => r[1] == 'EUR' && r[2].contains('1000.00 EUR') && r[3].contains('2500.00 EGP') && r[3].contains('يوجد فرق صرف')), isTrue);
      expect(fxRows.any((r) => r[1] == 'USD' && r[2].contains('2000.00 USD') && r[3].contains('مطابق')), isTrue);
      expect(fxRows.any((r) => r[1] == 'إجمالي فروق العملة التقديرية'), isFalse);

      // Single-currency missing customs rate: dashes instead of fake 0.0
      expect(singleMissingRateText, contains('فرق سعر الصرف للوحدة: —'));
      expect(singleMissingRateText, contains('إجمالي فروق العملة التقديرية: —'));

      // Single-currency matched: unchanged
      expect(singleMatchedText, contains('فرق سعر الصرف للوحدة: 0.0 EGP'));
      expect(singleMatchedText, contains('إجمالي فروق العملة التقديرية: 0.00 EGP'));
    });

    test('buildFxPdfTableRowsForTest formats each currency accurately from server payload', () {
      final rows = ComprehensiveReportExportService.buildFxPdfTableRowsForTest({
        'mixed_currencies': true,
        'by_currency': {
          'EUR': {
            'currency_code': 'EUR',
            'commercial_bank_exchange_rate': 52.5,
            'fx_variance_rate': 2.5,
            'fx_variance_total_egp': 2500.0,
            'has_variance': true,
            'total_foreign_currency_paid': 1000.0,
          },
          'GBP': {
            'currency_code': 'GBP',
            'commercial_bank_exchange_rate': 63.0,
            'fx_variance_rate': null,
            'fx_variance_total_egp': null,
            'has_variance': null,
            'total_foreign_currency_paid': 500.0,
          },
          'USD': {
            'currency_code': 'USD',
            'commercial_bank_exchange_rate': 50.0,
            'fx_variance_rate': 0.0,
            'fx_variance_total_egp': 0.0,
            'has_variance': false,
            'total_foreign_currency_paid': 2000.0,
          },
        },
      });

      expect(rows, [
        ['EUR', '1000.00 EUR', '52.5 EGP', '2.5 EGP', '2500.00 EGP', 'يوجد فرق صرف'],
        ['GBP', '500.00 GBP', '63.0 EGP', '—', '—', 'غير محدد'],
        ['USD', '2000.00 USD', '50.0 EGP', '0.0 EGP', '0.00 EGP', 'مطابق'],
      ]);
    });
  });
}
