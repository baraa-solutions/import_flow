import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/comprehensive_report/models/shipment_audit_timeline_model.dart';
import 'package:frontend/features/comprehensive_report/screens/import_file_comprehensive_report_screen.dart';
import 'package:frontend/features/comprehensive_report/widgets/report_warehouse_section.dart';
import 'package:frontend/features/comprehensive_report/widgets/timeline/milestones_table_tab.dart';
import 'package:frontend/features/comprehensive_report/widgets/timeline/vessel_tracking_tab.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/providers/freight_booking_provider.dart';
import 'package:frontend/features/freight_booking/screens/freight_booking_screen.dart';
import 'package:frontend/features/freight_quotations/screens/freight_quotations_comparison_screen.dart';
import 'package:frontend/features/freight_quotations/screens/freight_quotations_screen.dart';
import 'package:frontend/features/freight_quotations/widgets/freight_quotations_comparison_table.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/import_files/widgets/import_files_timeline_dialog.dart';
import 'package:frontend/features/import_files/widgets/master_report/master_report_carrier_tracking_matrix_card.dart';
import 'package:frontend/features/import_files/widgets/master_report/master_report_documents_card.dart';
import 'package:frontend/features/import_files/widgets/master_report/master_report_financials_card.dart';
import 'package:frontend/features/import_files/widgets/sections/timeline_matrix_section.dart';
import 'package:frontend/features/lifecycle_board/models/lifecycle_board_model.dart';
import 'package:frontend/features/lifecycle_board/models/step_config_model.dart';
import 'package:frontend/features/lifecycle_board/providers/step_config_provider.dart';
import 'package:frontend/features/lifecycle_board/screens/step_config_management_screen.dart';
import 'package:frontend/features/lifecycle_board/widgets/kanban_shipments_table.dart';
import 'package:frontend/features/lifecycle_board/widgets/radar_data_table.dart';
import 'package:frontend/features/logistics_invoices/providers/logistics_invoices_provider.dart';
import 'package:frontend/features/logistics_invoices/screens/logistics_invoices_screen.dart';
import 'package:frontend/features/logistics_rules/models/logistics_rule.dart';
import 'package:frontend/features/logistics_rules/providers/logistics_rules_provider.dart';
import 'package:frontend/features/logistics_rules/screens/logistics_rules_screen.dart';
import 'package:frontend/features/logistics_rules/widgets/logistics_rules_table.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:frontend/features/purchase_orders/screens/purchase_orders_screen.dart';
import 'package:frontend/features/purchase_orders/widgets/po_table_view.dart';
import 'package:frontend/features/shipping_scenarios/models/shipping_scenario_model.dart';
import 'package:frontend/features/shipping_scenarios/providers/shipping_scenarios_provider.dart';
import 'package:frontend/features/shipping_scenarios/screens/shipping_scenarios_screen.dart';
import 'package:frontend/features/shipping_scenarios/widgets/evaluator/scenario_evaluator_carrier_table.dart';
import 'package:frontend/features/shipping_scenarios/widgets/saved_scenarios/shipping_scenarios_data_table.dart';
import 'package:frontend/features/shipping_scenarios/widgets/saved_scenarios/shipping_session_details_dialog.dart';
import 'package:frontend/features/vessel_tracking/models/vessel_tracking_model.dart';
import 'package:frontend/features/vessel_tracking/providers/vessel_tracking_provider.dart';
import 'package:frontend/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart';
import 'package:frontend/features/vessel_tracking/widgets/periodic_shipment_tracking_table.dart';
import 'package:frontend/features/warehouse_receiving/models/warehouse_receiving_model.dart';

class _EmptyHttpAdapter implements HttpClientAdapter {
  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    final path = options.path;
    String body = '[]';
    if (path.contains('vessel-tracking') || path.contains('radar')) {
      body = jsonEncode({'shipments': [], 'total_active': 0});
    } else if (path.contains('paginated')) {
      body = jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50, 'total_pages': 1});
    } else if (path.contains('dossier') || path.contains('guide')) {
      body = jsonEncode({});
    }
    return ResponseBody.fromString(
      body,
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }
}

