import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/density_provider.dart';
import 'package:frontend/core/widgets/enterprise_data_table/enterprise_data_table.dart';
import 'package:frontend/features/deposits_recovery/deposits_recovery_provider.dart';
import 'package:frontend/features/deposits_recovery/deposits_recovery_screen.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/logistics_exceptions/logistics_exceptions_provider.dart';
import 'package:frontend/features/logistics_exceptions/logistics_exceptions_screen.dart';
import 'package:frontend/features/logistics_exceptions/widgets/exception_logger_dialog.dart';
import 'package:frontend/features/trade_agreements/trade_agreements_provider.dart';
import 'package:frontend/features/trade_agreements/trade_agreements_screen.dart';
import 'package:frontend/features/trade_agreements/widgets/certificate_authenticity_checklist.dart';
import 'package:frontend/features/trade_agreements/widgets/new_origin_certificate_dialog.dart';
import 'package:frontend/features/trade_agreements/widgets/provisional_escrow_calculator_card.dart';
import 'package:frontend/features/trade_agreements/widgets/verify_original_certificate_dialog.dart';
import 'package:frontend/features/vendor_quality/vendor_quality_provider.dart';
import 'package:frontend/features/vendor_quality/vendor_quality_screen.dart';
import 'package:frontend/features/vendor_quality/widgets/new_vendor_assessment_dialog.dart';
import 'package:shared_preferences/shared_preferences.dart';

Dio _mockDio() {
  final dio = Dio();
  dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (options, handler) => handler.resolve(
        Response(requestOptions: options, statusCode: 200, data: const []),
      ),
    ),
  );
  return dio;
}

class _FakeTradeAgreementsNotifier extends TradeAgreementsNotifier {
  _FakeTradeAgreementsNotifier(List<TradeAgreementItem> items)
      : super(_mockDio()) {
    state = TradeAgreementsState(items: items, isLoading: false);
  }

  @override
  Future<void> fetchVerifications({int? fileId, String? agreementName}) async {}
}

