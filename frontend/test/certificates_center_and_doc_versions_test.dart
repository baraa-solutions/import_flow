import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/widgets/certificate_expiry_badge.dart';
import 'package:frontend/features/certifications/models/unified_certificate_model.dart';
import 'package:frontend/features/certifications/providers/certificates_center_provider.dart';
import 'package:frontend/features/certifications/screens/certificates_center_screen.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_documentation/widgets/document_version_history_dialog.dart';

void main() {
  test('UnifiedCertificatesCenterModel & DocumentVersionModel parse JSON', () {
    final center = UnifiedCertificatesCenterModel.fromJson({
      'summary': {
        'total_count': 2,
        'valid_count': 1,
        'expiring_soon_count': 1,
        'expired_count': 0,
        'no_expiry_count': 0,
        'by_type': {'ILAC': 1, 'ISO': 1},
      },
      'items': [
        {
          'uid': 'rec:1',
          'source_table': 'certificate_records',
          'source_id': 1,
          'record_id': 1,
          'certificate_type': 'ILAC',
          'certificate_number': 'ILAC-001',
          'title': 'ILAC Lab Test',
          'issuing_body': 'SGS',
          'holder_type': 'COMPANY',
          'holder_name': 'Nile Trade',
          'expiry_date': '2027-06-01',
          'days_remaining': 120,
          'expiry_status': 'VALID',
          'is_editable': true,
        },
      ],
    });

    expect(center.summary.totalCount, 2);
    expect(center.items.single.certificateType, 'ILAC');
    expect(center.items.single.isEditable, isTrue);

    final ver = DocumentVersionModel.fromJson({
      'version_id': 10,
      'document_id': 3,
      'version_number': 2,
      'file_name': 'invoice_v2.pdf',
      'file_size_bytes': 2048,
      'is_current': true,
      'uploaded_by': 'admin',
      'uploaded_at': '2026-12-12T10:00:00Z',
    });
    expect(ver.versionNumber, 2);
    expect(ver.isCurrent, isTrue);
    expect(ver.fileName, 'invoice_v2.pdf');
  });

  testWidgets('CertificatesCenterScreen displays summary metrics and CertificateExpiryBadge',
      (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final now = DateTime.now();
    final centerData = UnifiedCertificatesCenterModel(
      summary: const UnifiedCertificatesSummaryModel(
        totalCount: 2,
        validCount: 0,
        expiringSoonCount: 1,
        expiredCount: 1,
      ),
      items: [
        UnifiedCertificateItemModel(
          uid: 'rec:1',
          sourceTable: 'certificate_records',
          sourceId: 1,
          recordId: 1,
          certificateType: 'ILAC',
          certificateNumber: 'ILAC-77',
          title: 'ILAC Accreditation',
          issuingBody: 'EGAC',
          holderType: 'COMPANY',
          holderName: 'Nile Import SAE',
          expiryDate: now.add(const Duration(days: 10)).toIso8601String().substring(0, 10),
          daysRemaining: 10,
          expiryStatus: 'EXPIRING_SOON',
          isEditable: true,
        ),
        UnifiedCertificateItemModel(
          uid: 'rec:2',
          sourceTable: 'certificate_records',
          sourceId: 2,
          recordId: 2,
          certificateType: 'EUR1',
          certificateNumber: 'EUR1-99',
          title: 'EUR.1 Movement Cert',
          issuingBody: 'Customs EU',
          holderType: 'SHIPMENT',
          holderName: 'IMP-2026-001',
          expiryDate: now.subtract(const Duration(days: 4)).toIso8601String().substring(0, 10),
          daysRemaining: -4,
          expiryStatus: 'EXPIRED',
          isEditable: true,
        ),
      ],
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          certificatesCenterProvider.overrideWith(
            (ref) => _StubCertificatesCenterNotifier(centerData),
          ),
        ],
        child: const MaterialApp(
          home: AppLocalizationsProvider(
            locale: Locale('en'),
            child: CertificatesCenterScreen(),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Unified Certificates Center'), findsOneWidget);
    expect(find.text('ILAC-77'), findsOneWidget);
    expect(find.text('EUR1-99'), findsOneWidget);
    expect(find.byType(CertificateExpiryBadge), findsNWidgets(2));
    expect(find.byType(SelectionArea), findsWidgets);
  });

  testWidgets('DocumentVersionHistoryDialog renders versions and rollback button on older versions only',
      (tester) async {
    tester.view.physicalSize = const Size(1280, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final doc = ShipmentDocumentModel(
      documentId: 7,
      documentCode: 'DOC-2026-0007',
      docName: 'Commercial Invoice',
      docNumber: 'CI-2026-7',
      issueDate: '2026-12-01',
      status: 'Approved',
      createdAt: '2026-12-01T10:00:00Z',
      updatedAt: '2026-12-12T10:00:00Z',
    );

    final versions = [
      DocumentVersionModel(
        versionId: 2,
        documentId: 7,
        versionNumber: 2,
        fileName: 'ci_v2.pdf',
        fileSizeBytes: 4096,
        isCurrent: true,
        uploadedBy: 'admin',
        uploadedAt: '2026-12-12T10:00:00Z',
      ),
      DocumentVersionModel(
        versionId: 1,
        documentId: 7,
        versionNumber: 1,
        fileName: 'ci_v1.pdf',
        fileSizeBytes: 2048,
        isCurrent: false,
        uploadedBy: 'operator',
        uploadedAt: '2026-12-10T10:00:00Z',
      ),
    ];

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          documentVersionsProvider(7).overrideWith((ref) async => versions),
        ],
        child: MaterialApp(
          home: AppLocalizationsProvider(
            locale: const Locale('en'),
            child: Scaffold(
              body: DocumentVersionHistoryDialog(document: doc),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('v2'), findsOneWidget);
    expect(find.text('v1'), findsOneWidget);
    expect(find.text('ci_v2.pdf'), findsOneWidget);
    expect(find.text('ci_v1.pdf'), findsOneWidget);
    // Rollback button appears only on non-current version (v1)
    expect(find.text('Restore Version'), findsOneWidget);
    expect(find.text('Current'), findsOneWidget);
  });
}

class _StubCertificatesCenterNotifier extends StateNotifier<AsyncValue<UnifiedCertificatesCenterModel>>
    implements CertificatesCenterNotifier {
  _StubCertificatesCenterNotifier(UnifiedCertificatesCenterModel initial)
      : super(AsyncValue.data(initial));

  @override
  Future<void> createRecord(Map<String, dynamic> payload) async {}

  @override
  Future<void> deleteRecord(int recordId) async {}

  @override
  Future<void> fetchCenter({String? certificateType, String? expiryStatus, String? search}) async {}

  @override
  Future<int> runExpiryCheck() async => 0;

  @override
  Future<void> setFilters({String? certificateType, String? expiryStatus, String? search}) async {}

  @override
  Future<void> updateRecord(int recordId, Map<String, dynamic> payload) async {}
}
