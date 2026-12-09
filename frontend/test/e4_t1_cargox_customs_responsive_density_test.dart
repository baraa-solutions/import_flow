import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/widgets/enterprise_data_table/enterprise_data_table.dart';
import 'package:frontend/features/cargox/models/cargox_model.dart';
import 'package:frontend/features/cargox/providers/cargox_provider.dart';
import 'package:frontend/features/cargox/screens/cargox_hub_screen.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/customs_track_details_dialog.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_items_table.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_preview_result_card.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_reconciliation_section.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_registry_view.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/customs_clearance/widgets/discrepancy_and_damage_tab.dart';
import 'package:frontend/features/customs_clearance/widgets/drawing_samples_and_shortage_tab.dart';
import 'package:frontend/features/customs_clearance/widgets/final_duty_payment_tab.dart';
import 'package:frontend/features/customs_clearance_quotations/models/customs_clearance_quotation_model.dart';
import 'package:frontend/features/customs_clearance_quotations/providers/customs_clearance_quotations_provider.dart';
import 'package:frontend/features/customs_clearance_quotations/screens/customs_clearance_quotations_screen.dart';
import 'package:frontend/features/customs_clearance_quotations/widgets/price_lists_tab_view.dart';
import 'package:frontend/features/customs_clearance_quotations/widgets/rfq_card.dart';
import 'package:frontend/features/customs_declaration_46/screens/customs_declaration46_screen.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/customs_tariff/screens/hs_code_search_screen.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_results_breakdown.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/providers/freight_booking_provider.dart';
import 'package:frontend/features/import_companies/providers/import_companies_provider.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:frontend/features/suppliers/providers/suppliers_provider.dart';
import 'package:frontend/features/transport_locations/providers/transport_locations_provider.dart';

import 'helpers/localized_app.dart';

class _TestDensityNotifier extends DisplayDensityNotifier {
  _TestDensityNotifier(DisplayDensityMode initial) : super() {
    state = initial;
  }

  @override
  Future<void> setDensity(DisplayDensityMode mode) async {
    state = mode;
  }
}