Dio _createFakeDio() {
  final dio = Dio(BaseOptions(baseUrl: 'http://127.0.0.1:0/api'));
  dio.httpClientAdapter = _EmptyHttpAdapter();
  return dio;
}

class _FixedDensityNotifier extends DisplayDensityNotifier {
  _FixedDensityNotifier(DisplayDensityMode initial) : super() {
    state = initial;
  }

  @override
  Future<void> setDensity(DisplayDensityMode mode) async {
    state = mode;
  }
}

class _FixedLocaleNotifier extends LocaleNotifier {
  _FixedLocaleNotifier(Locale initial) {
    state = initial;
  }
}

class _MockAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _MockAuthNotifier()
      : super(AuthState(
          isAuthenticated: true,
          user: UserModel(
            userId: 1,
            username: 'admin',
            email: 'admin@sorour.com',
            fullName: 'Admin User',
            role: 'ADMIN',
            isActive: true,
          ),
        ));

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockStepConfigNotifier extends StateNotifier<StepConfigState> implements StepConfigNotifier {
  _MockStepConfigNotifier(List<StepConfigModel> configs)
      : super(StepConfigState(configs: configs, isLoading: false));

  @override
  Future<void> fetchConfigs() async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockPurchaseOrdersNotifier extends PurchaseOrdersNotifier {
  _MockPurchaseOrdersNotifier(Ref ref, List<PurchaseOrderModel> orders)
      : super(_createFakeDio(), ref) {
    state = PurchaseOrdersState(purchaseOrders: orders, isLoading: false);
  }

  @override
  Future<void> fetchPurchaseOrders() async {}
}

class _MockImportFilesNotifier extends ImportFilesNotifier {
  final List<ImportFileModel> files;
  _MockImportFilesNotifier(this.files) : super(_createFakeDio()) {
    state = AsyncValue.data(files);
  }

  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {
    state = AsyncValue.data(files);
  }
}

class _MockShippingScenariosNotifier extends ShippingScenariosNotifier {
  _MockShippingScenariosNotifier(List<ShippingEvaluationModel> sessions)
      : super(_createFakeDio()) {
    state = ShippingScenariosState(sessions: sessions, isLoading: false);
  }

  @override
  Future<void> fetchSessions() async {}
}

class _MockFreightBookingNotifier extends FreightBookingNotifier {
  final List<ShipmentBookingModel> items;
  _MockFreightBookingNotifier(this.items) : super(_createFakeDio()) {
    state = AsyncValue.data(items);
  }

  @override
  Future<void> fetchBookings({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
    int skip = 0,
    int limit = 200,
  }) async {
    state = AsyncValue.data(items);
  }
}

class _MockVesselTrackingNotifier extends VesselTrackingRadarNotifier {
  final LiveRadarOverviewModel overview;
  _MockVesselTrackingNotifier(this.overview) : super(_createFakeDio()) {
    state = AsyncValue.data(overview);
  }

  @override
  Future<void> fetchRadarOverview() async {
    state = AsyncValue.data(overview);
  }
}

ImportFileModel _sampleFile(int idx) => ImportFileModel(
      importFileId: idx,
      importFileCode: 'IMP-2026-000$idx',
      customFileNumber: 'خط إنتاج PET رقم $idx - شركة سرور للتجارة الدولية',
      companyId: 1,
      companyName: 'شركة سرور للتصنيع والاستيراد',
      supplierId: 1,
      supplierName: 'Shanghai Acoustic Panels Industrial Co., Ltd',
      projectNames: 'مشروع التوسعات المركزية',
      shipmentMode: 'Sea FCL',
      incotermCode: 'FOB',
      estimatedCost: 42500.0 + idx * 1000,
      requiredEta: '2026-12-20',
      cargoReadyDate: '2026-11-15',
      portOfLoading: 'Shanghai Port',
      portOfDischarge: 'Alexandria Port',
      bookingNo: 'WHL-BK-2026-$idx',
      vesselName: 'MSC OSCAR V.$idx',
      blNumber: 'WHL-SHA-2026-900$idx',
      acidNumber: '528153439102581001$idx',
      form4No: 'F4-2026-$idx',
      swiftNo: 'SWF-2026-$idx',
      form46No: 'F46-2026-$idx',
      customsReleasePermitNo: 'REL-2026-$idx',
      status: 'In Progress',
      owner: 'Kamal',
      currentModule: 'STEP_08_BL',
      currentStage: 'Phase 3',
      progressPercent: 55.0,
      nextAction: 'Review Draft B/L',
      createdAt: '2026-11-01T10:00:00Z',
      updatedAt: '2026-12-01T10:00:00Z',
    );

PurchaseOrderModel _samplePo(int idx) => PurchaseOrderModel(
      poId: idx,
      poNumber: 'PO-2026-000$idx',
      poReference: 'توريد ألواح عزل صوتي PET رقم $idx',
      proformaInvoiceNumber: 'PI-2026-00$idx',
      importFileId: 1,
      importFileCode: 'IMP-2026-0001',
      projectId: 1,
      projectName: 'مشروع التوسعات',
      companyId: 1,
      companyName: 'شركة سرور للتجارة',
      supplierId: 1,
      supplierName: 'Shanghai Acoustic Panels Co.',
      incotermId: 1,
      incotermCode: 'FOB',
      currencyId: 1,
      currencyCode: 'USD',
      orderDate: DateTime(2026, 10, 15),
      totalAmountFob: 39820.0 + idx * 500,
      totalCbm: 48.5,
      totalGrossWeightKg: 12840.0,
      status: idx.isEven ? 'Approved' : 'Draft',
      totalShippedQuantity: 500,
      remainingBalanceQuantity: 500,
    );

ShippingScenarioItemModel _sampleScenarioItem(int idx) => ShippingScenarioItemModel(
      itemId: idx,
      providerName: 'MSC Mediterranean Shipping Co. #$idx',
      customsBrokerName: 'مكتب نبيل نصيف للتخليص',
      vesselName: 'MSC OSCAR',
      voyageNumber: '2608W-$idx',
      polName: 'Shanghai',
      podName: 'Alexandria',
      sailingDate: '2026-11-20',
      estimatedArrivalDate: '2026-12-12',
      freeTimeDays: 21,
      quotationCurrency: 'USD',
      totalQuotationAmount: 3200.0 + idx * 150,
      expectedTotalDaysToWarehouse: 34 + idx,
      expectedWarehouseArrivalDate: '2026-12-25',
      isRecommended: idx == 0,
      riskLevel: idx.isEven ? 'Low' : 'Medium',
    );

ShipmentTrackingModel _sampleTracking(int idx) => ShipmentTrackingModel(
      trackingId: idx,
      trackingCode: 'TRK-2026-00$idx',
      importFileId: idx,
      bookingId: 100 + idx,
      vesselId: 10 + idx,
      importFileCode: 'IMP-2026-000$idx',
      blNumber: 'MEDU90012$idx',
      projectName: 'مشروع خط الإنتاج الجديد والتوريدات المركزية',
      shippingLineName: 'Maersk Line Egypt',
      vesselName: 'MAERSK EINDHOVEN',
      polPortCode: 'CNSHA',
      polPortName: 'Shanghai Port',
      podPortCode: 'EGALY',
      podPortName: 'Alexandria Port',
      trackingMilestone: 'In-Transit Suez Canal Approach',
      currentLocationStatus: 'شرق بورسعيد — اقتراب قناة السويس',
      voyageProgressPct: 68.0,
      delayHours: idx.isEven ? 72.0 : 0.0,
      delaySeverity: idx.isEven ? 'Medium' : 'None',
      estimatedArrival: DateTime(2026, 12, 22),
      baselinePodEta: DateTime(2026, 12, 19),
      lastFollowUpDate: DateTime(2026, 12, 5, 10, 30),
      nextFollowUpDate: DateTime(2026, 12, 8, 10, 30),
      routeWaypoints: const [],
    );

LogisticsRule _sampleRule(int idx) => LogisticsRule(
      id: idx,
      ruleKey: 'FREE_DAYS_MINIMUM_SLA_$idx',
      ruleNameAr: 'الحد الأدنى لفترة السماح بالميناء المصري لمجموعة الحاويات رقم $idx',
      ruleNameEn: 'Minimum Port Free Days SLA #$idx',
      valueUnit: 'DAYS',
      conservativeDefault: '14',
      verifiedValue: idx.isEven ? '21' : null,
      verificationStatus: idx.isEven ? 'VERIFIED' : 'UNVERIFIED',
      enforcementLevel: idx.isEven ? 'BLOCKING' : 'WARNING',
      safetyGuardTriggered: idx.isOdd,
      sourceRef: 'القرار الوزاري رقم 43 لسنة 2016 ولائحة هيئة ميناء الإسكندرية التنفيذية',
    );

List<Override> _baseOverrides({
  DisplayDensityMode density = DisplayDensityMode.comfortable,
  Locale locale = const Locale('ar'),
  List<PurchaseOrderModel>? pos,
  List<ImportFileModel>? files,
  List<LogisticsRule>? rules,
  List<ShippingEvaluationModel>? scenarios,
  List<ShipmentTrackingModel>? trackingShipments,
}) {
  final fakeDio = _createFakeDio();
  final sampleFiles = files ?? [_sampleFile(1), _sampleFile(2)];
  final samplePos = pos ?? [_samplePo(1), _samplePo(2)];
  final sampleScenarios = scenarios ??
      [
        ShippingEvaluationModel(
          sessionId: 1,
          sessionCode: 'SCN-2026-0001',
          title: 'دراسة نولون شحن ألواح العزل الصوتي من شنغهاي إلى الإسكندرية',
          importFileId: 1,
          importFileCode: 'IMP-2026-0001',
          cargoReadyDate: '2026-11-15',
          pickUpAddress: 'Shanghai Industrial District, China',
          items: List.generate(6, _sampleScenarioItem),
          avgExpectedTransitDays: 35.0,
          avgExpectedWarehouseArrivalDate: '2026-12-25',
          recommendedScenarioProvider: 'MSC',
        ),
      ];
  final trackingList = trackingShipments ?? [_sampleTracking(1), _sampleTracking(2)];

  return [
    dioProvider.overrideWithValue(fakeDio),
    displayDensityProvider.overrideWith((ref) => _FixedDensityNotifier(density)),
    localeProvider.overrideWith((ref) => _FixedLocaleNotifier(locale)),
    authProvider.overrideWith((ref) => _MockAuthNotifier()),
    purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier(ref, samplePos)),
    importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier(sampleFiles)),
    shippingScenariosProvider.overrideWith((ref) => _MockShippingScenariosNotifier(sampleScenarios)),
    freightBookingProvider.overrideWith((ref) => _MockFreightBookingNotifier(const [])),
    logisticsRulesProvider.overrideWith((ref) async => rules ?? [_sampleRule(1), _sampleRule(2)]),
    vesselTrackingRadarProvider.overrideWith(
      (ref) => _MockVesselTrackingNotifier(
        LiveRadarOverviewModel(
          totalActiveShipments: trackingList.length,
          underwayCount: trackingList.length,
          approachingPortCount: 0,
          inPortCount: 0,
          delayedCount: 1,
          onTimeCount: 1,
          shipments: trackingList,
        ),
      ),
    ),
    stepConfigProvider.overrideWith(
      (ref) => _MockStepConfigNotifier(const [
        StepConfigModel(
          id: 1,
          stepCode: 'STEP_01',
          stepNameAr: 'مفاضلة عروض النولون',
          stepNameEn: 'Freight Scenarios',
          phaseId: 1,
          skipPolicy: 'single_approval',
          supportsPendingReference: true,
          reasonCategories: ['Urgent'],
          approverRoles: ['MANAGER'],
          lastModifiedBy: 'admin',
          lastModifiedAt: '2026-12-01',
        ),
      ]),
    ),
    logisticsInvoicesListProvider.overrideWith((ref) async => const []),
    paymentVouchersListProvider.overrideWith((ref) async => const []),
    clearanceAdvancesListProvider.overrideWith((ref) async => const []),
    insurancePoliciesListProvider.overrideWith((ref) async => const []),
  ];
}