class _FakeImportFilesNotifier extends ImportFilesNotifier {
  _FakeImportFilesNotifier() : super(_mockDio()) {
    state = AsyncValue.data([
      ImportFileModel(
        importFileId: 101,
        importFileCode: 'IMP-2026-0001',
        companyName: 'Sorour Imports',
        supplierId: 5,
        supplierName: 'Global Glass Co',
        shipmentMode: 'SEA_FCL',
        hsCode: '3907.61.00.00',
        status: 'Open',
        currentModule: 'BP-001',
        currentStage: 'Phase 1',
        nextAction: 'Review',
        owner: 'Admin',
        createdAt: '2026-11-01',
        updatedAt: '2026-11-01',
        invoicesData: [],
        packingListsData: [],
        projectIds: [],
      ),
    ]);
  }
}

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStorage.setMockInitialValues({});
  });

  final sampleTradeItem = TradeAgreementItem(
    id: 1,
    verificationCode: 'TRD-001',
    importFileId: 101,
    agreementName: 'EUR1',
    certificateType: 'EUR.1',
    certificateNumber: 'EUR-2026-8899',
    issuingCountry: 'Germany',
    issuingDate: DateTime(2026, 10, 1),
    validityMonths: 4,
    submissionStatus: 'COPY_SUBMITTED',
    hasOriginalReceived: false,
    provisionalEscrowRequired: true,
    provisionalEscrowAmount: 25000,
    provisionalEscrowDeadline: DateTime(2026, 12, 30),
    provisionalEscrowRefunded: false,
    directTransportCompliant: true,
    rulesOfOriginCriterion: 'WHOLLY_OBTAINED',
    isCertExpired: false,
    isEscrowAtRisk: true,
    daysUntilEscrowDeadline: 10,
  );

  final sampleExceptions = [
    const LogisticsExceptionModel(
      id: 1,
      exceptionCode: 'EXC-2026-001',
      exceptionType: 'VALUATION_DISPUTE',
      severity: 'CRITICAL',
      titleAr: 'نزاع تثمين جمركي على شحنة الزجاج الصناعي بميناء الإسكندرية',
      titleEn: 'Customs Valuation Dispute on Industrial Glass',
      description: 'Valuation committee review required for HS 7005.',
      delayImpactDays: 12,
      acidNumber: '1234567890123456789',
      acidOriginalExpiry: '2026-12-01',
      acidAdjustedExpiry: '2026-12-20',
      acidImpactStatus: 'ACTION_REQUIRED',
      delayKpiSuspended: true,
      valuationDisputeAmount: 45000,
      valuationOriginalCustomsVal: 300000,
      valuationDeclaredVal: 255000,
      appealStatus: 'COMMITTEE_HEARING',
      resolutionStrategy: 'Submit manufacturer price list',
      status: 'OPEN',
      createdAt: '2026-11-10',
    ),
  ];

  final sampleDeposits = List.generate(
    10,
    (i) => RefundableDepositModel(
      id: i + 1,
      depositCode: 'DEP-2026-00${i + 1}',
      depositType: i.isEven
          ? 'SHIPPING_LINE_CONTAINER'
          : 'BANK_LETTER_OF_GUARANTEE',
      beneficiaryType: i.isEven ? 'CARRIER' : 'CUSTOMS',
      beneficiaryName: 'Maersk Line Egypt #${i + 1}',
      containerNumber: i.isEven ? 'MSKU12345$i' : null,
      eirNumber: i == 0 ? 'EIR-9981' : null,
      depositAmount: 15000.0 + (i * 1000),
      currency: 'EGP',
      bankLgNumber: i.isOdd ? 'LG-880$i' : null,
      bankLgIssuingBank: i.isOdd ? 'Banque Misr' : null,
      bankLgExpiryDate: i.isOdd ? '2027-03-01' : null,
      recoveryStatus: i == 0 ? 'REFUNDED' : 'PENDING',
      refundedAmount: i == 0 ? 15000.0 : 0.0,
      deductionAmount: i == 2 ? 500.0 : 0.0,
      createdAt: '2026-11-01',
    ),
  );

  Widget wrapApp({
    required Widget child,
    Locale locale = const Locale('ar'),
    ProviderContainer? container,
  }) {
    final overrides = [
      tradeAgreementsProvider
          .overrideWith((ref) => _FakeTradeAgreementsNotifier([sampleTradeItem])),
      logisticsExceptionsProvider.overrideWith((ref) async => sampleExceptions),
      exceptionMetricsProvider.overrideWith(
        (ref) async => const ExceptionMetricsModel(
          totalExceptions: 1,
          openExceptions: 1,
          criticalExceptions: 1,
          acidImpactedCount: 1,
          kpiSuspendedCount: 1,
          totalDisputeAmountEgp: 45000,
        ),
      ),
      depositsRecoveryProvider.overrideWith((ref) async => sampleDeposits),
      depositRecoveryMetricsProvider.overrideWith(
        (ref) async => const DepositRecoveryMetricsModel(
          totalDepositsCount: 10,
          pendingRecoveryCount: 9,
          pendingRecoveryAmountEgp: 135000,
          recoveredAmountEgp: 15000,
          totalDeductionsEgp: 500,
          activeBankLgCount: 5,
          carrierDepositsCount: 5,
        ),
      ),
      vendorQualityProvider.overrideWith((ref) async => const [
            VendorQualityModel(
              id: 1,
              assessmentCode: 'VQA-001',
              vendorName: 'Global Glass Co',
              inspectionAgency: 'SGS',
              psiResult: 'PASSED',
              defectsCount: 0,
              criticalDefectsCount: 0,
              qualityScore: 95,
              deliveryTimelinessScore: 90,
              documentationAccuracyScore: 92,
              complianceScore: 94,
              overallVendorRating: 93,
              ratingGrade: 'A',
              correctiveActionRequired: false,
              createdAt: '2026-11-01',
            ),
          ]),
      vendorRankingsProvider.overrideWith((ref) async => const [
            VendorRankingModel(
              vendorName: 'Global Glass Co',
              inspectionsCount: 3,
              passedCount: 3,
              failedCount: 0,
              avgQualityScore: 95,
              avgDeliveryTimeliness: 90,
              avgDocumentationAccuracy: 92,
              avgCompliance: 94,
              avgOverallRating: 93,
              currentGrade: 'A',
            ),
          ]),
      importFilesProvider.overrideWith((ref) => _FakeImportFilesNotifier()),
    ];

    final app = MaterialApp(
      locale: locale,
      home: AppLocalizationsProvider(
        locale: locale,
        child: Directionality(
          textDirection:
              locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: child,
        ),
      ),
    );

    if (container != null) {
      return UncontrolledProviderScope(container: container, child: app);
    }
    return ProviderScope(overrides: overrides, child: app);
  }

  group('E2 Screens 84-87 Responsive & Density Tests', () {
    testWidgets(
      'ExceptionLoggerDialog has responsive maxHeight <= 85% and zero overflow at 1024x600 and 1366x768',
      (tester) async {
        for (final size in const [Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          await tester.pumpWidget(
            wrapApp(child: const Scaffold(body: ExceptionLoggerDialog())),
          );
          await tester.pumpAndSettle();

          expect(find.byType(ExceptionLoggerDialog), findsOneWidget);
          final dialogConstrained = tester
              .widgetList<ConstrainedBox>(
                find.descendant(
                  of: find.byType(Dialog),
                  matching: find.byType(ConstrainedBox),
                ),
              )
              .firstWhere((c) => c.constraints.maxHeight.isFinite);
          expect(
            dialogConstrained.constraints.maxHeight,
            lessThanOrEqualTo(size.height * 0.85 + 0.01),
            reason:
                'ExceptionLoggerDialog maxHeight must be responsive (<= 85% of ${size.height})',
          );
          expect(tester.takeException(), isNull);
        }
      },
    );

    testWidgets(
      'TradeAgreementsScreen & checklist/escrow cards render cleanly at 1024x600 & 1366x768 and react to displayDensityProvider',
      (tester) async {
        for (final size in const [Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          final container = ProviderContainer(
            overrides: [
              tradeAgreementsProvider.overrideWith(
                (ref) => _FakeTradeAgreementsNotifier([sampleTradeItem]),
              ),
            ],
          );
          addTearDown(container.dispose);

          await tester.pumpWidget(
            wrapApp(container: container, child: TradeAgreementsScreen(key: ValueKey('ta_$size'))),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.comfortable);
          await tester.pumpAndSettle();

          final tableComfortable = tester.widget<DataTable>(find.byType(DataTable));
          expect(
            tableComfortable.dataRowMinHeight,
            equals(DisplayDensityMode.comfortable.tableRowHeight),
          );

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.ultraCompact);
          await tester.pumpAndSettle();

          final tableUltra = tester.widget<DataTable>(find.byType(DataTable));
          expect(
            tableUltra.dataRowMinHeight,
            equals(DisplayDensityMode.ultraCompact.tableRowHeight),
          );

          // Scroll horizontally if needed and open checklist & escrow cards via audit icon
          final auditBtn = find.byIcon(Icons.assignment_outlined);
          await tester.ensureVisible(auditBtn);
          await tester.pumpAndSettle();
          await tester.tap(auditBtn);
          await tester.pumpAndSettle();
          expect(find.byType(CertificateAuthenticityChecklist), findsOneWidget);
          expect(find.byType(ProvisionalEscrowCalculatorCard), findsOneWidget);
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(const SizedBox.shrink());
          await tester.pump();
          container.dispose();
        }
      },
    );

    testWidgets(
      'NewOriginCertificateDialog and VerifyOriginalCertificateDialog fit 1024x600 and narrow widths without overflow',
      (tester) async {
        for (final size in const [Size(480, 600), Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          await tester.pumpWidget(
            wrapApp(child: const Scaffold(body: NewOriginCertificateDialog())),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(
            wrapApp(
              child: Scaffold(
                body: VerifyOriginalCertificateDialog(item: sampleTradeItem),
              ),
            ),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
        }
      },
    );

    testWidgets(
      'DepositsRecoveryScreen wide 8-col table renders and scrolls cleanly at 1024x600 & 1366x768 and reacts to density',
      (tester) async {
        for (final size in const [Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          final container = ProviderContainer(
            overrides: [
              depositsRecoveryProvider.overrideWith((ref) async => sampleDeposits),
              depositRecoveryMetricsProvider.overrideWith(
                (ref) async => const DepositRecoveryMetricsModel(
                  totalDepositsCount: 10,
                  pendingRecoveryCount: 9,
                  pendingRecoveryAmountEgp: 135000,
                  recoveredAmountEgp: 15000,
                  totalDeductionsEgp: 500,
                  activeBankLgCount: 5,
                  carrierDepositsCount: 5,
                ),
              ),
            ],
          );
          addTearDown(container.dispose);

          await tester.pumpWidget(
            wrapApp(container: container, child: DepositsRecoveryScreen(key: ValueKey('dr_$size'))),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.comfortable);
          await tester.pumpAndSettle();

          final tableComfortable =
              tester.widget<EnterpriseDataTable<RefundableDepositModel>>(
            find.byType(EnterpriseDataTable<RefundableDepositModel>),
          );
          expect(tableComfortable.isScrollable, isTrue);
          expect(
            tableComfortable.rowHeight,
            equals(DisplayDensityMode.comfortable.tableRowHeight),
          );
          expect(
            tableComfortable.headerHeight,
            equals(DisplayDensityMode.comfortable.tableHeadingHeight),
          );

          // Scroll horizontally across wide 1160px table without overflow
          final horizontalScroller = find.byWidgetPredicate(
            (w) => w is SingleChildScrollView && w.scrollDirection == Axis.horizontal,
          );
          expect(horizontalScroller, findsWidgets);
          await tester.drag(horizontalScroller.last, const Offset(-250, 0));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // Switch density mode
          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.ultraCompact);
          await tester.pumpAndSettle();

          final tableUltra =
              tester.widget<EnterpriseDataTable<RefundableDepositModel>>(
            find.byType(EnterpriseDataTable<RefundableDepositModel>),
          );
          expect(
            tableUltra.rowHeight,
            equals(DisplayDensityMode.ultraCompact.tableRowHeight),
          );
          expect(
            tableUltra.headerHeight,
            equals(DisplayDensityMode.ultraCompact.tableHeadingHeight),
          );

          // Check other tabs cleanly
          await tester.tap(find.byIcon(Icons.directions_boat));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.tap(find.byIcon(Icons.account_balance));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(const SizedBox.shrink());
          await tester.pump();
          container.dispose();
        }
      },
    );

    testWidgets(
      'LogisticsExceptionsScreen renders all 3 tabs cleanly at 1024x600 & 1366x768 and reacts to displayDensityProvider',
      (tester) async {
        for (final size in const [Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          final container = ProviderContainer(
            overrides: [
              logisticsExceptionsProvider
                  .overrideWith((ref) async => sampleExceptions),
              exceptionMetricsProvider.overrideWith(
                (ref) async => const ExceptionMetricsModel(
                  totalExceptions: 1,
                  openExceptions: 1,
                  criticalExceptions: 1,
                  acidImpactedCount: 1,
                  kpiSuspendedCount: 1,
                  totalDisputeAmountEgp: 45000,
                ),
              ),
            ],
          );
          addTearDown(container.dispose);

          await tester.pumpWidget(
            wrapApp(container: container, child: LogisticsExceptionsScreen(key: ValueKey('le_$size'))),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.comfortable);
          await tester.pumpAndSettle();

          final listComfortable =
              tester.widget<ListView>(find.byType(ListView).first);
          expect(
            listComfortable.padding,
            equals(DisplayDensityMode.comfortable.contentPadding),
          );

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.ultraCompact);
          await tester.pumpAndSettle();

          final listUltra = tester.widget<ListView>(find.byType(ListView).first);
          expect(
            listUltra.padding,
            equals(DisplayDensityMode.ultraCompact.contentPadding),
          );

          // Switch to ACID & Valuation tabs
          await tester.tap(find.byIcon(Icons.security));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.tap(find.byIcon(Icons.gavel));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(const SizedBox.shrink());
          await tester.pump();
          container.dispose();
        }
      },
    );

    testWidgets(
      'VendorQualityScreen and NewVendorAssessmentDialog render cleanly at 1024x600 & 1366x768 and react to density',
      (tester) async {
        for (final size in const [Size(1024, 600), Size(1366, 768)]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(() => tester.view.resetPhysicalSize());

          final container = ProviderContainer(
            overrides: [
              vendorQualityProvider.overrideWith((ref) async => const [
                    VendorQualityModel(
                      id: 1,
                      assessmentCode: 'VQA-001',
                      vendorName: 'Global Glass Co',
                      inspectionAgency: 'SGS',
                      psiResult: 'PASSED',
                      defectsCount: 0,
                      criticalDefectsCount: 0,
                      qualityScore: 95,
                      deliveryTimelinessScore: 90,
                      documentationAccuracyScore: 92,
                      complianceScore: 94,
                      overallVendorRating: 93,
                      ratingGrade: 'A',
                      correctiveActionRequired: false,
                      createdAt: '2026-11-01',
                    ),
                  ]),
              vendorRankingsProvider.overrideWith((ref) async => const [
                    VendorRankingModel(
                      vendorName: 'Global Glass Co',
                      inspectionsCount: 3,
                      passedCount: 3,
                      failedCount: 0,
                      avgQualityScore: 95,
                      avgDeliveryTimeliness: 90,
                      avgDocumentationAccuracy: 92,
                      avgCompliance: 94,
                      avgOverallRating: 93,
                      currentGrade: 'A',
                    ),
                  ]),
              importFilesProvider.overrideWith((ref) => _FakeImportFilesNotifier()),
            ],
          );
          addTearDown(container.dispose);

          await tester.pumpWidget(
            wrapApp(container: container, child: VendorQualityScreen(key: ValueKey('vq_$size'))),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.comfortable);
          await tester.pumpAndSettle();

          // ignore: discarded_futures
          container
              .read(displayDensityProvider.notifier)
              .setDensity(DisplayDensityMode.ultraCompact);
          await tester.pumpAndSettle();

          final listUltra = tester.widget<ListView>(find.byType(ListView).first);
          expect(
            listUltra.padding,
            equals(DisplayDensityMode.ultraCompact.contentPadding),
          );

          await tester.pumpWidget(
            wrapApp(child: const Scaffold(body: NewVendorAssessmentDialog())),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          await tester.pumpWidget(const SizedBox.shrink());
          await tester.pump();
          container.dispose();
        }
      },
    );
  });
}