class _MockCargoXNotifier extends CargoXNotifier {
  _MockCargoXNotifier(List<CargoXEnvelopeModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchEnvelopes({
    String? search,
    String? status,
    int? importFileId,
    int? supplierId,
    bool includeInactive = false,
  }) async {}
}

class _MockStandardInvoiceNotifier extends StandardInvoiceNotifier {
  _MockStandardInvoiceNotifier(List<StandardInvoiceSessionModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchSessions({String? search, String? status, int? importFileId}) async {}
}

class _MockImportFilesNotifier extends ImportFilesNotifier {
  _MockImportFilesNotifier(List<ImportFileModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {}
}

class _MockSuppliersNotifier extends SuppliersNotifier {
  _MockSuppliersNotifier() : super(showInactive: true, dio: Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchSuppliers({
    bool includeInactive = false,
    String? search,
    String? country,
    String? currency,
    String? productCategory,
  }) async {}
}

class _MockCompaniesNotifier extends ImportCompaniesNotifier {
  _MockCompaniesNotifier() : super(showInactive: true, dio: Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchCompanies({bool includeInactive = false, String? search, String? legalForm}) async {}
}

class _MockPurchaseOrdersNotifier extends StateNotifier<PurchaseOrdersState> implements PurchaseOrdersNotifier {
  _MockPurchaseOrdersNotifier() : super(PurchaseOrdersState(purchaseOrders: const <PurchaseOrderModel>[]));
  @override
  Future<void> fetchPurchaseOrders() async {}
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockDraftBLNotifier extends DraftBLNotifier {
  _MockDraftBLNotifier() : super(Dio()) {
    state = const AsyncValue.data(<DraftBLReviewModel>[]);
  }
  @override
  Future<void> fetchReviews({int? importFileId, String? search, bool? isDraft}) async {}
}

class _MockFreightBookingNotifier extends FreightBookingNotifier {
  _MockFreightBookingNotifier() : super(Dio()) {
    state = const AsyncValue.data(<ShipmentBookingModel>[]);
  }
  @override
  Future<void> fetchBookings({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
    int skip = 0,
    int limit = 200,
  }) async {}
}

class _MockClearanceNotifier extends CustomsClearanceNotifier {
  _MockClearanceNotifier(List<CustomsClearanceModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchRecords({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
  }) async {}
}

class _FakeRef implements Ref<Object?> {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockTariffNotifier extends CustomsTariffNotifier {
  _MockTariffNotifier(List<CustomsTariffModel> items)
      : super(ref: _FakeRef(), showInactive: false, search: '', dio: Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchTariffs() async {}

  @override
  Future<List<Map<String, dynamic>>> fetchAgreements(String hsCode) async => const [];
}

class _MockRfqNotifier extends CustomsClearanceQuotationsNotifier {
  _MockRfqNotifier(List<CustomsClearanceRFQModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchRFQs({String? status, String? portName, int? importFileId, int? skip, int? limit}) async {}
}

class _MockPriceListNotifier extends ClearancePriceListNotifier {
  _MockPriceListNotifier(List<ClearancePriceListItemModel> items) : super(Dio()) {
    state = AsyncValue.data(items);
  }
  @override
  Future<void> fetchPriceList({int? providerId, String? portName, String? serviceCategory}) async {}
}

class _MockPartnersNotifier extends PartnersNotifier {
  _MockPartnersNotifier() : super(category: 'All', showInactive: true, dio: Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchPartners({String? category, bool includeInactive = false, String? search}) async {}
}

class _MockLocationsNotifier extends TransportLocationsNotifier {
  _MockLocationsNotifier() : super(Dio()) {
    state = const AsyncValue.data([]);
  }
  @override
  Future<void> fetchLocations({bool includeInactive = true, String? locationType, String? search}) async {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const sizes = [Size(1024, 600), Size(1366, 768)];

  Future<void> pumpAtSize(
    WidgetTester tester,
    Size size,
    Widget child, {
    DisplayDensityMode density = DisplayDensityMode.comfortable,
    List<Override> overrides = const [],
  }) async {
    await tester.binding.setSurfaceSize(size);
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final errors = <FlutterErrorDetails>[];
    final previousOnError = FlutterError.onError;
    FlutterError.onError = (details) {
      errors.add(details);
    };
    try {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            displayDensityProvider.overrideWith((ref) => _TestDensityNotifier(density)),
            ...overrides,
          ],
          child: localizedApp(
            home: Scaffold(body: child),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 200));
      await tester.pump(const Duration(milliseconds: 200));
    } finally {
      FlutterError.onError = previousOnError;
    }

    expect(
      errors.map((e) => e.exceptionAsString()).toList(),
      isEmpty,
      reason: 'Unexpected FlutterError(s) at ${size.width}x${size.height} (${density.name})',
    );
    expect(tester.takeException(), isNull);
  }

  void expectDensityTableAndScroll(
    WidgetTester tester,
    DisplayDensityMode density, {
    int minTables = 1,
  }) {
    final tables = tester.widgetList<DataTable>(find.byType(DataTable)).toList();
    expect(tables.length, greaterThanOrEqualTo(minTables));
    for (final table in tables) {
      expect(table.headingRowHeight, equals(density.tableHeadingHeight));
      expect(table.dataRowMinHeight, equals(density.tableRowHeight));
    }
    final hScrolls = tester
        .widgetList<SingleChildScrollView>(find.byType(SingleChildScrollView))
        .where((s) => s.scrollDirection == Axis.horizontal)
        .toList();
    expect(hScrolls.length, greaterThanOrEqualTo(minTables));
  }

