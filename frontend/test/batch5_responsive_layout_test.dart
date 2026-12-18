import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/dynamic_reporting/models/dynamic_report_models.dart';
import 'package:frontend/features/dynamic_reporting/widgets/dynamic_report_filter_toolbar.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/widgets/soa/partner_soa_balance_cards.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/widgets/details/import_company_details_sections.dart';

void main() {
  for (final rtl in [true, false]) {
    final lang = rtl ? 'ar' : 'en';
    Future<void> mount(WidgetTester tester, Widget child, double width) async {
      tester.view.physicalSize = Size(width, 768);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(ProviderScope(
          child: MaterialApp(
              home: Scaffold(
        body: AppLocalizationsProvider(
            locale: Locale(lang),
            child: Directionality(textDirection: rtl ? TextDirection.rtl : TextDirection.ltr, child: child)),
      ))));
      await tester.pumpAndSettle();
    }

    testWidgets('long company identifiers stay selectable beside copy and expiry ($lang)', (tester) async {
      final identifier = 'REG-${'0123456789' * 6}';
      await mount(
          tester,
          ImportCompanyDetailsSections(
              company: ImportCompanyModel(
            importerName: 'Example',
            address: 'Address',
            country: 'EG',
            importerId: identifier,
            importerIdExpiry: DateTime.now().add(const Duration(days: 90)),
          )),
          620);
      expect(find.byWidgetPredicate((w) => w is SelectableText && w.data == identifier), findsOneWidget);
      expect(find.byIcon(Icons.copy), findsWidgets);
      expect(tester.takeException(), isNull);
    });

    testWidgets('balance cards leave space for the full currency amount ($lang)', (tester) async {
      await mount(
          tester,
          PartnerSoaBalanceCards(
            isDark: false,
            formatNumber: (value) => value.toStringAsFixed(2),
            soa: PartnerStatementOfAccountModel(
                providerId: 1,
                partnerName: 'Partner',
                partnerCode: 'P',
                partnerType: 'Line',
                currencyBalances: [
                  PartnerCurrencyBalanceModel(
                    currency: 'USD',
                    totalInvoiced: 987654321098.55,
                    totalPaid: 12000,
                    balanceDue: 987654309098.55,
                  )
                ]),
          ),
          1024);
      expect(find.text('987654321098.55'), findsOneWidget);
      expect(find.text('987654309098.55'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('custom report keeps template and export actions usable at desktop width ($lang)',
        (tester) async {
      final search = TextEditingController();
      addTearDown(search.dispose);
      var exported = false;
      await mount(
          tester,
          DynamicReportFilterToolbar(
            templateMode: ReportTemplateMode.custom,
            onTemplateModeChanged: (_) {},
            onCustomizeColumns: () {},
            activeColumnCount: 12,
            masterColumnCount: 37,
            searchController: search,
            onSearchChanged: (_) {},
            filterMode: 'All',
            onFilterModeChanged: (_) {},
            filterPriority: 'All',
            onFilterPriorityChanged: (_) {},
            onFilterCustomsReleaseChanged: (_) {},
            onFilterAcidReqChanged: (_) {},
            onSavePreset: () {},
            onResetPreset: () {},
            onExportCsv: () {},
            onExportPdf: () => exported = true,
            onCopyTsv: () {},
            filteredCount: 120,
          ),
          1366);
      expect(find.byType(ChoiceChip), findsNWidgets(3));
      await tester.tap(find.byIcon(Icons.picture_as_pdf));
      await tester.pumpAndSettle();
      expect(exported, isTrue);
      expect(tester.takeException(), isNull);
    });
  }
}
