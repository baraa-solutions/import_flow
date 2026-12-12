import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/import_files_timeline_dialog.dart';

ImportFileModel _file({
  required String code,
  String? fileOpeningDate,
  String? hsCode,
  String? selectedScenario,
  String? acidNumber,
  String? acidRequestDate,
  String? acidIssueDate,
  String? acidExpiryDate,
  String? bookingNo,
  String? vesselName,
  String? blNumber,
  String? requiredEta,
  String? form46No,
  String? form46Date,
  String? customsReleasePermitNo,
  String? customsReleasedAt,
  String? currentStepCode,
}) {
  return ImportFileModel(
    importFileId: 12,
    importFileCode: code,
    companyName: 'Timeline Importer',
    supplierName: 'Timeline Supplier',
    currentModule: 'STEP_01',
    currentStage: 'Phase 1',
    nextAction: 'Next',
    createdAt: '2026-12-01T08:00:00Z',
    updatedAt: '2026-12-01T08:00:00Z',
    fileOpeningDate: fileOpeningDate,
    hsCode: hsCode,
    selectedScenario: selectedScenario,
    acidNumber: acidNumber,
    acidRequestDate: acidRequestDate,
    acidIssueDate: acidIssueDate,
    acidExpiryDate: acidExpiryDate,
    bookingNo: bookingNo,
    vesselName: vesselName,
    blNumber: blNumber,
    requiredEta: requiredEta,
    form46No: form46No,
    form46Date: form46Date,
    customsReleasePermitNo: customsReleasePermitNo,
    customsReleasedAt: customsReleasedAt,
    currentStepCode: currentStepCode,
    portOfDischarge: null,
    targetFreeDays: null,
  );
}

void main() {
  group('G-22 ImportFilesTimelineMatrixSection real stage data', () {
    test('maps real shipment fields into the 25-stage matrix', () {
      final file = _file(
        code: 'IMP-2026-0200',
        fileOpeningDate: '2026-11-01T09:00:00Z',
        hsCode: '8504400000',
        selectedScenario: 'CMA CGM FCL',
        acidNumber: '1111222233334444555',
        acidRequestDate: '2026-11-03',
        acidIssueDate: '2026-11-06',
        acidExpiryDate: '2027-02-06',
        bookingNo: 'CMA-BK-778',
        vesselName: 'CMA CGM OSCAR',
        blNumber: 'CMA-BL-778',
        requiredEta: '2026-12-10',
        form46No: 'F46-REAL-12',
        form46Date: '2026-12-11T10:00:00Z',
        customsReleasePermitNo: 'REL-REAL-12',
        customsReleasedAt: '2026-12-14T15:00:00Z',
      );

      final stages = ImportFilesTimelineMatrixSection.getTimelineStagesForFile(file);
      expect(stages.length, 25);
      final byCode = {for (final s in stages) s['code'] as String: s};

      expect(byCode['STEP_01']!['planned'], '2026-11-01');
      expect(byCode['STEP_01']!['actual'], '2026-11-01');
      expect(byCode['STEP_01']!['variance'], 'في الموعد');
      expect(byCode['STEP_01']!['status'], 'منجز');
      expect(byCode['STEP_01']!['note'], contains('CMA CGM FCL'));

      expect(byCode['STEP_05']!['planned'], '2026-11-03');
      expect(byCode['STEP_05']!['actual'], '2026-11-06');
      expect(byCode['STEP_05']!['variance'], '+3 يوم');
      expect(byCode['STEP_05']!['status'], 'منجز');
      expect(byCode['STEP_05']!['note'], contains('1111222233334444555'));
      expect(byCode['STEP_05']!['note'], contains('2027-02-06'));

      expect(byCode['STEP_08_BL']!['status'], 'منجز');
      expect(byCode['STEP_08_BL']!['note'], contains('CMA-BL-778'));

      expect(byCode['STEP_13']!['planned'], '2026-12-10');
      expect(byCode['STEP_13']!['actual'], '2026-12-11');
      expect(byCode['STEP_13']!['variance'], '+1 يوم');
      expect(byCode['STEP_13']!['status'], 'منجز');

      expect(byCode['STEP_17']!['actual'], '2026-12-14');
      expect(byCode['STEP_17']!['status'], 'منجز');
      expect(byCode['STEP_17']!['note'], contains('REL-REAL-12'));
    });

    test('shows غير متاح for missing values without demo IMP-2026-0005 hardcodes', () {
      final file = _file(code: 'IMP-2026-0005');

      final stages = ImportFilesTimelineMatrixSection.getTimelineStagesForFile(file);
      expect(stages.length, 25);

      for (final stage in stages) {
        expect(stage['planned'], 'غير متاح', reason: '${stage['code']} planned');
        expect(stage['actual'], 'غير متاح', reason: '${stage['code']} actual');
        expect(stage['variance'], 'غير متاح', reason: '${stage['code']} variance');
        expect(stage['status'], 'قيد الانتظار', reason: '${stage['code']} status');
      }
      expect(stages[2]['note'], 'New Purchase');

      final encoded = stages.toString();
      for (final fabricated in [
        '2026-09-15',
        '2026-10-19',
        '2026-11-08',
        '5281534391025810014',
        'Wan Hai',
        'THXJ2609015',
        '39,820',
        '48.70',
      ]) {
        expect(encoded, isNot(contains(fabricated)));
      }
    });

    test('marks the current step as in progress when not yet completed', () {
      final file = _file(code: 'IMP-2026-0201', currentStepCode: 'STEP_08_COO');
      final stages = ImportFilesTimelineMatrixSection.getTimelineStagesForFile(file);
      final coo = stages.firstWhere((s) => s['code'] == 'STEP_08_COO');
      expect(coo['status'], 'قيد التنفيذ');
      expect(coo['planned'], 'غير متاح');
      expect(coo['actual'], 'غير متاح');
    });

    testWidgets('renders real first file instead of preferring IMP-2026-0005 demo data', (tester) async {
      tester.view.physicalSize = const Size(1600, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final firstFile = _file(code: 'IMP-2026-0300', fileOpeningDate: '2026-12-01');
      final demoCodeFile = _file(code: 'IMP-2026-0005');

      await tester.pumpWidget(
        ProviderScope(
          child: MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(
                child: ImportFilesTimelineMatrixSection(
                  files: [firstFile, demoCodeFile],
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('IMP-2026-0300'), findsOneWidget);
      expect(find.textContaining('غير متاح'), findsWidgets);
      expect(find.text('5281534391025810014'), findsNothing);
    });
  });
}