  final sampleFile = ImportFileModel(
    importFileId: 10,
    importFileCode: 'IMP-2026-0010',
    companyName: 'Al-Sorour Trading Co.',
    supplierName: 'Shanghai Precision Machinery Ltd.',
    shipmentMode: 'SEA',
    incotermCode: 'FOB',
    priority: 'High',
    shipmentCategory: 'Machinery',
    currentModule: 'STEP_11',
    currentStage: 'Customs Clearance',
    nextAction: 'Clear shipment',
    status: 'Open',
    createdAt: '2026-01-01',
    updatedAt: '2026-01-01',
  );

  final samplePayload = StandardInvoicePayloadModel(
    sellerName: 'Narbutas International UAB Lithuania',
    sellerCityCode: 'LTVNO',
    sellerCountryCode: 'LT',
    sellerTaxId: 'LT300591314',
    sellerAddress: 'Ukmerges g. 308, Vilnius, Lithuania',
    buyerName: 'Al-Sorour Import & Export Logistics SAE',
    buyerTaxId: '100-294-812',
    acidNumber: '7595528271020210010',
    invoiceNumber: 'INV-2026-LONG-009123',
    invoiceDate: '2026-10-01',
    originPort: 'KLAIPEDA, LITHUANIA',
    destinationPort: 'ALEXANDRIA, EGYPT',
    currencyCode: 'EUR',
    incoterm: 'CIF',
    grossWeight: 12450.5,
    netWeight: 11200.0,
    weightUnit: 'KGM',
    subtotal: 85000.0,
    totalAmount: 85000.0,
    items: [
      StandardInvoiceLineItemModel(
        index: 1,
        productCode: 'PRD-8415-001',
        manufacturer: 'Narbutas Industrial Manufacturing UAB',
        hsCode: '8415820010',
        countryOfOrigin: 'LT',
        description: 'Industrial Modular HVAC Air Conditioning Assembly Unit',
        quantity: 25,
        qtyUnit: 'PCS',
        unitPrice: 3400.0,
        grossWeightKg: 12450.5,
        netWeightKg: 11200.0,
        weightUnit: 'KGM',
        totalAmount: 85000.0,
      ),
    ],
  );

  final sampleTrack = CustomsInvoiceTrackModel(
    trackId: 1,
    trackCode: 'TRK-2026-0001',
    importFileId: 10,
    importFileCode: 'IMP-2026-0010',
    extractionMode: 'all_consolidated',
    groupingMode: 'by_hs_code',
    customsTotalAmount: 85000.0,
    customsGrossWeight: 12450.5,
    customsNetWeight: 11200.0,
    lineItemsCount: 1,
    status: 'APPROVED',
    createdAt: DateTime(2026, 10, 1),
    customsInvoiceData: {
      'invoice_number': 'INV-2026-009',
      'currency_code': 'EUR',
      'total_amount': 85000.0,
      'items': [
        {
          'index': 1,
          'product_code': 'PRD-8415-001',
          'manufacturer': 'Narbutas Industrial Manufacturing UAB',
          'hs_code': '8415820010',
          'country_of_origin': 'LT',
          'description': 'Industrial Modular HVAC Air Conditioning Assembly Unit',
          'quantity': 25.0,
          'qty_unit': 'PCS',
          'unit_price': 3400.0,
          'gross_weight_kg': 12450.5,
          'net_weight_kg': 11200.0,
          'weight_unit': 'KGM',
          'total_amount': 85000.0,
        },
      ],
    },
    customsPackingListData: {
      'items': [
        {
          'package_no': 'PKG-001-025',
          'hs_code': '8415820010',
          'manufacturer': 'Narbutas Industrial Manufacturing UAB',
          'description': 'Industrial Modular HVAC Air Conditioning Assembly Unit',
          'quantity': 25,
          'qty_unit': 'PCS',
          'net_weight_kg': 11200.0,
          'gross_weight_kg': 12450.5,
        },
      ],
    },
  );

