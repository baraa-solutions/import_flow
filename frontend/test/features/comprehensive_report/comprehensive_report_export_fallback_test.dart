import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/comprehensive_report/models/comprehensive_dossier_model.dart';
import 'package:frontend/features/comprehensive_report/services/comprehensive_report_export_service.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';

Future<String> _buildText(
  WidgetTester tester, {
  required ImportFileModel file,
  ComprehensiveShipmentDossierModel? dossier,
}) async {
  String? generated;
  await tester.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: AppLocalizationsProvider(
          locale: const Locale('ar'),
          child: Builder(
            builder: (context) {
              generated = ComprehensiveReportExportService.buildDossierText(
                context: context,
                file: file,
                dossier: dossier,
              );
              return const SizedBox();
            },
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return generated!;
}

ImportFileModel _baseFile({
  String? hsCode,
  String? productCategory,
  String? portOfLoading,
  String? portOfDischarge,
  String? selectedScenario,
  String? vesselName,
  int? targetFreeDays,
  String? requiredEta,
  String? financialSettlementStatus,
  String? form4No,
}) {
  return ImportFileModel(
    importFileId: 77,
    importFileCode: 'IMP-2026-0077',
    companyName: 'Real Importer Co.',
    supplierName: 'Real Supplier GmbH',
    currentModule: 'STEP_05',
    currentStage: 'Phase 2',
    nextAction: 'Issue ACID',
    createdAt: '2026-12-01T09:00:00Z',
    updatedAt: '2026-12-02T09:00:00Z',
    hsCode: hsCode,
    productCategory: productCategory,
    portOfLoading: portOfLoading,
    portOfDischarge: portOfDischarge,
    selectedScenario: selectedScenario,
    vesselName: vesselName,
    targetFreeDays: targetFreeDays,
    requiredEta: requiredEta,
    financialSettlementStatus: financialSettlementStatus,
    form4No: form4No,
  );
}

void main() {
  group('G-07 ComprehensiveReportExportService hardcoded fallbacks', () {
    testWidgets('uses real shipment fields when present without fabricated fallbacks', (tester) async {
      final file = _baseFile(
        hsCode: '8504400000',
        productCategory: 'Power Inverters',
        portOfLoading: 'Hamburg Port',
        portOfDischarge: 'Sokhna Port',
        selectedScenario: 'Hapag-Lloyd FCL',
        targetFreeDays: 14,
        requiredEta: '2027-01-20',
        financialSettlementStatus: 'SETTLED',
        form4No: 'F4-2026-7788',
      );
      final dossier = ComprehensiveShipmentDossierModel.fromJson({
        'import_file_id': 77,
        'import_file_code': 'IMP-2026-0077',
        'status': 'In Progress',
        'current_stage': 'Phase 2',
        'current_module': 'STEP_05',
        'progress_percent': 35.0,
        'next_action': 'Issue ACID',
        'company_name': 'Real Importer Co.',
        'supplier_name': 'Real Supplier GmbH',
        'smart_reference_card': {
          'product_summary': {
            'hs_code': '8504400000',
            'product_category': 'Power Inverters 500W',
          },
          'route_summary': {
            'origin_port': 'Hamburg Port',
            'destination_port': 'Sokhna Port',
            'shipping_line': 'Hapag-Lloyd',
          },
          'critical_dates': {
            'target_free_days': 14,
            'free_time_status': '14 days confirmed by carrier',
            'required_eta': '2027-01-20',
          },
          'document_status': {
            'attached_documents': ['Commercial Invoice', 'Packing List'],
            'has_coo_attached': true,
          },
        },
      });

      final text = await _buildText(tester, file: file, dossier: dossier);

      expect(text, contains('8504400000'));
      expect(text, contains('Power Inverters 500W'));
      expect(text, contains('Hamburg Port'));
      expect(text, contains('Sokhna Port'));
      expect(text, contains('Hapag-Lloyd'));
      expect(text, contains('14 يوماً للحاويات'));
      expect(text, contains('14 days confirmed by carrier'));
      expect(text, contains('2027-01-20'));
      expect(text, contains('Commercial Invoice | Packing List'));
      expect(text, contains('شهادة المنشأ: مرفقة ومطابقة'));
      expect(text, contains('حالة التسوية المالية: SETTLED'));

      expect(text, isNot(contains('5602290000')));
      expect(text, isNot(contains('PET Acoustic Panels')));
      expect(text, isNot(contains('Shanghai Port')));
      expect(text, isNot(contains('ميناء الإسكندرية / الدخيلة')));
      expect(text, isNot(contains('خط ملاحي معتمد')));
      expect(text, isNot(contains('COST_ALLOCATED')));
    });

    testWidgets('falls back to غير متاح for every missing shipment field', (tester) async {
      final file = _baseFile();

      final text = await _buildText(tester, file: file);

      expect(text, contains('• البند الجمركي: غير متاح'));
      expect(text, contains('• اسم وتصنيف الصنف: غير متاح'));
      expect(text, contains('• ميناء الشحن: غير متاح'));
      expect(text, contains('• ميناء الوصول: غير متاح'));
      expect(text, contains('• الخط الملاحي / الناقل: غير متاح'));
      expect(text, contains('• موعد الوصول المستهدف: غير متاح'));
      expect(text, contains('• فترة السماح المستهدفة: غير متاح'));
      expect(text, contains('• حالة فترة السماح: غير متاح'));
      expect(text, contains('• المستندات المرفقة: غير متاح'));
      expect(text, contains('• شهادة المنشأ: غير متاح'));
      expect(text, contains('• حالة التسوية المالية: غير متاح'));

      expect(text, isNot(contains('null')));
      expect(text, isNot(contains('5602290000')));
      expect(text, isNot(contains('PET Acoustic Panels')));
      expect(text, isNot(contains('Shanghai Port')));
      expect(text, isNot(contains('ميناء الإسكندرية / الدخيلة')));
      expect(text, isNot(contains('خط ملاحي معتمد')));
      expect(text, isNot(contains('COST_ALLOCATED')));
      expect(text, isNot(contains('نطاق آمن')));
      expect(text, isNot(contains('نموذج 4، ACID، الفواتير')));
    });

    testWidgets('treats empty and Unspecified reference card values as غير متاح', (tester) async {
      final file = _baseFile();
      final dossier = ComprehensiveShipmentDossierModel.fromJson({
        'import_file_id': 77,
        'import_file_code': 'IMP-2026-0077',
        'status': 'Open',
        'current_stage': 'Phase 1',
        'current_module': 'STEP_01',
        'progress_percent': 5.0,
        'next_action': 'Review',
        'company_name': 'Real Importer Co.',
        'supplier_name': 'Real Supplier GmbH',
        'smart_reference_card': {
          'product_summary': {
            'hs_code': 'Unspecified',
            'product_category': '  ',
          },
          'route_summary': {
            'origin_port': 'غير محدد',
          },
        },
      });

      final text = await _buildText(tester, file: file, dossier: dossier);

      expect(text, contains('• البند الجمركي: غير متاح'));
      expect(text, contains('• اسم وتصنيف الصنف: غير متاح'));
      expect(text, contains('• ميناء الشحن: غير متاح'));
      expect(text, isNot(contains('Unspecified')));
    });
  });
}
