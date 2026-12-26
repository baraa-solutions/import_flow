import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/import_documentation/screens/customs_declaration46_screen.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';

class _MockImportFilesNotifier extends ImportFilesNotifier {
  final List<ImportFileModel> initialFiles;
  _MockImportFilesNotifier(this.initialFiles) : super(Dio()) {
    state = AsyncValue.data(initialFiles);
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
    state = AsyncValue.data(initialFiles);
  }
}

class _MockCustomsTariffNotifier extends CustomsTariffNotifier {
  final List<CustomsTariffModel> initialTariffs;
  _MockCustomsTariffNotifier(this.initialTariffs)
      : super(ref: _FakeRef(), showInactive: false, search: '', dio: Dio()) {
    state = AsyncValue.data(initialTariffs);
  }

  @override
  Future<void> fetchTariffs() async {
    state = AsyncValue.data(initialTariffs);
  }
}

class _MockPurchaseOrdersNotifier extends StateNotifier<PurchaseOrdersState> implements PurchaseOrdersNotifier {
  final List<PurchaseOrderModel> initialPOs;
  _MockPurchaseOrdersNotifier(this.initialPOs) : super(PurchaseOrdersState(purchaseOrders: initialPOs));

  @override
  Future<void> fetchPurchaseOrders() async {
    state = state.copyWith(purchaseOrders: initialPOs, isLoading: false);
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockCurrenciesNotifier extends CurrenciesNotifier {
  final List<CurrencyModel> initial;
  _MockCurrenciesNotifier(this.initial) : super(Dio()) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {
    state = AsyncValue.data(initial);
  }
}

/// Customs rates by day: the backend `as_of_date` history (Trello MzO3XGmf / H10).
class _DatedCurrenciesNotifier extends _MockCurrenciesNotifier {
  final Map<String, double> ratesByDay;
  final List<DateTime?> requestedDays = [];
  _DatedCurrenciesNotifier(super.initial, this.ratesByDay);

  @override
  Future<double?> fetchCustomsExchangeRate({required String currencyCode, DateTime? onDate}) async {
    requestedDays.add(onDate);
    return ratesByDay[onDate?.toIso8601String().substring(0, 10)];
  }
}

/// A PO linked to [fileId] whose single line carries [hsCode].
PurchaseOrderModel _poWithHs(int fileId, String hsCode) => PurchaseOrderModel.fromJson({
      'po_id': 1,
      'po_number': 'PO-1',
      'import_file_id': fileId,
      'items': [
        {'item_id': 1, 'po_id': 1, 'hs_code': hsCode, 'quantity': 1, 'unit_price': 1},
      ],
    });

CurrencyModel _currency(String code, double? customsRate) => CurrencyModel(
      currencyCode: code,
      currencyName: code,
      currencySymbol: code,
      latestCustomsRate: customsRate,
    );

ImportFileModel _simpleFile(int id, String code, String supplier) => ImportFileModel(
      importFileId: id,
      importFileCode: code,
      companyName: 'Company 1',
      supplierName: supplier,
      currentModule: 'Customs Clearance',
      currentStage: 'Declaration 46',
      nextAction: 'Submit Form 46',
      createdAt: '2026-08-20T00:00:00Z',
      updatedAt: '2026-08-20T00:00:00Z',
    );

class _FakeRef implements Ref {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _MockCustomsClearanceNotifier extends CustomsClearanceNotifier {
  final List<Map<String, dynamic>> registeredCalls = [];
  bool shouldThrow = false;
  String? errorMessage;

  _MockCustomsClearanceNotifier({List<CustomsClearanceModel> initial = const []})
      : super(Dio(), ref: _FakeRef()) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchRecords({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search, int skip = 0, int limit = 200}) async {
    // no-op
  }

  @override
  Future<CustomsClearanceModel?> registerDeclaration46(Map<String, dynamic> payload) async {
    registeredCalls.add(payload);
    if (shouldThrow) {
      throw DioException(
        requestOptions: RequestOptions(path: '/customs-clearance/register-declaration-46'),
        response: Response(
          requestOptions: RequestOptions(path: '/customs-clearance/register-declaration-46'),
          statusCode: 400,
          data: {'detail': errorMessage ?? 'صلاحية رقم القيد المسبق منتهية'},
        ),
      );
    }
    return null;
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('CustomsDeclaration46Screen Auto-Population & Compliance Tests', () {
    testWidgets('Renders and auto-populates ACID, Form 4, B/L, Duties, Exemption, and Approvals on file selection', (tester) async {
      final mockFile = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        portOfLoading: 'Genoa Port (IT)',
        acidNumber: '8912345678901234567',
        form4No: 'F4-BNK-99881',
        customFileNumber: 'MEDUST-IT-0099',
        estimatedCost: 10000.0,
        estimatedCostCurrency: 'USD',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 60.0,
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [
          InvoiceItemModel(invoiceNo: 'INV-IT-01', amount: 10000.0, currency: 'USD'),
        ],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      final mockTariff = CustomsTariffModel(
        tariffId: 1,
        hsCode: '8471.30.00',
        hsDescription: 'آلات معالجة البيانات المحمولة الرقمية',
        customsDutyRate: 0.0, // 0% European Exemption
        vatRate: 14.0,
        scheduleTaxRate: 0.0,
        developmentFeeRate: 0.0,
        importFeeRate: 0.0,
        customsServiceFeeRate: 1.0,
        requiresCoo: true,
        requiresInspection: true,
        requiresAcid: true,
        regulatoryAuthority: 'الهيئة العامة للرقابة على الصادرات والواردات (GOEIC)',
        priorApprovalNote: 'مطابقة قياسية وفحص مستندي',
        effectiveFrom: DateTime(2026, 1, 1),
        isActive: true,
        createdAt: DateTime(2026, 1, 1),
        updatedAt: DateTime(2026, 1, 1),
      );

      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([mockTariff])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([_poWithHs(5, '8471.30.00')])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([_currency('USD', 48.5)])),
          ],
          child: const MaterialApp(
          locale: Locale('ar'),
          home: AppLocalizationsProvider(
            locale: Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: Scaffold(
                body: CustomsDeclaration46Screen(
                  initialSubTab: 0,
                  initialImportFileId: 5,
                ),
              ),
            ),
          ),
        ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      // 1. Verify Declaration 46 Screen header and attributes
      expect(find.textContaining('الإقرار الجمركي المبدئي وشهادة 46 ك.م'), findsOneWidget);
      expect(find.text('8912345678901234567'), findsOneWidget); // ACID
      expect(find.text('F4-BNK-99881'), findsOneWidget); // Form 4
      expect(find.text('MEDUST-IT-0099'), findsOneWidget); // B/L Number

      // 2. Verify Exemption & Trade Agreement Card
      expect(find.textContaining('اتفاقية الشراكة المصرية الأوروبية'), findsOneWidget);
      expect(find.textContaining('تقديم شهادة المنشأ الأوروبية'), findsOneWidget);

      // 3. Verify Regulatory Approvals & Inspections Board
      expect(find.textContaining('الهيئة العامة للرقابة على الصادرات والواردات'), findsOneWidget);
      expect(find.textContaining('العروض والموافقات المطلوبة والاشتراطات الرقابية'), findsOneWidget);
    });

    testWidgets('Study figures use the customs FX rate of the declaration date, not the latest rate', (tester) async {
      final datedFile = ImportFileModel.fromJson({
        'import_file_id': 7,
        'import_file_code': 'IMP-2026-0007',
        'company_name': 'Al-Sorour Logistics',
        'supplier_name': 'Milano Industrial SpA',
        'current_module': 'Customs Clearance',
        'current_stage': 'Declaration 46',
        'next_action': 'Submit Form 46',
        'form46_date': '2026-03-01',
        'invoices_data': [
          {'invoice_no': 'INV-1', 'amount': 1000.0, 'currency': 'USD'},
        ],
        'created_at': '2026-03-01T00:00:00Z',
        'updated_at': '2026-03-01T00:00:00Z',
      });
      final tariff = CustomsTariffModel(
        tariffId: 1,
        hsCode: '8471.30.00',
        hsDescription: 'Laptops',
        customsDutyRate: 10.0,
        vatRate: 14.0,
        scheduleTaxRate: 0.0,
        developmentFeeRate: 0.0,
        importFeeRate: 0.0,
        customsServiceFeeRate: 1.0,
        requiresCoo: false,
        requiresInspection: false,
        requiresAcid: true,
        effectiveFrom: DateTime(2026, 1, 1),
        isActive: true,
        createdAt: DateTime(2026, 1, 1),
        updatedAt: DateTime(2026, 1, 1),
      );
      final currencies = _DatedCurrenciesNotifier([_currency('USD', 48.5)], {'2026-03-01': 49.0});

      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([datedFile])),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([tariff])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([_poWithHs(7, '8471.30.00')])),
            currenciesProvider.overrideWith((ref) => currencies),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(initialSubTab: 0, initialImportFileId: 7),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      expect(currencies.requestedDays, contains(DateTime(2026, 3, 1)));
      expect(find.text('49.0000'), findsWidgets);
      expect(find.text('48.5000'), findsNothing);
    });

    testWidgets('Screen 24: Renders SubTab 1 Registry, KPI cards, and opens Tariff Assessment dialog', (tester) async {
      final mockFile = ImportFileModel(
        importFileId: 7,
        importFileCode: 'FILE-2026-007',
        companyId: 1,
        companyName: 'الشركة الهندسية للصناعات المتطورة',
        supplierId: 10,
        supplierName: 'Siemens Industrial Automation AG',
        shipmentMode: 'FCL',
        incotermCode: 'CIF',
        priority: 'Normal',
        shipmentCategory: 'Industrial Machinery',
        estimatedCost: 20000.0,
        estimatedCostCurrency: 'EUR',
        portOfLoading: 'IT-GOA',
        portOfDischarge: 'EG-ALX',
        acidNumber: '8912345678901234567',
        form4No: 'F4-BNK-99881',
        customFileNumber: 'MEDUST-IT-0099',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 60.0,
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [
          InvoiceItemModel(
            invoiceNo: 'INV-2026-007',
            amount: 20000.0,
            currency: 'EUR',
            date: '2026-02-15',
          ),
        ],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      final mockTariff = CustomsTariffModel(
        tariffId: 1,
        hsCode: '8471.30.00',
        hsDescription: 'آلات معالجة معلومات ذاتية محمولة',
        customsDutyRate: 5.0,
        vatRate: 14.0,
        developmentFeeRate: 0.0,
        scheduleTaxRate: 0.0,
        importFeeRate: 0.0,
        customsServiceFeeRate: 1.0,
        requiresInspection: true,
        requiresCoo: true,
        requiresAcid: true,
        regulatoryAuthority: 'الهيئة العامة للرقابة على الصادرات والواردات',
        priorApprovalNote: 'مطابقة قياسية وفحص مستندي',
        effectiveFrom: DateTime(2026, 1, 1),
        isActive: true,
        createdAt: DateTime(2026, 1, 1),
        updatedAt: DateTime(2026, 1, 1),
      );

      final mockClearance = CustomsClearanceModel(
        customsClearanceId: 1,
        clearanceCode: 'CC-001',
        importFileId: 7,
        declaration46No: '46-ALX-FILE-2026-007',
        declaration46Date: '2026-08-25T00:00:00',
        customsOfficeName: 'جمرك الإسكندرية',
        channelType: 'Yellow',
        status: 'Under Customs Clearance',
        totalDutyPayable: 12500.0,
        createdAt: '2026-08-25T00:00:00Z',
        updatedAt: '2026-08-25T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsClearanceProvider.overrideWith((ref) => _MockCustomsClearanceNotifier(initial: [mockClearance])),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([mockTariff])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([_poWithHs(7, '8471.30.00')])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([_currency('EUR', 55.0)])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 1,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      // 1. Verify SubTab 1 KPI Metrics Cards
      expect(find.text('إجمالي الإقرارات'), findsOneWidget);
      expect(find.text('إجمالي الضرائب والرسوم'), findsOneWidget);
      expect(find.text('إجمالي الرسوم التقديرية'), findsOneWidget);
      expect(find.text('إعفاءات الشراكة الأوروبية'), findsOneWidget);

      // 2. Verify Registry Table Columns and Data
      expect(find.text('46-ALX-FILE-2026-007'), findsOneWidget);
      expect(find.text('Siemens Industrial Automation AG'), findsOneWidget);

      // 3. Verify Assessment Action Button and Tap to Open Dialog
      final assessmentBtn = find.byTooltip('معاينة التقييم الجمركي وبنود التعريفة');
      expect(assessmentBtn, findsOneWidget);
      await tester.ensureVisible(assessmentBtn);
      await tester.pumpAndSettle();
      await tester.tap(assessmentBtn);
      await tester.pumpAndSettle();

      // 4. Verify Assessment Dialog Content
      expect(find.text('التقييم الجمركي وبنود التعريفة — شهادة 46 ك.م'), findsOneWidget);
      expect(find.textContaining('8471.30.00'), findsWidgets);
      expect(find.text('تفصيل وعاء القيمة للأغراض الجمركية (سيف)'), findsOneWidget);
      expect(find.text('جدول الضرائب والرسوم الجمركية المقررة'), findsOneWidget);
      expect(find.text('بيانات الشحنة والإقرار الجمركي'), findsOneWidget);
    });

    testWidgets('FE06-T02: given 3 import files and 1 clearance record with declaration_46_no=46-X-1, registry shows exactly 1 row with 46-X-1 and no 46-ALX-', (tester) async {
      final file1 = _simpleFile(101, 'IMP-2026-0101', 'Supplier A');
      final file2 = _simpleFile(102, 'IMP-2026-0102', 'Supplier B');
      final file3 = _simpleFile(103, 'IMP-2026-0103', 'Supplier C');

      final clearance1 = CustomsClearanceModel(
        customsClearanceId: 50,
        clearanceCode: 'CC-050',
        importFileId: 101,
        declaration46No: '46-X-1',
        declaration46Date: '2026-08-25T00:00:00',
        customsOfficeName: 'جمرك الإسكندرية',
        channelType: 'Green',
        status: 'Under Customs Clearance',
        totalDutyPayable: 5000.0,
        createdAt: '2026-08-25T00:00:00Z',
        updatedAt: '2026-08-25T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([file1, file2, file3])),
            customsClearanceProvider.overrideWith((ref) => _MockCustomsClearanceNotifier(initial: [clearance1])),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 1,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      // Exactly 1 row with 46-X-1
      expect(find.text('46-X-1'), findsOneWidget);
      expect(find.text('Supplier A'), findsOneWidget);

      // Other suppliers should not appear as rows in the registry table
      expect(find.text('Supplier B'), findsNothing);
      expect(find.text('Supplier C'), findsNothing);

      // Verify no fabricated '46-ALX-' appears anywhere in the UI
      expect(find.textContaining('46-ALX-'), findsNothing);
    });

    testWidgets('Missing tariff and customs FX rate show the missing banner and no computed duties', (tester) async {
      final mockFile = ImportFileModel(
        importFileId: 9,
        importFileCode: 'IMP-2026-0009',
        companyId: 1,
        companyName: 'Co',
        supplierId: 2,
        supplierName: 'Sup',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234567',
        estimatedCost: 10000.0,
        estimatedCostCurrency: 'USD',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 10.0,
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([_currency('USD', null)])),
          ],
          child: const MaterialApp(
            locale: Locale('en'),
            home: AppLocalizationsProvider(
              locale: Locale('en'),
              child: Scaffold(
                body: CustomsDeclaration46Screen(initialSubTab: 0, initialImportFileId: 9),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      // The editable figures panel became the read-only study column (Column A)
      // of the three-column study / revised / actual panel; the banner moved above it.
      final banner = find.byKey(const Key('decl46FiguresMissingBanner'));
      expect(banner, findsOneWidget);
      expect(find.textContaining('Missing:'), findsOneWidget);
      expect(find.descendant(of: banner, matching: find.textContaining('Missing:')), findsOneWidget);
      final cifRow = find
          .ancestor(of: find.text('CIF Customs Value (EGP)').first, matching: find.byType(Row))
          .first;
      expect(find.descendant(of: cifRow, matching: find.text('Missing')), findsOneWidget,
          reason: 'no fake CIF/duty number may be shown');
      expect(find.descendant(of: cifRow, matching: find.textContaining(RegExp(r'\d'))), findsNothing,
          reason: 'no fake CIF/duty number may be shown');
    });

    testWidgets('FE06-T01: Selecting file with no form46No leaves field empty; submitting empty triggers required validation and makes no API call', (tester) async {
      final mockClearance = _MockCustomsClearanceNotifier();
      final mockFile = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234567',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsClearanceProvider.overrideWith((ref) => mockClearance),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 0,
                    initialImportFileId: 5,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      final noField = find.byKey(const Key('decl46NoField'));
      expect(tester.widget<TextFormField>(noField).controller!.text, isEmpty);

      final saveBtn = find.byKey(const Key('saveDeclaration46Btn'));
      await tester.ensureVisible(saveBtn);
      await tester.pumpAndSettle();
      await tester.tap(saveBtn);
      await tester.pumpAndSettle();

      expect(mockClearance.registeredCalls, isEmpty);
      expect(find.text('هذا الحقل إلزامي'), findsOneWidget);
    });

    testWidgets('FE06-T01: Saving declaration 46 submits real payload to registerDeclaration46 and shows success', (tester) async {
      final mockClearance = _MockCustomsClearanceNotifier();
      final mockFile = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        portOfDischarge: 'Alexandria Port',
        acidNumber: '8912345678901234567',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsClearanceProvider.overrideWith((ref) => mockClearance),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 0,
                    initialImportFileId: 5,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      final noField = find.byKey(const Key('decl46NoField'));
      expect(noField, findsOneWidget);
      await tester.enterText(noField, '46-ALX-2026-8888');
      await tester.pump();

      // The channel is never preselected (no invented default): the user picks it.
      final channel = find.byKey(const Key('decl46ChannelDropdown'));
      await tester.ensureVisible(channel);
      await tester.pumpAndSettle();
      await tester.tap(channel);
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining('(Red Channel)').last);
      await tester.pumpAndSettle();

      final actualDuty1 = find.byKey(const Key('form46ActualDutyField'));
      await tester.ensureVisible(actualDuty1);
      await tester.enterText(actualDuty1, '1000.00');
      await tester.pump();

      final saveBtn = find.byKey(const Key('saveDeclaration46Btn'));
      expect(saveBtn, findsOneWidget);
      await tester.ensureVisible(saveBtn);
      await tester.pumpAndSettle();
      await tester.tap(saveBtn);
      await tester.pumpAndSettle();

      expect(mockClearance.registeredCalls.length, 1);
      final payload = mockClearance.registeredCalls.first;
      expect(payload['import_file_id'], 5);
      expect(payload['declaration_46_no'], '46-ALX-2026-8888');
      expect(payload['customs_office_name'], 'Alexandria Port Customs');
      expect(payload['channel_type'], 'Red Channel');
      expect(payload['customs_tariff_items_count'], 1);

      expect(find.text('تم قيد وحفظ مسودة الإقرار الجمركي (46 ك.م) بنجاح'), findsOneWidget);
    });

    testWidgets('FE06-T01: Backend error displays Arabic error SnackBar and preserves form inputs', (tester) async {
      final mockClearance = _MockCustomsClearanceNotifier()
        ..shouldThrow = true
        ..errorMessage = 'صلاحية رقم القيد المسبق منتهية';
      final mockFile = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234567',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsClearanceProvider.overrideWith((ref) => mockClearance),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 0,
                    initialImportFileId: 5,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      final noField = find.byKey(const Key('decl46NoField'));
      await tester.enterText(noField, '46-ALX-2026-9999');
      await tester.pump();

      // The channel is never preselected (no invented default): the user picks it.
      final channelPick = find.byKey(const Key('decl46ChannelDropdown'));
      await tester.ensureVisible(channelPick);
      await tester.pumpAndSettle();
      await tester.tap(channelPick);
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining('(Red Channel)').last);
      await tester.pumpAndSettle();

      final actualDuty2 = find.byKey(const Key('form46ActualDutyField'));
      await tester.ensureVisible(actualDuty2);
      await tester.enterText(actualDuty2, '1000.00');
      await tester.pump();

      final saveBtn = find.byKey(const Key('saveDeclaration46Btn'));
      await tester.ensureVisible(saveBtn);
      await tester.pumpAndSettle();
      await tester.tap(saveBtn);
      await tester.pumpAndSettle();

      expect(mockClearance.registeredCalls.length, 1);
      expect(find.textContaining('صلاحية رقم القيد المسبق منتهية'), findsOneWidget);
      expect(tester.widget<TextFormField>(noField).controller!.text, '46-ALX-2026-9999');
    });

    testWidgets('FE06-T01: Date field is read-only and opens DatePickerDialog on tap', (tester) async {
      final mockFile = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234567',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([mockFile])),
            customsClearanceProvider.overrideWith((ref) => _MockCustomsClearanceNotifier()),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 0,
                    initialImportFileId: 5,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      final dateField = find.byKey(const Key('decl46DateField'));
      expect(dateField, findsOneWidget);
      final editable = tester.widget<EditableText>(find.descendant(of: dateField, matching: find.byType(EditableText)));
      expect(editable.readOnly, isTrue);

      await tester.tap(dateField);
      await tester.pumpAndSettle();

      expect(find.byType(DatePickerDialog), findsOneWidget);
    });

    testWidgets('FE06-T01: Selecting file with form46Date then file without one resets declaration date and matches payload', (tester) async {
      final mockClearance = _MockCustomsClearanceNotifier();
      final fileWithDate = ImportFileModel(
        importFileId: 5,
        importFileCode: 'IMP-2026-0005',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234567',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        form46No: '46-ALX-2026-1111',
        form46Date: '2026-05-10',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      final fileWithoutDate = ImportFileModel(
        importFileId: 6,
        importFileCode: 'IMP-2026-0006',
        companyId: 1,
        companyName: 'Al-Sorour Logistics',
        supplierId: 2,
        supplierName: 'Milano Industrial SpA',
        shipmentMode: 'Sea FCL',
        incotermCode: 'FOB',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        acidNumber: '8912345678901234568',
        status: 'Active',
        owner: 'Admin',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        form46No: '46-ALX-2026-2222',
        form46Date: null,
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
        skippedStages: [],
        createdAt: '2026-08-23T00:00:00Z',
        updatedAt: '2026-08-23T00:00:00Z',
      );

      tester.view.physicalSize = const Size(1400, 950);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((ref) => _MockImportFilesNotifier([fileWithDate, fileWithoutDate])),
            customsClearanceProvider.overrideWith((ref) => mockClearance),
            customsTariffProvider.overrideWith((ref) => _MockCustomsTariffNotifier([])),
            purchaseOrdersProvider.overrideWith((ref) => _MockPurchaseOrdersNotifier([])),
            currenciesProvider.overrideWith((ref) => _MockCurrenciesNotifier([])),
          ],
          child: const MaterialApp(
            locale: Locale('ar'),
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CustomsDeclaration46Screen(
                    initialSubTab: 0,
                    initialImportFileId: 5,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump(const Duration(milliseconds: 400));

      final dateField = find.byKey(const Key('decl46DateField'));
      expect(dateField, findsOneWidget);
      expect(tester.widget<TextFormField>(dateField).controller!.text, '2026-05-10');

      final dropdown = find.byKey(const Key('decl46FileDropdown'));
      await tester.tap(dropdown);
      await tester.pumpAndSettle();

      final itemFile6 = find.textContaining('IMP-2026-0006');
      expect(itemFile6, findsWidgets);
      await tester.tap(itemFile6.first);
      await tester.pumpAndSettle();

      final todayIso = DateTime.now().toIso8601String().substring(0, 10);
      final visibleDate = tester.widget<TextFormField>(dateField).controller!.text;
      expect(visibleDate, todayIso);

      // The channel is never preselected (no invented default): the user picks it.
      final channelPick = find.byKey(const Key('decl46ChannelDropdown'));
      await tester.ensureVisible(channelPick);
      await tester.pumpAndSettle();
      await tester.tap(channelPick);
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining('(Red Channel)').last);
      await tester.pumpAndSettle();

      final actualDuty3 = find.byKey(const Key('form46ActualDutyField'));
      await tester.ensureVisible(actualDuty3);
      await tester.enterText(actualDuty3, '1000.00');
      await tester.pump();

      final saveBtn = find.byKey(const Key('saveDeclaration46Btn'));
      await tester.ensureVisible(saveBtn);
      await tester.pumpAndSettle();
      await tester.tap(saveBtn);
      await tester.pumpAndSettle();

      expect(mockClearance.registeredCalls.length, 1);
      final payload = mockClearance.registeredCalls.first;
      expect(payload['import_file_id'], 6);
      expect((payload['declaration_46_date'] as String).startsWith(visibleDate), isTrue);
    });
  });
}