  final sampleClearance = CustomsClearanceModel(
    customsClearanceId: 1,
    clearanceCode: 'CLR-2026-0001',
    importFileId: 10,
    declaration46No: '46-123456-2026',
    customsOfficeName: 'Alexandria Main Customs Port',
    status: 'Final Duty Assessed',
    channelType: 'RED',
    inspectionType: 'Physical Examination',
    inspectionResult: 'CONFORMING',
    assessmentStatus: 'ASSESSED',
    estimatedDutyTotal: 120000.0,
    actualDutyTotal: 135000.0,
    dutyVarianceAmount: 15000.0,
    dutyVariancePercentage: 12.5,
    bankReceiptNo: 'BNK-RCPT-88412',
    releasePermitNo: 'REL-PRM-99210',
    isSampleDrawn: true,
    samplingRecordNo: 'SMP-2026-011',
    samplingDate: '2026-10-03',
    sampleTestStatus: 'Approved',
    labTestResult: 'CONFORMING',
    sampledRegulatoryBodies: const ['GOEIC', 'NFSA'],
    goeicCertificateNo: 'GOEIC-CERT-2026-771',
    inspectionNotes: 'Cleared without discrepancies after laboratory validation',
    createdAt: '2026-10-01',
    updatedAt: '2026-10-03',
  );

  final sampleTariff = CustomsTariffModel(
    tariffId: 1,
    hsCode: '8415820010',
    hsDescription: 'Air conditioning machines incorporating a refrigerating unit and a valve for reversal',
    customsCategory: 'ELECTRONICS',
    customsDutyRate: 30.0,
    vatRate: 14.0,
    scheduleTaxRate: 8.0,
    developmentFeeRate: 0.0,
    importFeeRate: 0.0,
    requiresCoo: true,
    requiresInspection: true,
    requiresAcid: true,
    regulatoryAuthority: 'GOEIC & Industrial Control',
    effectiveFrom: DateTime(2026, 1, 1),
    isActive: true,
    totalVersions: 2,
    createdAt: DateTime(2026, 1, 1),
    updatedAt: DateTime(2026, 1, 1),
  );

  group('E4-T1 CargoX widgets & screen responsive + density tests', () {
    for (final size in sizes) {
      testWidgets('CargoXHubScreen renders at ${size.width}x${size.height} with density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          const CargoXHubScreen(isEmbedded: true, initialSubTab: 2),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            cargoxEnvelopesProvider.overrideWith((ref) => _MockCargoXNotifier(const [])),
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([sampleFile])),
            suppliersProvider.overrideWith((ref) => _MockSuppliersNotifier()),
            importCompaniesProvider.overrideWith((ref) => _MockCompaniesNotifier()),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier()),
            draftBLReviewsProvider.overrideWith((ref) => _MockDraftBLNotifier()),
            freightBookingProvider.overrideWith((ref) => _MockFreightBookingNotifier()),
            standardInvoiceSessionsProvider.overrideWith((ref) => _MockStandardInvoiceNotifier(const [])),
          ],
        );
        expect(find.byType(CargoXHubScreen), findsOneWidget);
        final scrollViews = tester.widgetList<SingleChildScrollView>(find.byType(SingleChildScrollView));
        expect(
          scrollViews.any((s) => s.padding == DisplayDensityMode.ultraCompact.contentPadding),
          isTrue,
        );
      });

      testWidgets('CustomsTrackDetailsDialog renders at ${size.width}x${size.height} without overflow and uses density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          CustomsTrackDetailsDialog(track: sampleTrack),
          density: DisplayDensityMode.ultraCompact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.ultraCompact);
      });

      testWidgets('InvoiceHubItemsTable renders at ${size.width}x${size.height} with horizontal scroll and density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(child: InvoiceHubItemsTable(supplierData: samplePayload)),
          density: DisplayDensityMode.compact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.compact);
      });

