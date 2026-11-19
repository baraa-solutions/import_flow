import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/import_requirements/widgets/pillars/pillar_3_inspection_widget.dart';
import 'package:frontend/features/inspection_requests/models/inspection_request_model.dart';

Widget _buildTestApp(Widget child) {
  return MaterialApp(
    locale: const Locale('ar'),
    localizationsDelegates: AppLocales.localizationsDelegates,
    supportedLocales: AppLocales.supportedLocales,
    theme: AppTheme.lightTheme,
    home: AppLocalizationsProvider(
      locale: const Locale('ar'),
      child: Scaffold(
        body: SingleChildScrollView(
          child: child,
        ),
      ),
    ),
  );
}

void main() {
  group('TASK 2: Pre-Shipment Inspection & COC (Step 7 / Step 22) Tests', () {
    test('1. InspectionRequestModel parses and serializes correctly', () {
      final json = {
        'request_id': 101,
        'request_code': 'INSP-REQ-2026-0001',
        'import_file_id': 50,
        'import_file_code': 'IMP-2026-0050',
        'inspection_body_id': 12,
        'inspection_body_name': 'SGS Egypt',
        'inspection_accreditation_number': 'GOEIC-ACCR-8899',
        'product_summary': 'Acoustic Rockwool Panels',
        'hs_code': '6806.10',
        'status': 'Inspection scheduled',
        'requested_certificate_type': 'COC',
        'scheduled_inspection_date': '2026-11-20',
        'is_overridden': false,
      };

      final model = InspectionRequestModel.fromJson(json);
      expect(model.requestId, equals(101));
      expect(model.requestCode, equals('INSP-REQ-2026-0001'));
      expect(model.inspectionBodyName, equals('SGS Egypt'));
      expect(model.status, equals('Inspection scheduled'));
      expect(model.scheduledInspectionDate, equals('2026-11-20'));

      final outJson = model.toJson();
      expect(outJson['import_file_id'], equals(50));
      expect(outJson['inspection_body_id'], equals(12));
      expect(outJson['requested_certificate_type'], equals('COC'));
    });

    test('2. InspectionReadinessResult evaluates blockers and warnings', () {
      final readinessJson = {
        'import_file_id': 50,
        'inspection_mandated': true,
        'has_active_request': false,
        'is_ready': false,
        'blockers': ['الفحص إلزامي نظاماً ولم يتم إنشاء طلب فحص ما قبل الشحن'],
        'warnings': [],
      };

      final readiness = InspectionReadinessResult.fromJson(readinessJson);
      expect(readiness.inspectionMandated, isTrue);
      expect(readiness.isReady, isFalse);
      expect(readiness.blockers.length, equals(1));
      expect(readiness.blockers.first, contains('الفحص إلزامي'));
    });

    testWidgets('3. Pillar3InspectionWidget renders Step 7 formal request action button when importFileId is passed', (tester) async {
      final reportNoCtrl = TextEditingController(text: 'RPT-889');
      final notesCtrl = TextEditingController(text: 'Standard GOEIC audit');

      await tester.pumpWidget(
        _buildTestApp(
          Pillar3InspectionWidget(
            importFileId: 50,
            inspectionRequired: true,
            inspectionBody: 'SGS',
            inspectionStatus: 'Pending',
            inspReportNoCtrl: reportNoCtrl,
            inspNotesCtrl: notesCtrl,
            onInspectionRequiredChanged: (_) {},
            onInspectionBodyChanged: (_) {},
            onInspectionStatusChanged: (_) {},
          ),
        ),
      );

      await tester.pumpAndSettle();

      // Check that the Step 7 request button and history button are present
      expect(find.text('إصدار طلب فحص معتمد (Step 7)'), findsOneWidget);
      expect(find.text('سجل طلبات الفحص والمطابقة'), findsOneWidget);
      expect(find.byType(SelectionArea), findsOneWidget);
    });
  });
}
