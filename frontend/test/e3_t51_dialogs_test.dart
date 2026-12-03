import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/cargox/models/cargox_model.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/customs_track_details_dialog.dart';
import 'package:frontend/features/experience_guide/widgets/add_guide_entry_dialog.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/widgets/vessel_eta_tracking_dialog.dart';
import 'package:frontend/features/import_companies/models/import_company_model.dart';
import 'package:frontend/features/import_companies/widgets/import_company_details_dialog.dart';
import 'package:frontend/features/import_documentation/widgets/formal_letter_generator_dialog.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/create_partial_batch_dialog.dart';
import 'package:frontend/features/import_requirements/models/import_requirement_model.dart';
import 'package:frontend/features/import_requirements/widgets/governance/maker_checker_dialog.dart';
import 'package:frontend/features/lifecycle_board/models/lifecycle_board_model.dart';
import 'package:frontend/features/lifecycle_board/widgets/step_action_dialog.dart';
import 'package:frontend/features/smart_tasks/models/email_settings_model.dart';
import 'package:frontend/features/smart_tasks/widgets/email_sync_review_dialog.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';
import 'package:frontend/features/suppliers/widgets/supplier_details_dialog.dart';

const List<String> _t51DialogFiles = [
  'lib/features/cargox/widgets/standard_invoice_hub/invoice_hub_extraction_dialog.dart',
  'lib/features/cargox/widgets/standard_invoice_hub/customs_track_pdf_preview_dialog.dart',
  'lib/features/cargox/widgets/standard_invoice_hub/customs_track_details_dialog.dart',
  'lib/features/customs_clearance/widgets/reexport_protocol_dialog.dart',
  'lib/features/customs_clearance/widgets/clearance_followup_dialog.dart',
  'lib/features/customs_clearance/widgets/broker_custody_settlement_dialog.dart',
  'lib/features/customs_clearance/widgets/inspection_appeals_dialog.dart',
  'lib/features/comprehensive_report/widgets/comprehensive_dossier_export_dialog.dart',
  'lib/features/comprehensive_report/widgets/report_documents_card.dart',
  'lib/features/import_files/widgets/freight_rfq_dialog.dart',
  'lib/features/import_files/widgets/create_partial_batch_dialog.dart',
  'lib/features/purchase_orders/widgets/report_preview/po_report_preview_visual_planner.dart',
  'lib/features/purchase_orders/widgets/po_line_item_dialog.dart',
  'lib/features/purchase_orders/widgets/po_form/po_form_load_planner_dialog.dart',
  'lib/features/purchase_orders/widgets/create_partial_shipment_dialog.dart',
  'lib/features/import_documentation/widgets/smart_invoice_bl_extractor_dialog.dart',
  'lib/features/import_documentation/widgets/supplier_request_letter_dialog.dart',
  'lib/features/import_documentation/widgets/formal_letter_generator_dialog.dart',
  'lib/features/customs_tariff/widgets/nafeza_details_dialog.dart',
  'lib/features/lifecycle_board/widgets/step_action_dialog.dart',
  'lib/features/suppliers/widgets/supplier_details_dialog.dart',
  'lib/features/simulation/widgets/what_if_simulator_dialog.dart',
  'lib/features/import_requirements/widgets/governance/maker_checker_dialog.dart',
  'lib/features/experience_guide/widgets/add_guide_entry_dialog.dart',
  'lib/features/import_companies/widgets/import_company_details_dialog.dart',
  'lib/features/demurrage_detention/widgets/container_deposit_ledger_dialog.dart',
  'lib/features/smart_tasks/widgets/email_sync_review_dialog.dart',
  'lib/features/logistics_invoices/widgets/invoice_form_dialog.dart',
  'lib/features/experience_guide/widgets/experience_guide_management_dialog.dart',
  'lib/features/demurrage_detention/widgets/customs_abandonment_radar_dialog.dart',
  'lib/features/master_items/widgets/item_supplier_mapping_dialog.dart',
  'lib/features/smart_tasks/widgets/email_settings_dialog.dart',
  'lib/features/freight_booking/widgets/vessel_eta_tracking_dialog.dart',
  'lib/features/demurrage_detention/widgets/container_eir_dialog.dart',
  'lib/features/currencies/widgets/currency_rate_history_dialog.dart',
];

Widget _wrapDialog(Widget dialog, {Locale locale = const Locale('ar')}) {
  return ProviderScope(
    overrides: [
      localeProvider.overrideWith((ref) {
        final n = LocaleNotifier();
        n.setLocale(locale);
        return n;
      }),
    ],
    child: MaterialApp(
      theme: AppTheme.lightTheme,
      locale: locale,
      supportedLocales: AppLocales.supportedLocales,
      localizationsDelegates: AppLocales.localizationsDelegates,
      home: AppLocalizationsProvider(
        locale: locale,
        child: Directionality(
          textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: Scaffold(body: dialog),
        ),
      ),
    ),
  );
}