      testWidgets('InvoiceHubPreviewResultCard renders at ${size.width}x${size.height} without overflow and uses density', (tester) async {
        final response = ExtractionResponseModel(
          importFileId: 10,
          importFileCode: 'IMP-2026-0010',
          mode: 'all_consolidated',
          groupingMode: 'by_hs_code',
          invoicesCount: 1,
          totalLineItems: 1,
          results: [
            ExtractionResultItemModel(
              invoiceNumber: 'INV-2026-LONG-009123456789',
              payload: samplePayload,
            ),
          ],
        );
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(child: InvoiceHubPreviewResultCard(response: response)),
          density: DisplayDensityMode.ultraCompact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.ultraCompact);
      });

      testWidgets('InvoiceHubReconciliationSection renders at ${size.width}x${size.height} with density', (tester) async {
        final comparison = StandardInvoiceComparisonResponseModel(
          importFileId: 10,
          importFileCode: 'IMP-2026-0010',
          acidNumber: '7595528271020210010',
          hasDiscrepancies: true,
          hasCriticalMismatch: false,
          totalDiscrepanciesCount: 1,
          criticalMismatchesCount: 0,
          warningsCount: 1,
          headerComparisons: [
            StandardInvoiceComparisonRowModel(
              fieldKey: 'incoterm',
              fieldLabelAr: 'شرط التسليم',
              fieldLabelEn: 'Incoterm',
              systemValue: 'FOB',
              supplierValue: 'CIF',
              status: 'MISMATCH',
              difference: 'Incoterm differs',
            ),
          ],
          financialComparisons: [
            StandardInvoiceComparisonRowModel(
              fieldKey: 'total',
              fieldLabelAr: 'الإجمالي',
              fieldLabelEn: 'Total',
              systemValue: '85000.00',
              supplierValue: '85000.00',
              status: 'MATCH',
            ),
          ],
          lineItemComparisons: [
            StandardInvoiceLineComparisonRowModel(
              index: 1,
              productCode: 'PRD-8415-001',
              hsCodeSystem: '8415820010',
              hsCodeSupplier: '8415820010',
              qtySystem: 25,
              qtySupplier: 25,
              unitPriceSystem: 3400,
              unitPriceSupplier: 3400,
              totalSystem: 85000,
              totalSupplier: 85000,
              grossWeightSystem: 12450.5,
              grossWeightSupplier: 12450.5,
              status: 'MATCH',
            ),
          ],
        );
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(child: InvoiceHubReconciliationSection(comparisonResult: comparison)),
          density: DisplayDensityMode.compact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.compact, minTables: 3);
      });

