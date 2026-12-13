import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/cargox/models/cargox_model.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_governance_tab.dart';
import 'package:frontend/features/cargox/widgets/standard_invoice_hub/invoice_hub_reconciliation_section.dart';
import 'package:frontend/features/import_documentation/widgets/extraction_match_status_chip.dart';

Widget _wrap(Widget child, {Locale locale = const Locale('ar'), Set<String>? permissions}) {
  return ProviderScope(
    key: ValueKey('${permissions?.join(",") ?? "default"}-${locale.languageCode}'),
    overrides: [
      if (permissions != null)
        currentPermissionsProvider.overrideWith((_) async => PermissionSet(permissions)),
    ],
    child: AppLocalizationsProvider(
      locale: locale,
      child: MaterialApp(
        locale: locale,
        supportedLocales: const [Locale('ar'), Locale('en')],
        localizationsDelegates: const [
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: Directionality(
          textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
          child: Scaffold(body: SingleChildScrollView(child: child)),
        ),
      ),
    ),
  );
}

void main() {
  testWidgets('ExtractionMatchStatusChip shows icon + clear text (not color only) in Arabic RTL', (tester) async {
    await tester.pumpWidget(
      _wrap(
        const Column(
          children: [
            ExtractionMatchStatusChip(matchStatus: 'MATCH', severity: 'NONE'),
            ExtractionMatchStatusChip(matchStatus: 'MISMATCH_CRITICAL', severity: 'BLOCKING'),
            ExtractionMatchStatusChip(matchStatus: 'MISMATCH_MINOR', severity: 'WARNING'),
            ExtractionMatchStatusChip(matchStatus: 'MISSING', severity: 'BLOCKING'),
          ],
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('مطابق'), findsOneWidget);
    expect(find.text('مختلف (جوهري - يمنع الاعتماد)'), findsOneWidget);
    expect(find.text('مختلف (غير جوهري)'), findsOneWidget);
    expect(find.text('ناقص'), findsOneWidget);
    expect(find.byIcon(Icons.check_circle_outline), findsOneWidget);
    expect(find.byIcon(Icons.block), findsOneWidget);
    expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
    expect(find.byIcon(Icons.help_outline), findsOneWidget);
  });

  testWidgets('InvoiceHubReconciliationSection & GovernanceTab explain approval block and disable approval', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final blockedComparison = StandardInvoiceComparisonResponseModel(
      importFileId: 1,
      importFileCode: 'IMP-W23-001',
      acidNumber: '7595528271020210010',
      hasDiscrepancies: true,
      hasCriticalMismatch: true,
      totalDiscrepanciesCount: 1,
      criticalMismatchesCount: 1,
      warningsCount: 0,
      approvalBlocked: true,
      blockingReasons: const ['الإجمالي النهائي: فرق مالي يتجاوز التسامح المسموح'],
      headerComparisons: [
        StandardInvoiceComparisonRowModel(
          fieldKey: 'acid_number',
          fieldLabelAr: 'رقم ACID',
          fieldLabelEn: 'ACID Number',
          systemValue: '7595528271020210010',
          supplierValue: '7595528271020210010',
          status: 'MATCH',
        ),
      ],
      financialComparisons: [
        StandardInvoiceComparisonRowModel(
          fieldKey: 'total_amount',
          fieldLabelAr: 'الإجمالي النهائي',
          fieldLabelEn: 'Total Amount',
          systemValue: '10,000.00 EUR',
          supplierValue: '12,000.00 EUR',
          status: 'CRITICAL_MISMATCH',
          difference: '+2,000.00 EUR',
        ),
      ],
    );

    final overrideCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    addTearDown(() {
      overrideCtrl.dispose();
      notesCtrl.dispose();
    });

    var saveCalled = false;

    await tester.pumpWidget(
      _wrap(
        Column(
          children: [
            InvoiceHubReconciliationSection(comparisonResult: blockedComparison),
            InvoiceHubGovernanceTab(
              selectedStatus: 'APPROVED',
              onStatusChanged: (_) {},
              overrideReasonController: overrideCtrl,
              notesController: notesCtrl,
              hasIssues: true,
              approvalBlocked: true,
              blockingReasons: blockedComparison.blockingReasons,
              isSaving: false,
              onSaveSession: ({isDraft = false}) {
                saveCalled = true;
              },
            ),
          ],
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('تم إيقاف الاعتماد'), findsOneWidget);
    expect(find.textContaining('محظور الاعتماد النهائي'), findsOneWidget);
    expect(find.textContaining('الإجمالي النهائي: فرق مالي يتجاوز التسامح المسموح'), findsNWidgets(2));
    expect(find.text('الاعتماد محظور لوجود فروق جوهرية'), findsOneWidget);

    await tester.ensureVisible(find.text('الاعتماد محظور لوجود فروق جوهرية'));
    await tester.tap(find.text('الاعتماد محظور لوجود فروق جوهرية'), warnIfMissed: false);
    await tester.pump();
    expect(saveCalled, isFalse);
  });

  testWidgets('Manager exception controls respect import_documentation.approve and unlock save once logged',
      (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final overrideCtrl = TextEditingController();
    final notesCtrl = TextEditingController();
    addTearDown(() {
      overrideCtrl.dispose();
      notesCtrl.dispose();
    });

    const reasons = ["الإجمالي النهائي: المتوقع '10,000.00 EUR' مقابل الفعلي '10,000.01 EUR'"];

    // 1. User WITHOUT import_documentation.approve cannot see exception approval button
    await tester.pumpWidget(
      _wrap(
        InvoiceHubGovernanceTab(
          selectedStatus: 'APPROVED',
          onStatusChanged: (_) {},
          overrideReasonController: overrideCtrl,
          notesController: notesCtrl,
          hasIssues: true,
          approvalBlocked: true,
          blockingReasons: reasons,
          sessionId: 42,
          onApproveMaterialException: (_) async {},
          isSaving: false,
          onSaveSession: ({isDraft = false}) {},
        ),
        permissions: const {'cargox_nafeza.manage'},
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('import_documentation.approve'), findsOneWidget);
    expect(find.text('اعتماد استثناء إداري للفروق الجوهرية (Audit Log)'), findsNothing);

    // 2. Manager WITH import_documentation.approve sees exception trigger & calls handler
    String? approvedReason;
    await tester.pumpWidget(
      _wrap(
        InvoiceHubGovernanceTab(
          selectedStatus: 'APPROVED',
          onStatusChanged: (_) {},
          overrideReasonController: overrideCtrl,
          notesController: notesCtrl,
          hasIssues: true,
          approvalBlocked: true,
          blockingReasons: reasons,
          sessionId: 42,
          onApproveMaterialException: (reason) async {
            approvedReason = reason;
          },
          isSaving: false,
          onSaveSession: ({isDraft = false}) {},
        ),
        permissions: const {'cargox_nafeza.manage', 'import_documentation.approve'},
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining("المتوقع '10,000.00 EUR' مقابل الفعلي '10,000.01 EUR'"), findsOneWidget);
    final reasonField = find.byType(TextFormField).first;
    await tester.enterText(reasonField, 'Approved 0.01 cent rounding difference');
    await tester.pump();
    await tester.ensureVisible(find.text('اعتماد استثناء إداري للفروق الجوهرية (Audit Log)'));
    await tester.tap(find.text('اعتماد استثناء إداري للفروق الجوهرية (Audit Log)'));
    await tester.pump();
    expect(approvedReason, 'Approved 0.01 cent rounding difference');

    // 3. Logged manager exception banner enables Save/Approve
    var saveTriggered = false;
    await tester.pumpWidget(
      _wrap(
        InvoiceHubGovernanceTab(
          selectedStatus: 'APPROVED',
          onStatusChanged: (_) {},
          overrideReasonController: overrideCtrl,
          notesController: notesCtrl,
          hasIssues: true,
          approvalBlocked: true,
          blockingReasons: reasons,
          sessionId: 42,
          managerException: const {
            'approved_by': 'gm_user',
            'reason': 'Approved 0.01 cent rounding difference',
          },
          onApproveMaterialException: (_) async {},
          isSaving: false,
          onSaveSession: ({isDraft = false}) {
            saveTriggered = true;
          },
        ),
        permissions: const {'cargox_nafeza.manage', 'import_documentation.approve'},
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('تم تسجيل استثناء إداري موثق للفروق الجوهرية'), findsOneWidget);
    expect(find.textContaining('gm_user'), findsOneWidget);

    await tester.ensureVisible(find.text('حفظ واعتماد جلسة مراجعة الفاتورة المعيارية'));
    await tester.tap(find.text('حفظ واعتماد جلسة مراجعة الفاتورة المعيارية'));
    await tester.pump();
    expect(saveTriggered, isTrue);
  });
}