Future<void> _expectResponsiveDialogAtSmallViewport(
  WidgetTester tester,
  Widget dialog, {
  Size viewport = const Size(1024, 600),
  Locale locale = const Locale('ar'),
}) async {
  tester.view.physicalSize = viewport;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);

  await tester.pumpWidget(_wrapDialog(dialog, locale: locale));
  await tester.pumpAndSettle();

  expect(tester.takeException(), isNull);

  final dialogFinder = find.byType(Dialog);
  expect(dialogFinder, findsOneWidget);
  final materialFinder = find.descendant(
    of: dialogFinder,
    matching: find.byType(Material),
  );
  expect(materialFinder, findsAtLeastNWidgets(1));

  final renderedSize = tester.getSize(materialFinder.first);
  final maxAllowedHeight = viewport.height * 0.85;
  expect(
    renderedSize.height,
    lessThanOrEqualTo(maxAllowedHeight + 0.01),
    reason: 'Dialog height ${renderedSize.height} exceeded 85% of viewport height ($maxAllowedHeight)',
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('T51 Dialogs Responsive Height Regression Tests', () {
    test('All 35 T51 dialog files replace fixed 720-780 height/maxHeight with MediaQuery 0.85', () {
      final fixedHeightRegex = RegExp(r'\b(?:height|maxHeight)\s*:\s*7[2-8]\d(?:\.0)?\b');
      final violations = <String>[];
      final missingMediaQuery = <String>[];

      for (final relPath in _t51DialogFiles) {
        final file = File(relPath);
        expect(file.existsSync(), isTrue, reason: 'Missing file: $relPath');
        final content = file.readAsStringSync();
        if (fixedHeightRegex.hasMatch(content)) {
          violations.add(relPath);
        }
        if (!content.contains('MediaQuery.sizeOf(') || !content.contains('0.85')) {
          missingMediaQuery.add(relPath);
        }
      }

      expect(violations, isEmpty, reason: 'Files still using fixed 720-780 height/maxHeight: $violations');
      expect(missingMediaQuery, isEmpty, reason: 'Files missing MediaQuery.sizeOf(...) * 0.85: $missingMediaQuery');
    });

    testWidgets('CustomsTrackDetailsDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final track = CustomsInvoiceTrackModel(
        trackId: 1,
        trackCode: 'TRK-001',
        importFileId: 10,
        extractionMode: 'all_consolidated',
        groupingMode: 'by_hs_code',
        createdAt: DateTime(2026, 1, 1),
      );
      await _expectResponsiveDialogAtSmallViewport(tester, CustomsTrackDetailsDialog(track: track));
    });

    testWidgets('SupplierDetailsDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final supplier = SupplierModel(
        supplierId: 1,
        supplierCode: 'SUP-001',
        companyName: 'Global Test Supplier Ltd.',
        supplierType: 'MANUFACTURER',
        registrationType: 'VAT_REGISTERED',
        foreignExporterId: 'EXP-1',
        cargoxPlatformId: 'CX-1',
        foreignExporterCountry: 'Germany',
        foreignExporterCountryCode: 'DE',
        address: 'Berlin, Germany',
        notes: 'Line 1\nLine 2\nLine 3\nLine 4',
      );
      await _expectResponsiveDialogAtSmallViewport(tester, SupplierDetailsDialog(supplier: supplier));
    });

    testWidgets('ImportCompanyDetailsDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final company = ImportCompanyModel(
        companyId: 1,
        importerName: 'Al-Sorour Logistics',
        address: 'Cairo, Egypt',
        country: 'Egypt',
        importerId: 'IMP-100',
        importerIdExpiry: DateTime(2027, 12, 31),
        vatId: '100-200-300',
        vatIdExpiry: DateTime(2027, 12, 31),
        registrationNumber: 'REG-100',
        registrationExpiry: DateTime(2027, 12, 31),
      );
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        ImportCompanyDetailsDialog(company: company),
        locale: const Locale('en'),
      );
    });

    testWidgets('StepActionDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final shipment = ShipmentStageCardModel(
        importFileCode: 'IMP-2026-001',
        companyName: 'Al-Sorour Logistics',
        supplierName: 'Siemens AG',
        stepCode: 'STEP_05',
        stepNameEn: 'ACID Issuance',
        stepNameAr: 'استخراج ACID',
        status: 'In-Progress',
      );
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        StepActionDialog(shipment: shipment, allPhases: const []),
      );
    });

    testWidgets('CreatePartialBatchDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final parentFile = ImportFileModel(
        importFileId: 10,
        importFileCode: 'IMP-2026-0010',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Suzhou Textile Co.',
        shipmentMode: 'Sea FCL',
        incotermCode: 'CFR',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 50.0,
        estimatedCost: 10000.0,
        estimatedCostCurrency: 'USD',
        currentModule: 'Logistics',
        currentStage: 'Booking',
        nextAction: 'Ship',
        invoicesData: const [],
        packingListsData: const [],
        projectIds: const [],
        skippedStages: const [],
        createdAt: '2026-01-01T00:00:00Z',
        updatedAt: '2026-01-01T00:00:00Z',
      );
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        CreatePartialBatchDialog(parentFile: parentFile),
      );
    });

    testWidgets('MakerCheckerDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final req = ImportRequirementModel.fromJson({
        'assessment_code': 'REQ-001',
        'shipment_value_usd': 5000.0,
      });
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        MakerCheckerDialog(requirement: req),
      );
    });

    testWidgets('AddGuideEntryDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        const AddGuideEntryDialog(),
      );
    });

    testWidgets('EmailSyncReviewDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final result = InboxFetchResultModel(
        totalFetched: 2,
        matchedFilesCount: 0,
        tasksCreatedCount: 0,
        message: 'Done',
        results: const [],
        parsedResults: const [],
      );
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        EmailSyncReviewDialog(result: result),
      );
    });

    testWidgets('FormalLetterGeneratorDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        const FormalLetterGeneratorDialog(),
      );
    });

    testWidgets('VesselEtaTrackingDialog fits <= 85% viewport height at 1024x600 without overflow', (tester) async {
      final booking = ShipmentBookingModel(
        bookingId: 1,
        bookingCode: 'BKG-001',
        createdAt: '2026-01-01T00:00:00Z',
        updatedAt: '2026-01-01T00:00:00Z',
      );
      await _expectResponsiveDialogAtSmallViewport(
        tester,
        VesselEtaTrackingDialog(booking: booking),
      );
    });
  });
}