      testWidgets('InvoiceHubRegistryView renders at ${size.width}x${size.height} with density', (tester) async {
        final sessions = [
          StandardInvoiceSessionModel(
            sessionId: 1,
            sessionCode: 'SIS-2026-001',
            importFileId: 10,
            importFileCode: 'IMP-2026-0010',
            acidNumber: '7595528271020210010',
            invoiceNumber: 'INV-2026-009',
            exporterName: 'Narbutas International UAB',
            totalAmount: 85000.0,
            currencyCode: 'EUR',
            lineItemsCount: 4,
            status: 'APPROVED',
            createdAt: DateTime(2026, 10, 1),
            updatedAt: DateTime(2026, 10, 2),
          ),
        ];
        final ctrl = TextEditingController();
        addTearDown(ctrl.dispose);
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(
            child: InvoiceHubRegistryView(
              sessionsAsync: AsyncValue.data(sessions),
              searchController: ctrl,
              filterStatus: 'All',
              onFilterChanged: (_) {},
              onSearchChanged: (_) {},
            ),
          ),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([sampleFile])),
          ],
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.ultraCompact);
      });
    }
  });

  group('E4-T1 Customs Clearance tabs responsive + density tests', () {
    for (final size in sizes) {
      testWidgets('DiscrepancyAndDamageTab renders at ${size.width}x${size.height} with density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          DiscrepancyAndDamageTab(
            records: [sampleClearance],
            discrepancyProtocols: const [
              {
                'protocol_no': 'PROTO-2026-001',
                'declaration_no': '46-123456',
                'container_no': 'MSCU1234567',
                'damage_type': 'Water Damage',
                'damaged_qty': 4,
                'estimated_loss_egp': 24500.0,
                'responsible_party': 'Shipping Carrier',
                'insurance_claim_status': 'CLAIM_SUBMITTED',
                'date': '2026-10-04',
              },
            ],
          ),
          density: DisplayDensityMode.ultraCompact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.ultraCompact);
      });

      testWidgets('DrawingSamplesAndShortageTab renders at ${size.width}x${size.height} with density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          DrawingSamplesAndShortageTab(records: [sampleClearance]),
          density: DisplayDensityMode.compact,
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([sampleFile])),
          ],
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.compact);
      });

      testWidgets('FinalDutyPaymentTab renders at ${size.width}x${size.height} with density', (tester) async {
        await pumpAtSize(
          tester,
          size,
          FinalDutyPaymentTab(records: [sampleClearance]),
          density: DisplayDensityMode.ultraCompact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.ultraCompact);
      });
    }
  });

  group('E4-T1 Customs Tariff, Quotations, Declaration 46 responsive + density tests', () {
    for (final size in sizes) {
      testWidgets('HsCodeSearchScreen renders at ${size.width}x${size.height} without overflow', (tester) async {
        await pumpAtSize(
          tester,
          size,
          const HsCodeSearchScreen(isEmbedded: true),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            customsTariffProvider.overrideWith((ref) => _MockTariffNotifier([sampleTariff])),
          ],
        );
        expect(find.byType(HsCodeSearchScreen), findsOneWidget);
        final paddings = tester.widgetList<Padding>(find.byType(Padding));
        final hasDensityPadding = paddings.any((p) => p.padding == DisplayDensityMode.ultraCompact.contentPadding);
        final scrolls = tester.widgetList<SingleChildScrollView>(find.byType(SingleChildScrollView));
        final hasScrollDensityPadding = scrolls.any((s) => s.padding == DisplayDensityMode.ultraCompact.contentPadding);
        expect(hasDensityPadding || hasScrollDensityPadding, isTrue);
      });

      testWidgets('DutyCalcResultsBreakdown renders at ${size.width}x${size.height} with density', (tester) async {
        final multiResult = {
          'lines': [
            {
              'line_no': 1,
              'hs_code': '8415820010',
              'origin_country': 'DE',
              'preferential_agreement_applied': 'EUR.1',
              'cif_value_egp': 100000.0,
              'duty_egp': 0.0,
              'customs_duty_rate': 0.0,
              'schedule_tax_egp': 8000.0,
              'customs_service_fee_egp': 1000.0,
              'vat_egp': 15260.0,
              'is_exemption_applied': true,
            },
          ],
          'fee_codes_breakdown': {
            'grand_total': 24260.0,
            'by_group': {'Customs': 24260.0},
            'group_items': {
              'Customs': [
                {
                  'code': '101',
                  'name_ar': 'رسم وارد جمركي',
                  'calculation_type': 'derived',
                  'calculated_amount': 24260.0,
                },
              ],
            },
          },
        };
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(
            child: DutyCalcResultsBreakdown(
              multiResult: multiResult,
              isArabic: true,
              isDark: false,
            ),
          ),
          density: DisplayDensityMode.compact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.compact);
      });

      testWidgets('CustomsClearanceQuotationsScreen renders at ${size.width}x${size.height}', (tester) async {
        await pumpAtSize(
          tester,
          size,
          const CustomsClearanceQuotationsScreen(embedded: true),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            customsClearanceQuotationsProvider.overrideWith((ref) => _MockRfqNotifier(const [])),
            clearancePriceListProvider.overrideWith((ref) => _MockPriceListNotifier(const [])),
            partnersProvider.overrideWith((ref) => _MockPartnersNotifier()),
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier(const [])),
            transportLocationsProvider.overrideWith((ref) => _MockLocationsNotifier()),
          ],
        );
        expect(find.byType(CustomsClearanceQuotationsScreen), findsOneWidget);
        final tabBar = tester.widget<TabBar>(find.byType(TabBar));
        expect(
          tabBar.labelStyle?.fontSize,
          equals(DisplayDensityMode.clampFontSize(DisplayDensityMode.ultraCompact.tableHeaderFontSize)),
        );
      });

      testWidgets('PriceListsTabView renders many rows at ${size.width}x${size.height} with scrollable EnterpriseDataTable & density', (tester) async {
        final items = List.generate(
          15,
          (i) => ClearancePriceListItemModel(
            priceItemId: i + 1,
            providerId: 1,
            providerName: 'Al-Nile Customs Brokers $i',
            portName: 'Alexandria Port',
            serviceCategory: 'CLEARANCE_FEE',
            containerType: '40HQ',
            unitPrice: 4500.0 + i * 100,
            currency: 'EGP',
            notes: 'Standard rate',
          ),
        );
        await pumpAtSize(
          tester,
          size,
          const PriceListsTabView(),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            clearancePriceListProvider.overrideWith((ref) => _MockPriceListNotifier(items)),
            partnersProvider.overrideWith((ref) => _MockPartnersNotifier()),
          ],
        );
        final edt = tester.widget<EnterpriseDataTable<ClearancePriceListItemModel>>(
          find.byType(EnterpriseDataTable<ClearancePriceListItemModel>),
        );
        expect(edt.isScrollable, isTrue);
        expect(edt.headerHeight, equals(DisplayDensityMode.ultraCompact.tableHeadingHeight));
        expect(edt.rowHeight, equals(DisplayDensityMode.ultraCompact.tableRowHeight));
      });

      testWidgets('RfqCard renders at ${size.width}x${size.height} with density', (tester) async {
        final rfq = CustomsClearanceRFQModel(
          rfqId: 1,
          rfqCode: 'CRFQ-0001',
          title: 'Clearance RFQ for HVAC Machinery',
          portName: 'Alexandria Port',
          shipmentType: 'Ocean FCL 40HQ',
          containersCount: 2,
          packagesCount: 25,
          grossWeightKg: 12450.5,
          cbm: 44.0,
          status: 'Quotations Received',
          lowestClearanceCost: 12500.0,
          fastestTurnaroundDays: 3,
          createdAt: '2026-10-01',
          quotations: [
            CustomsClearanceQuotationItemModel(
              quotationId: 1,
              rfqId: 1,
              providerId: 1,
              providerName: 'Delta Clearance Services',
              clearanceFee: 5000.0,
              inlandTransportFee: 4000.0,
              inspectionFee: 1500.0,
              portExpenses: 1500.0,
              miscellaneousFee: 500.0,
              totalCost: 12500.0,
              currency: 'EGP',
              estimatedTurnaroundDays: 3,
              isAwarded: false,
            ),
          ],
        );
        await pumpAtSize(
          tester,
          size,
          SingleChildScrollView(
            child: RfqCard(
              rfq: rfq,
              onSmartExtract: () {},
              onAddQuote: () {},
              onAward: (_) {},
              onDeleteQuote: (_) {},
            ),
          ),
          density: DisplayDensityMode.compact,
        );
        expectDensityTableAndScroll(tester, DisplayDensityMode.compact);
      });

      testWidgets('CustomsDeclaration46Screen renders at ${size.width}x${size.height} without overflow', (tester) async {
        await pumpAtSize(
          tester,
          size,
          const CustomsDeclaration46Screen(),
          density: DisplayDensityMode.ultraCompact,
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([sampleFile])),
            customsClearanceProvider.overrideWith((ref) => _MockClearanceNotifier([sampleClearance])),
          ],
        );
        expect(find.byType(CustomsDeclaration46Screen), findsOneWidget);
        final scrolls = tester.widgetList<SingleChildScrollView>(find.byType(SingleChildScrollView));
        expect(
          scrolls.any((s) => s.padding == DisplayDensityMode.ultraCompact.contentPadding),
          isTrue,
        );
      });
    }
  });
}