Future<void> _pumpAtViewport(
  WidgetTester tester, {
  required Size size,
  required Widget child,
  List<Override> overrides = const [],
  Locale locale = const Locale('ar'),
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);

  await tester.pumpWidget(
    ProviderScope(
      key: UniqueKey(),
      overrides: overrides,
      child: MaterialApp(
        theme: AppTheme.lightTheme,
        locale: locale,
        supportedLocales: AppLocales.supportedLocales,
        localizationsDelegates: AppLocales.localizationsDelegates,
        home: AppLocalizationsProvider(
          locale: locale,
          child: Directionality(
            textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
            child: child,
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const viewports = <Size>[
    Size(1024, 600),
    Size(1366, 768),
  ];

  group('E4-T4 Responsive & Density Tests (1024x600 & 1366x768)', () {
    for (final size in viewports) {
      final tag = '${size.width.toInt()}x${size.height.toInt()}';

      testWidgets('[$tag] PurchaseOrdersScreen + PoTableView render without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const PurchaseOrdersScreen(),
        );
        expect(find.byType(PoTableView), findsOneWidget);
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] ImportFiles report/timeline tables render without overflow', (tester) async {
        final files = [_sampleFile(1), _sampleFile(2)];
        final pos = [_samplePo(1), _samplePo(2)];

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(files: files, pos: pos),
          child: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  MasterReportDocumentsCard(
                    displayFiles: files,
                    totalFiles: files.length,
                    isDark: false,
                    onFileTapped: (_) {},
                    onTimelineRadarTapped: (_) {},
                  ),
                  MasterReportFinancialsCard(
                    displayFiles: files,
                    allPOs: pos,
                    isDark: false,
                    onSmartReference: (_, __) {},
                    onVisualLoadPlan: (_, __, ___, ____) {},
                  ),
                  ImportFilesTimelineMatrixSection(files: files, targetFile: files.first),
                  TimelineMatrixSection(files: files, isDarkDialog: false, isAr: true),
                  MasterReportCarrierTrackingMatrixCard(
                    displayFiles: files,
                    isDark: false,
                  ),
                ],
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] LifecycleBoard tables & StepConfigManagementScreen render without overflow', (tester) async {
        final shipments = List.generate(
          8,
          (i) => ShipmentStageCardModel(
            importFileCode: 'IMP-2026-000${i + 1}',
            companyName: 'شركة سرور',
            supplierName: 'Shanghai Supplier $i',
            stepCode: 'STEP_0${(i % 8) + 1}',
            stepNameEn: 'Step ${i + 1}',
            stepNameAr: 'المرحلة التشغيلية ${i + 1}',
            status: i == 0 ? 'On-Hold' : 'In-Progress',
            estimatedCost: 25000,
            estimatedCostCurrency: 'USD',
          ),
        );
        final radarItems = List.generate(
          8,
          (i) => LiveLogisticsTrackingItemModel(
            importFileId: i + 1,
            importFileCode: 'IMP-2026-000${i + 1}',
            companyName: 'شركة سرور',
            supplierName: 'Shanghai Supplier $i',
            arrivalStatus: 'In-Transit',
            demurrageStatus: 'Safe',
            usedFreeDays: 2,
            accumulatedDemurrageFx: 0,
            accumulatedDemurrageEgp: 0,
            sampleTestStatus: 'Passed',
            docReadinessPercent: 85,
            verifiedDocumentsCount: 5,
            totalRequiredDocuments: 6,
            missingDocuments: const ['COO'],
            operationalHealthScore: '85',
            currentStepCode: 'STEP_08_BL',
            currentStepNameAr: 'مراجعة البوليصة',
            currentStepNameEn: 'Draft BL Review',
            nextAction: 'Approve BL',
          ),
        );

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const StepConfigManagementScreen(),
        );
        expect(tester.takeException(), isNull);

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Scaffold(
            body: SizedBox(
              height: 460,
              child: KanbanShipmentsTable(
                shipments: shipments,
                phases: const [],
                allImportFiles: [_sampleFile(1)],
                trackingMap: const {},
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Scaffold(
            body: SizedBox(
              height: 460,
              child: RadarDataTable(
                items: radarItems,
                allImportFiles: [_sampleFile(1)],
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] ComprehensiveReport tables & screen render without overflow', (tester) async {
        final wh = WarehouseReceivingModel(
          receivingId: 1,
          grnCode: 'GRN-2026-0001',
          importFileId: 1,
          warehouseName: 'المخزن الرئيسي بالعاشر من رمضان - صالة رقم 2',
          arrivalDatetime: '2026-12-01 10:00',
          inspectorName: 'أحمد كمال - مهندس الجودة والاستلام',
          createdAt: '2026-12-01T10:00:00Z',
          updatedAt: '2026-12-01T10:00:00Z',
          totalInvoicedQty: 1800,
          totalAcceptedQty: 1790,
          totalShortageQty: 5,
          totalDamagedQty: 5,
          grnItems: [
            GrnItemModel(
              itemCode: 'PET-PANEL-3920-WIDE-CODE-001',
              itemName: 'ألواح عزل صوتي PET عالية الكثافة مقاس 2440×1220 مم',
              invoicedQty: 1800,
              acceptedQty: 1790,
              shortageQty: 5,
              damagedQty: 5,
            ),
          ],
        );

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  ReportWarehouseSection(state: AsyncValue.data([wh])),
                  const SizedBox(
                    height: 260,
                    child: MilestonesTableTab(
                      milestones: [
                        MilestoneAuditItemModel(
                          seq: 1,
                          code: 'STEP_01',
                          nameAr: 'مفاضلة النولون',
                          nameEn: 'Freight Scenarios',
                          phaseNumber: 1,
                          plannedDate: '2026-10-01',
                          actualDate: '2026-10-01',
                          status: 'COMPLETED',
                          isCriticalWatchpoint: true,
                        ),
                      ],
                      isDark: false,
                    ),
                  ),
                  const SizedBox(
                    height: 260,
                    child: VesselTrackingTab(
                      pulses: [
                        VesselTrackingPulseItemModel(
                          updateSeq: 1,
                          trackingDate: '2026-12-01 09:00',
                          vesselLocation: 'Port Said East',
                          currentEta: '2026-12-05',
                          delayDays: 2,
                          remarks: 'Normal transit',
                        ),
                      ],
                      isDark: false,
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const ImportFileComprehensiveReportScreen(),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] ShippingScenarios screen, evaluator table & saved table render without overflow', (tester) async {
        final items = List.generate(7, _sampleScenarioItem);
        final calculated = items.asMap().entries.map((e) => <String, dynamic>{
              'index': e.key,
              'item': e.value,
              'vesselLeadTime': 22,
              'expectedWhDate': e.value.expectedWarehouseArrivalDate,
              'totalDays': e.value.expectedTotalDaysToWarehouse,
            }).toList();

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  ScenarioEvaluatorCarrierTable(
                    items: items,
                    calculatedScenarios: calculated,
                    expandedQuotes: const {},
                    editingSessionId: 1,
                    editFormVersion: 1,
                    onAddCarrierOption: () {},
                    onToggleExpanded: (_) {},
                    onUpdateItem: (_, __) {},
                    onCloneOption: (_) {},
                    onDeleteOption: (_) {},
                    partnersList: const [],
                    portsList: const [],
                    currenciesList: const [],
                  ),
                  ShippingScenariosDataTable(
                    sessions: [
                      ShippingEvaluationModel(
                        sessionId: 1,
                        sessionCode: 'SCN-2026-0001',
                        title: 'دراسة نولون شحن رئيسية',
                        cargoReadyDate: '2026-11-15',
                        pickUpAddress: 'Shanghai',
                        items: items,
                        avgExpectedTransitDays: 35,
                        avgExpectedWarehouseArrivalDate: '2026-12-25',
                        recommendedScenarioProvider: 'MSC',
                      ),
                    ],
                    importFiles: [_sampleFile(1)],
                    onView: (_) {},
                    onEdit: (_) {},
                    onClone: (_) {},
                    onPrint: (_) {},
                    onDeleteOrRestore: (_) {},
                  ),
                ],
              ),
            ),
          ),
        );
        expect(tester.takeException(), isNull);

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const ShippingScenariosScreen(),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] ShippingSessionDetailsDialog renders without overflow', (tester) async {
        final session = ShippingEvaluationModel(
          sessionId: 1,
          sessionCode: 'SCN-2026-0001',
          title: 'دراسة شحن الحاويات',
          importFileId: 1,
          importFileCode: 'IMP-2026-0001',
          cargoReadyDate: '2026-11-15',
          pickUpAddress: 'Shanghai',
          items: List.generate(3, _sampleScenarioItem),
        );
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Builder(
            builder: (context) => Scaffold(
              body: Center(
                child: ElevatedButton(
                  onPressed: () => ShippingSessionDetailsDialog.show(context, session, [_sampleFile(1)]),
                  child: const Text('Open'),
                ),
              ),
            ),
          ),
        );
        await tester.tap(find.text('Open'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] FreightBookingScreen renders without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const FreightBookingScreen(),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] FreightQuotationsScreen & ComparisonScreen/Table render without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const FreightQuotationsScreen(),
        );
        expect(tester.takeException(), isNull);

        final quotes = List.generate(
          4,
          (i) => {
            'quotation_id': i + 1,
            'provider_name': 'Maersk Line International #$i',
            'total_cost': 3100 + i * 150,
            'ocean_freight_cost': 2600 + i * 100,
            'local_charges_cost': 500 + i * 50,
            'currency_code': 'USD',
            'transit_days': 22 + i,
            'sailing_date': '2026-11-20',
            'estimated_arrival_date': '2026-12-12',
            'remarks': 'Standard 21 free days included at Alexandria Port',
          },
        );
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: Scaffold(
            body: FreightQuotationsComparisonTable(
              quotations: quotes,
              selectedQuotationId: 1,
              onSelectQuotation: (_) {},
            ),
          ),
        );
        expect(tester.takeException(), isNull);

        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const FreightQuotationsComparisonScreen(),
        );
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] LogisticsRulesScreen & LogisticsRulesTable render without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const LogisticsRulesScreen(),
        );
        expect(find.byType(LogisticsRulesTable), findsOneWidget);
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] LogisticsInvoicesScreen renders without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const LogisticsInvoicesScreen(),
        );
        expect(find.byType(TabBar), findsOneWidget);
        expect(tester.takeException(), isNull);
      });

      testWidgets('[$tag] VesselTrackingRadarScreen & PeriodicShipmentTrackingTable (incl. selected drawer) render without overflow', (tester) async {
        await _pumpAtViewport(
          tester,
          size: size,
          overrides: _baseOverrides(),
          child: const VesselTrackingRadarScreen(),
        );
        expect(find.byType(PeriodicShipmentTrackingTable), findsOneWidget);
        expect(tester.takeException(), isNull);

        // Tap a row to open SlidingTelemetryDrawer (460px) on narrow 1024x600 too
        await tester.tap(find.text('IMP-2026-0001').first);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('displayDensityProvider updates table row/heading heights across E4-T4 tables', (tester) async {
      final rules = [_sampleRule(1)];
      final files = [_sampleFile(1)];

      await _pumpAtViewport(
        tester,
        size: const Size(1366, 768),
        overrides: _baseOverrides(density: DisplayDensityMode.comfortable, rules: rules, files: files),
        child: Scaffold(
          body: Column(
            children: [
              Expanded(child: LogisticsRulesTable(rules: rules)),
              Expanded(
                child: PoTableView(
                  orders: [_samplePo(1)],
                  onView: (_) {},
                  onEdit: (_) {},
                  onClone: (_) {},
                  onBalanceLedger: (_) {},
                  onPartialShipment: (_) {},
                  onToggleActive: (_) {},
                  onPrint: (_) {},
                ),
              ),
            ],
          ),
        ),
      );
      final comfortableDataTable = tester.widget<DataTable>(find.byType(DataTable).first);
      final comfortableEnterprise = tester.widget<EnterpriseDataTable<PurchaseOrderModel>>(
        find.byType(EnterpriseDataTable<PurchaseOrderModel>),
      );

      expect(comfortableDataTable.headingRowHeight, DisplayDensityMode.comfortable.tableHeadingHeight);
      expect(comfortableDataTable.dataRowMinHeight, DisplayDensityMode.comfortable.tableRowHeight);
      expect(comfortableEnterprise.headerHeight, DisplayDensityMode.comfortable.headerHeight);
      expect(comfortableEnterprise.rowHeight, greaterThanOrEqualTo(DisplayDensityMode.comfortable.rowHeight));

      await _pumpAtViewport(
        tester,
        size: const Size(1366, 768),
        overrides: _baseOverrides(density: DisplayDensityMode.ultraCompact, rules: rules, files: files),
        child: Scaffold(
          body: Column(
            children: [
              Expanded(child: LogisticsRulesTable(rules: rules)),
              Expanded(
                child: PoTableView(
                  orders: [_samplePo(1)],
                  onView: (_) {},
                  onEdit: (_) {},
                  onClone: (_) {},
                  onBalanceLedger: (_) {},
                  onPartialShipment: (_) {},
                  onToggleActive: (_) {},
                  onPrint: (_) {},
                ),
              ),
            ],
          ),
        ),
      );
      final ultraDataTable = tester.widget<DataTable>(find.byType(DataTable).first);
      final ultraEnterprise = tester.widget<EnterpriseDataTable<PurchaseOrderModel>>(
        find.byType(EnterpriseDataTable<PurchaseOrderModel>),
      );

      expect(ultraDataTable.headingRowHeight, DisplayDensityMode.ultraCompact.tableHeadingHeight);
      expect(ultraDataTable.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
      expect(ultraEnterprise.headerHeight, DisplayDensityMode.ultraCompact.headerHeight);
      expect(ultraEnterprise.rowHeight, lessThan(comfortableEnterprise.rowHeight));
    });

    testWidgets('displayDensityProvider updates remaining E4-T4 tables and screens', (tester) async {
      final files = [_sampleFile(1)];
      final pos = [_samplePo(1)];
      final shipments = [_sampleTracking(1)];

      await _pumpAtViewport(
        tester,
        size: const Size(1366, 768),
        overrides: _baseOverrides(density: DisplayDensityMode.ultraCompact, files: files, pos: pos, trackingShipments: shipments),
        child: Scaffold(
          body: SingleChildScrollView(
            child: Column(
              children: [
                MasterReportDocumentsCard(
                  displayFiles: files,
                  totalFiles: 1,
                  isDark: false,
                  onFileTapped: (_) {},
                  onTimelineRadarTapped: (_) {},
                ),
                MasterReportFinancialsCard(
                  displayFiles: files,
                  allPOs: pos,
                  isDark: false,
                  onSmartReference: (_, __) {},
                  onVisualLoadPlan: (_, __, ___, ____) {},
                ),
                ImportFilesTimelineMatrixSection(files: files, targetFile: files.first),
                TimelineMatrixSection(files: files, isDarkDialog: false, isAr: true),
                MasterReportCarrierTrackingMatrixCard(displayFiles: files, isDark: false),
                PeriodicShipmentTrackingTable(
                  shipments: shipments,
                  onRecordFollowUp: (_) async {},
                  onConfirmArrival: (_) async {},
                ),
              ],
            ),
          ),
        ),
      );

      final tables = tester.widgetList<DataTable>(find.byType(DataTable)).toList();
      expect(tables.length, 6);
      for (final t in tables) {
        expect(t.headingRowHeight, DisplayDensityMode.ultraCompact.tableHeadingHeight);
        expect(t.dataRowMinHeight, DisplayDensityMode.ultraCompact.tableRowHeight);
      }
    });
  });
}
