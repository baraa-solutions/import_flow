import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/widgets/clone_entity_review_dialog.dart';
import 'package:frontend/features/comprehensive_report/widgets/report_clearance_section.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_dialogs/clearance_duty_payment_fallback_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_stage_actions_coordinator.dart';

import '../../helpers/localized_app.dart';

Future<void> _pump(WidgetTester tester, Widget body) async {
  tester.view.physicalSize = const Size(1440, 1000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(
    ProviderScope(
      child: localizedApp(home: Scaffold(body: body)),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  for (final example in const [
    (source: 'LOCAL_ESTIMATE', amount: 0.0, fixed: '—', money: '—'),
    (
      source: 'NAFEZA_ACTUAL',
      amount: 154200.0,
      fixed: '154200.00',
      money: '154,200.00'
    ),
    (source: 'NAFEZA_ACTUAL', amount: 0.0, fixed: '0.00', money: '0.00'),
  ]) {
    final local = example.source == 'LOCAL_ESTIMATE';
    final record = CustomsClearanceModel(
      customsClearanceId: 7,
      clearanceCode: 'CLR-TEST-7',
      importFileId: 9,
      actualDutySource: example.source,
      totalDutyPayable: example.amount,
      actualDutyTotal: local ? null : example.amount,
      estimatedDutyTotal: 95000,
      importDutyAmount: 100,
      vatAmount: 200,
      scheduleTaxAmount: 300,
      labServiceFees: 400,
      createdAt: '2026-12-20T00:00:00Z',
      updatedAt: '2026-12-20T00:00:00Z',
    );

    group('${example.source} payable ${example.amount}', () {
      testWidgets('comprehensive report shows the correct duty total',
          (tester) async {
        await _pump(tester, ReportClearanceSection(state: AsyncData([record])));
        final l = tester.element(find.byType(ReportClearanceSection)).l10n;
        final stat = find
            .ancestor(
              of: find.text(l.compReportDutyTotal),
              matching: find.byType(Column),
            )
            .first;
        expect(find.descendant(of: stat, matching: find.text(example.fixed)),
            findsOneWidget);
      });

      testWidgets('clone review and copied draft agree on payable duty',
          (tester) async {
        FlutterSecureStorage.setMockInitialValues({});
        late ClearanceStageActionsCoordinator coordinator;
        CustomsClearanceModel? draft;
        await _pump(tester, Consumer(builder: (context, ref, _) {
          coordinator = ClearanceStageActionsCoordinator(
            context: context,
            ref: ref,
            initialImportFileId: null,
            onRefresh: () {},
          );
          return const SizedBox.shrink();
        }));
        coordinator.cloneClearance(record, (value) => draft = value);
        await tester.pumpAndSettle();
        final dialog = tester.widget<CloneEntityReviewDialog>(
            find.byType(CloneEntityReviewDialog));
        final l = coordinator.l;
        expect(dialog.copiedFieldsSummary[l.ccCloneFieldTotalDuty],
            '${example.money} ${l.egpCurrency}');
        await dialog.onConfirm(
          newCode: 'CLR-COPY',
          newTitle: 'Copy',
          copyLineItems: true,
          copyAttachments: false,
        );
        Navigator.of(coordinator.context).pop();
        await tester.pumpAndSettle();
        expect(draft, isNotNull);
        expect(
            draft!.totalDutyPayable, local ? isNull : equals(example.amount));
        expect(record.totalDutyPayable, example.amount);
      });

      testWidgets('fallback voucher displays unknown or verified amount',
          (tester) async {
        await _pump(tester, ClearanceDutyPaymentFallbackDialog(record: record));
        final l = tester
            .element(find.byType(ClearanceDutyPaymentFallbackDialog))
            .l10n;
        expect(find.text(l.customsClearanceNafezaDutyBoxLabel(example.money)),
            findsOneWidget);
      });
    });
  }
}
