import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/import_documentation/models/original_documents_collection_model.dart';
import 'package:frontend/features/import_documentation/models/supplier_request_letter_model.dart';
import 'package:frontend/features/import_documentation/widgets/supplier_request_letter_form.dart';

void main() {
  group('Supplier Request Letter Model Tests', () {
    test('SupplierApprovedDocItemModel fromJson and toJson', () {
      final json = {
        'document_type': 'COMMERCIAL_INVOICE',
        'document_name': 'Commercial Invoice',
        'document_number': 'INV-2026-99',
        'status': 'APPROVED',
        'approved_at': '2026-11-17T12:00:00Z',
        'is_mandatory': true,
      };

      final item = SupplierApprovedDocItemModel.fromJson(json);
      expect(item.documentType, 'COMMERCIAL_INVOICE');
      expect(item.documentName, 'Commercial Invoice');
      expect(item.documentNumber, 'INV-2026-99');
      expect(item.status, 'APPROVED');
      expect(item.isMandatory, isTrue);

      final outJson = item.toJson();
      expect(outJson['document_type'], 'COMMERCIAL_INVOICE');
      expect(outJson['document_number'], 'INV-2026-99');
    });

    test('SupplierRequestStatusModel fromJson when can_generate is true', () {
      final json = {
        'can_generate': true,
        'cannot_generate_reason': null,
        'is_approved': true,
        'import_file_id': 101,
        'import_file_code': 'IMP-2026-001',
        'supplier_name': 'Global Trading Corp',
        'supplier_email': 'export@globaltrading.com',
        'acid_number': '2611171234567890',
        'po_number': 'PO-888',
        'pi_number': 'PI-999',
        'approved_documents': [
          {
            'document_type': 'COMMERCIAL_INVOICE',
            'document_name': 'Commercial Invoice',
            'document_number': 'INV-01',
            'status': 'APPROVED',
            'is_mandatory': true,
          },
          {
            'document_type': 'PACKING_LIST',
            'document_name': 'Packing List',
            'status': 'APPROVED',
            'is_mandatory': true,
          }
        ],
        'existing_letter_id': 45,
        'existing_letter_code': 'LET-2026-0045',
        'request_sent': true,
        'sent_date': '2026-11-17',
        'sent_method': 'Email',
        'supplier_responded': false,
        'email_subject': 'URGENT: Request for Final Originals - IMP-2026-001',
        'email_body': 'Dear Supplier, Please dispatch originals.',
        'mailto_link': 'mailto:export@globaltrading.com?subject=Test',
      };

      final model = SupplierRequestStatusModel.fromJson(json);
      expect(model.canGenerate, isTrue);
      expect(model.isApproved, isTrue);
      expect(model.importFileId, 101);
      expect(model.importFileCode, 'IMP-2026-001');
      expect(model.supplierName, 'Global Trading Corp');
      expect(model.approvedDocuments.length, 2);
      expect(model.requestSent, isTrue);
      expect(model.sentDate, '2026-11-17');
      expect(model.sentMethod, 'Email');
      expect(model.existingLetterCode, 'LET-2026-0045');
    });

    test('MarkSupplierRequestSentModel toJson payload formatting', () {
      const model = MarkSupplierRequestSentModel(
        importFileId: 101,
        sentDate: '2026-11-17',
        sentMethod: 'Courier',
        followupDueDate: '2026-11-24',
        supplierResponded: true,
        responseDate: '2026-11-18',
        responseNotes: 'DHL AWB #123456789',
        notes: 'Sent via priority DHL service',
      );

      final json = model.toJson();
      expect(json['import_file_id'], 101);
      expect(json['sent_date'], '2026-11-17');
      expect(json['sent_method'], 'Courier');
      expect(json['followup_due_date'], '2026-11-24');
      expect(json['supplier_responded'], isTrue);
      expect(json['response_date'], '2026-11-18');
      expect(json['response_notes'], 'DHL AWB #123456789');
    });

    test('OriginalDocumentsCollectionSessionModel enriched fields serialization', () {
      final json = {
        'collection_id': 1,
        'collection_code': 'ODC-2026-0001',
        'import_file_id': 101,
        'import_file_code': 'IMP-2026-001',
        'status': 'DRAFT',
        'couriers_list': [],
        'documents_list': [],
        'total_documents_count': 0,
        'received_documents_count': 0,
        'verified_documents_count': 0,
        'pending_documents_count': 0,
        'completion_percentage': 0.0,
        'is_active': true,
        'created_at': '2026-11-17T10:00:00Z',
        'created_by': 'admin',
        'updated_at': '2026-11-17T10:00:00Z',
        'updated_by': 'admin',
        'supplier_request_sent': true,
        'supplier_request_sent_date': '2026-11-17',
        'supplier_request_sent_method': 'Email',
        'supplier_responded': true,
        'supplier_response_date': '2026-11-18',
        'supplier_response_notes': 'Documents dispatched via DHL',
        'supplier_request_letter_code': 'LET-2026-0045',
      };

      final session = OriginalDocumentsCollectionSessionModel.fromJson(json);
      expect(session.supplierRequestSent, isTrue);
      expect(session.supplierRequestSentDate, '2026-11-17');
      expect(session.supplierRequestSentMethod, 'Email');
      expect(session.supplierResponded, isTrue);
      expect(session.supplierResponseDate, '2026-11-18');
      expect(session.supplierResponseNotes, 'Documents dispatched via DHL');
      expect(session.supplierRequestLetterCode, 'LET-2026-0045');

      final outJson = session.toJson();
      expect(outJson['supplier_request_sent'], isTrue);
      expect(outJson['supplier_request_letter_code'], 'LET-2026-0045');
    });
  });

  group('Supplier Request Letter Form Widgets Tests', () {
    testWidgets('Renders SupplierRequestEmailActions and action buttons', (tester) async {
      const status = SupplierRequestStatusModel(
        canGenerate: true,
        isApproved: true,
        importFileId: 101,
        importFileCode: 'IMP-2026-001',
        supplierName: 'Global Supplier Ltd',
        supplierEmail: 'export@supplier.com',
        emailSubject: 'Test Subject',
        emailBody: 'Test Body',
        mailtoLink: 'mailto:export@supplier.com',
      );

      bool letterGenerated = false;

      await tester.pumpWidget(
        MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Scaffold(
              body: SupplierRequestEmailActions(
                status: status,
                isSaving: false,
                onGenerateLetter: () => letterGenerated = true,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Copy-Ready Email'), findsOneWidget);
      expect(find.text('نسخ عنوان الإيميل (Subject)'), findsOneWidget);
      expect(find.text('نسخ نص الإيميل (Body)'), findsOneWidget);
      expect(find.text('فتح برنامج البريد (Mailto)'), findsOneWidget);
      expect(find.text('إصدار وتسجيل الخطاب الرسمي'), findsOneWidget);

      await tester.tap(find.text('إصدار وتسجيل الخطاب الرسمي'));
      expect(letterGenerated, isTrue);
    });

    testWidgets('Renders SupplierRequestMarkSentForm and triggers save', (tester) async {
      tester.view.physicalSize = const Size(1280, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final sentDateCtrl = TextEditingController(text: '2026-11-17');
      final dueDateCtrl = TextEditingController(text: '2026-11-24');
      final respDateCtrl = TextEditingController(text: '2026-11-18');
      final respNotesCtrl = TextEditingController(text: 'Tracking #12345');
      final notesCtrl = TextEditingController();

      bool saveCalled = false;
      bool respondedVal = false;

      await tester.pumpWidget(
        MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Scaffold(
              body: StatefulBuilder(
                builder: (context, setState) {
                  return SupplierRequestMarkSentForm(
                    sentDateController: sentDateCtrl,
                    dueDateController: dueDateCtrl,
                    responseDateController: respDateCtrl,
                    responseNotesController: respNotesCtrl,
                    notesController: notesCtrl,
                    sentMethod: 'Email',
                    supplierResponded: respondedVal,
                    isSaving: false,
                    onMethodChanged: (_) {},
                    onRespondedChanged: (v) => setState(() => respondedVal = v ?? false),
                    onSave: () => saveCalled = true,
                  );
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Mark as Sent & Smart Task Link'), findsOneWidget);
      expect(find.text('حفظ حالة الإرسال وتحديث المهمة الذكية'), findsOneWidget);

      await tester.tap(find.text('حفظ حالة الإرسال وتحديث المهمة الذكية'));
      expect(saveCalled, isTrue);
    });
  });
}
