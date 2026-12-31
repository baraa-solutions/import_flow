import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/services/record_lock_service.dart';
import 'package:frontend/core/widgets/concurrency_conflict_dialog.dart';
import 'package:frontend/core/widgets/record_edit_lock_banner.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/customs_clearance/models/clearance_expense_invoice_model.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_dialogs/clearance_final_release_fallback_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/clearance_dialogs/clearance_form_dialog.dart';
import 'package:frontend/features/customs_clearance/widgets/under_bond_release_dialog.dart';
import 'package:frontend/features/file_closure/models/file_closure_model.dart';
import 'package:frontend/features/file_closure/providers/file_closure_provider.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_documentation/widgets/nafeza_acid_reg/acid_registration_form_service.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';
import 'package:frontend/features/logistics_invoices/repositories/logistics_invoices_repository.dart';

import 'helpers/localized_app.dart';

class _RecordingAdapter implements HttpClientAdapter {
  final List<RequestOptions> requests = [];
  ResponseBody Function(RequestOptions options)? handler;

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    if (handler != null) {
      return handler!(options);
    }
    return ResponseBody.fromString(
      jsonEncode(<String, dynamic>{}),
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }
}

class _StubRecordLockService extends RecordLockService {
  _StubRecordLockService({required this.acquireHandler}) : super(Dio());

  final Future<RecordLockInfo> Function(String entityType, Object entityId) acquireHandler;
  final List<String> acquiredKeys = [];
  final List<String> releasedTokens = [];

  @override
  Future<RecordLockInfo> acquire({
    required String entityType,
    required Object entityId,
  }) {
    acquiredKeys.add('$entityType:$entityId');
    return acquireHandler(entityType, entityId);
  }

  @override
  Future<void> release({
    required String entityType,
    required Object entityId,
    required String lockToken,
  }) async {
    releasedTokens.add(lockToken);
  }
}

class _StubImportFilesNotifier extends StateNotifier<AsyncValue<List<ImportFileModel>>>
    implements ImportFilesNotifier {
  _StubImportFilesNotifier(List<ImportFileModel> files) : super(AsyncValue.data(files));

  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? status,
    String? search,
    int? companyId,
    int? supplierId,
    String? owner,
  }) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _ConflictCustomsClearanceNotifier extends StateNotifier<AsyncValue<List<CustomsClearanceModel>>>
    implements CustomsClearanceNotifier {
  _ConflictCustomsClearanceNotifier(List<CustomsClearanceModel> records)
      : super(AsyncValue.data(records));

  Map<String, dynamic>? lastUpdatePayload;
  int? lastUpdateRecordId;
  int refreshCount = 0;

  @override
  Future<void> refresh() async {
    refreshCount++;
  }

  @override
  Future<CustomsClearanceModel?> updateRecord(int recordId, Map<String, dynamic> payload) async {
    lastUpdateRecordId = recordId;
    lastUpdatePayload = Map<String, dynamic>.from(payload);
    final reqOpts = RequestOptions(path: '/api/v1/customs-clearance/$recordId');
    throw DioException(
      requestOptions: reqOpts,
      type: DioExceptionType.badResponse,
      response: Response(
        requestOptions: reqOpts,
        statusCode: 409,
        data: {
          'detail': {
            'code': ApiErrorCode.recordVersionConflict,
            'message': 'Version mismatch',
            'table': 'customs_clearance_records',
            'record_id': recordId,
            'client_version': payload['version'] ?? 1,
            'server_version': ((payload['version'] as num?)?.toInt() ?? 1) + 1,
            'last_updated_by': 'other_editor',
            'last_updated_at': '2026-12-31T10:00:00Z',
          },
        },
      ),
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  group('Batch C/D model version parsing & serialization', () {
    test('all Batch C P0 models default to version 1 and round-trip explicit version', () {
      final ccLegacy = CustomsClearanceModel.fromJson({
        'customs_clearance_id': 1,
        'clearance_code': 'CC-1',
        'import_file_id': 10,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(ccLegacy.version, 1);
      expect(ccLegacy.toJson()['version'], 1);

      final cc = CustomsClearanceModel.fromJson({
        'customs_clearance_id': 1,
        'clearance_code': 'CC-1',
        'import_file_id': 10,
        'version': 5,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(cc.version, 5);
      expect(cc.toJson()['version'], 5);

      final inv = ClearanceExpenseInvoiceModel.fromJson({
        'invoice_id': 2,
        'invoice_code': 'CEI-2',
        'import_file_id': 10,
        'invoice_number': 'INV-2',
        'invoice_date': '2026-12-01',
        'provider_name': 'Broker',
        'amount_egp': 1000,
        'net_payable_egp': 1000,
        'version': 4,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(inv.version, 4);
      expect(inv.toJson()['version'], 4);

      final acid = AcidRegistrationModel.fromJson({
        'acid_id': 3,
        'acid_code': 'ACID-3',
        'acid_number': '1234567890123456789',
        'importer_name': 'Co',
        'importer_tax_id': '123',
        'exporter_name': 'Exp',
        'exporter_reg_id': '999',
        'exporter_country': 'CN',
        'proforma_invoice_no': 'PI-1',
        'pol_name': 'Shanghai',
        'pod_name': 'Alex',
        'status': 'Requested',
        'version': 6,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(acid.version, 6);
      expect(acid.toJson()['version'], 6);

      final bankDoc = BankingDocumentModel.fromJson({
        'bank_doc_id': 4,
        'bank_doc_code': 'BD-4',
        'doc_type': 'Form 4',
        'bank_name': 'CIB',
        'doc_reference_number': 'REF-4',
        'amount': 5000,
        'issue_date': '2026-12-01',
        'status': 'Requested',
        'version': 3,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(bankDoc.version, 3);
      expect(bankDoc.toJson()['version'], 3);

      final decl = CustomsDeclarationModel.fromJson({
        'declaration_id': 5,
        'declaration_code': 'DEC-5',
        'acid_number': '1234567890123456789',
        'declaration_status': 'Draft Prepared',
        'version': 7,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(decl.version, 7);
      expect(decl.toJson()['version'], 7);

      final closure = ImportFileClosureModel.fromJson({
        'closure_id': 6,
        'closure_code': 'CL-6',
        'import_file_id': 10,
        'closure_checklist': <String, dynamic>{},
        'version': 2,
        'closed_at': '2026-12-01',
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(closure.version, 2);
      expect(closure.toJson()['version'], 2);

      final adv = ClearanceAdvancePaymentModel.fromJson({
        'advance_id': 7,
        'advance_code': 'ADV-7',
        'shipment_id': 10,
        'clearance_partner_id': 3,
        'clearance_partner_name': 'Broker',
        'amount': 2000,
        'currency': 'EGP',
        'exchange_rate': 1,
        'amount_egp': 2000,
        'disbursed_by': 'admin',
        'settled_amount_egp': 0,
        'remaining_amount_egp': 2000,
        'status': 'disbursed',
        'is_active': true,
        'version': 8,
        'created_by': 'admin',
      });
      expect(adv.version, 8);
      expect(adv.toJson()['version'], 8);
    });

    test('under-bond and lab-result payload builders forward version when given', () {
      final ub = buildUnderBondPayload(
        bondRef: 'BG-100',
        releaseDate: DateTime.utc(2026, 12, 31),
        warehouseLocation: 'WH-1',
        version: 4,
      );
      expect(ub['version'], 4);

      final lab = buildLabResultPayload(
        verdict: kLabConforming,
        certificateNumber: 'CERT-9',
        completionDate: DateTime.utc(2026, 12, 31),
        version: 5,
      );
      expect(lab['version'], 5);
    });
  });

  group('Batch D provider version forwarding', () {
    test('delete, restore, pre-form4, and settle calls forward version', () async {
      final adapter = _RecordingAdapter()
        ..handler = (opts) {
          if (opts.path.contains('/customs-clearance/invoices/')) {
            return ResponseBody.fromString('{}', 200, headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
          }
          if (opts.path.endsWith('/customs-clearance') ||
              opts.path.endsWith('/acid-sessions') ||
              opts.path.endsWith('/banking-documents') ||
              opts.path.endsWith('/file-closure')) {
            return ResponseBody.fromString('[]', 200, headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
          }
          if (opts.path.contains('/customs-clearance/')) {
            return ResponseBody.fromString(
              jsonEncode({
                'customs_clearance_id': 1,
                'clearance_code': 'CC-1',
                'import_file_id': 10,
                'version': 3,
                'created_at': '2026-12-01',
                'updated_at': '2026-12-01',
              }),
              200,
              headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
            );
          }
          if (opts.path.contains('/advances/')) {
            return ResponseBody.fromString(
              jsonEncode({
                'settlement_id': 1,
                'advance_id': 7,
                'invoice_id': 9,
                'invoice_code': 'LSI-9',
                'settled_amount_egp': 100,
                'settled_at': '2026-12-31T00:00:00Z',
                'settled_by': 'admin',
              }),
              200,
              headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
            );
          }
          return ResponseBody.fromString('{}', 200, headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
        };
      final dio = Dio()..httpClientAdapter = adapter;

      final ccNotifier = CustomsClearanceNotifier(dio);
      await ccNotifier.deleteClearanceInvoice(12, 10, version: 3);
      await ccNotifier.softDeleteRecord(1, version: 4);
      await ccNotifier.restoreRecord(1, version: 5);
      await ccNotifier.recordTariffCoding(
        customsClearanceId: 1,
        tariffCodingDate: '2026-12-31',
        version: 6,
      );
      await ccNotifier.recordBankLinkAccepted(
        customsClearanceId: 1,
        bankLinkAcceptedDate: '2026-12-31',
        version: 7,
      );
      await ccNotifier.requestDutyPayment(
        customsClearanceId: 1,
        dutyPaymentRequestedDate: '2026-12-31',
        version: 8,
      );

      final acidNotifier = AcidSessionsNotifier(dio);
      await acidNotifier.softDeleteAcidSession(3, version: 2);
      await acidNotifier.restoreAcidSession(3, version: 3);

      final bankNotifier = BankingDocumentsNotifier(dio);
      await bankNotifier.deleteBankingDocument(4, version: 5);

      final closureNotifier = FileClosureNotifier(dio);
      await closureNotifier.softDeleteClosure(6, version: 9);
      await closureNotifier.restoreClosure(6, version: 10);

      final logRepo = LogisticsInvoicesRepository(dio);
      await logRepo.settleClearanceAdvance(
        7,
        {'invoice_id': 9, 'settled_amount_egp': 100.0},
        version: 11,
      );

      expect(
        adapter.requests.firstWhere((r) => r.method == 'DELETE' && r.path.contains('/invoices/12')).queryParameters['version'],
        3,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'DELETE' && r.path.endsWith('/customs-clearance/1')).queryParameters['version'],
        4,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'PATCH' && r.path.endsWith('/customs-clearance/1/restore')).queryParameters['version'],
        5,
      );
      expect(
        (adapter.requests.firstWhere((r) => r.path.endsWith('/tariff-coding')).data as Map)['version'],
        6,
      );
      expect(
        (adapter.requests.firstWhere((r) => r.path.endsWith('/bank-link-accepted')).data as Map)['version'],
        7,
      );
      expect(
        (adapter.requests.firstWhere((r) => r.path.endsWith('/request-duty-payment')).data as Map)['version'],
        8,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'DELETE' && r.path.endsWith('/acid-sessions/3')).queryParameters['version'],
        2,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'PATCH' && r.path.endsWith('/acid-sessions/3/restore')).queryParameters['version'],
        3,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'DELETE' && r.path.endsWith('/banking-documents/4')).queryParameters['version'],
        5,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'DELETE' && r.path.endsWith('/file-closure/6')).queryParameters['version'],
        9,
      );
      expect(
        adapter.requests.firstWhere((r) => r.method == 'PATCH' && r.path.endsWith('/file-closure/6/restore')).queryParameters['version'],
        10,
      );
      expect(
        (adapter.requests.firstWhere((r) => r.path.endsWith('/advances/7/settle')).data as Map)['version'],
        11,
      );
    });
  });

  group('Batch D localization & lock banner wiring', () {
    test('open-for-editing AR/EN localized strings format user and time', () {
      expect(
        RecordEditLockBanner.formatOpenForEditingMessage(
          isArabic: true,
          user: 'أحمد',
          lockedAt: '10:30',
        ),
        'مفتوح للتعديل بواسطة أحمد منذ 10:30',
      );
      expect(
        RecordEditLockBanner.formatOpenForEditingMessage(
          isArabic: false,
          user: 'Ahmed',
          lockedAt: '10:30',
        ),
        'Open for editing by Ahmed since 10:30',
      );

      final arMsg = ApiErrorText.lockMessageForCode(
        const AppLocalizationsAr(),
        ApiErrorCode.recordLockedByAnotherUser,
        detail: {'locked_by_name': 'سارة', 'locked_at': '2026-12-31T10:30:00Z'},
      );
      final enMsg = ApiErrorText.lockMessageForCode(
        const AppLocalizationsEn(),
        ApiErrorCode.recordLockedByAnotherUser,
        detail: {'locked_by_name': 'Sara', 'locked_at': '2026-12-31T10:30:00Z'},
      );
      expect(arMsg, 'مفتوح للتعديل بواسطة سارة منذ 2026-12-31T10:30:00Z');
      expect(enMsg, 'Open for editing by Sara since 2026-12-31T10:30:00Z');
    });

    testWidgets('ClearanceFormDialog shows lock banner, disables save, and gates force-unlock to ADMIN',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final record = CustomsClearanceModel(
        customsClearanceId: 55,
        clearanceCode: 'CC-55',
        importFileId: 10,
        version: 3,
        createdAt: '2026-12-01',
        updatedAt: '2026-12-01',
      );
      final file = ImportFileModel.fromJson({
        'import_file_id': 10,
        'import_file_code': 'IMP-10',
        'company_name': 'Co',
        'supplier_name': 'Sup',
        'current_module': 'CC',
        'current_stage': 'S',
        'next_action': 'N',
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });

      final lockService = _StubRecordLockService(
        acquireHandler: (entityType, entityId) async => RecordLockInfo(
          entityType: entityType,
          entityId: entityId,
          lockedBy: 'mona',
          lockedByName: 'Mona Ali',
          lockedAt: DateTime.utc(2026, 12, 31, 9, 15),
          isOwner: false,
        ),
      );

      // Non-admin: sees banner, NO force-unlock button, save disabled
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            recordLockServiceProvider.overrideWithValue(lockService),
            customsClearanceProvider.overrideWith((ref) => _ConflictCustomsClearanceNotifier([record])),
            importFilesProvider.overrideWith((ref) => _StubImportFilesNotifier([file])),
            currentPermissionsProvider.overrideWith(
              (ref) async => const PermissionSet({'customs_clearance.view'}, 'STAFF'),
            ),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceFormDialog(recordToEdit: record)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(lockService.acquiredKeys, contains('customs_clearance_records:55'));
      expect(find.byKey(const Key('record_edit_lock_banner')), findsOneWidget);
      expect(find.textContaining('Mona Ali'), findsOneWidget);
      expect(find.byKey(const Key('record_lock_force_unlock_btn')), findsNothing);

      final saveLabel = const AppLocalizationsEn().customsClearanceSaveRecordBtn;
      final saveButton = tester.widget<ElevatedButton>(
        find.ancestor(
          of: find.text(saveLabel),
          matching: find.byType(ElevatedButton),
        ),
      );
      expect(saveButton.onPressed, isNull);

      // Admin: sees force-unlock button
      await tester.pumpWidget(
        ProviderScope(
          key: const ValueKey('admin-scope'),
          overrides: [
            recordLockServiceProvider.overrideWithValue(lockService),
            customsClearanceProvider.overrideWith((ref) => _ConflictCustomsClearanceNotifier([record])),
            importFilesProvider.overrideWith((ref) => _StubImportFilesNotifier([file])),
            currentPermissionsProvider.overrideWith(
              (ref) async => const PermissionSet({RecordLockConstants.forceUnlockPermission}, 'ADMIN'),
            ),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceFormDialog(recordToEdit: record)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('record_lock_force_unlock_btn')), findsOneWidget);
    });

    testWidgets('ClearanceFormDialog sends version and opens ConcurrencyConflictDialog on 409 preserving draft',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final record = CustomsClearanceModel(
        customsClearanceId: 77,
        clearanceCode: 'CC-77',
        importFileId: 10,
        declaration46No: 'OLD-46',
        version: 2,
        createdAt: '2026-12-01',
        updatedAt: '2026-12-01',
      );
      final file = ImportFileModel.fromJson({
        'import_file_id': 10,
        'import_file_code': 'IMP-10',
        'company_name': 'Co',
        'supplier_name': 'Sup',
        'current_module': 'CC',
        'current_stage': 'S',
        'next_action': 'N',
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });

      final ccNotifier = _ConflictCustomsClearanceNotifier([record]);
      final lockService = _StubRecordLockService(
        acquireHandler: (entityType, entityId) async => RecordLockInfo(
          lockToken: 'tok-77',
          entityType: entityType,
          entityId: entityId,
          lockedBy: 'me',
          lockedByName: 'Me',
          lockedAt: DateTime.utc(2026, 12, 31, 9, 0),
          isOwner: true,
        ),
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            recordLockServiceProvider.overrideWithValue(lockService),
            customsClearanceProvider.overrideWith((ref) => ccNotifier),
            importFilesProvider.overrideWith((ref) => _StubImportFilesNotifier([file])),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceFormDialog(recordToEdit: record)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Edit declaration 46 field -> user's draft
      final declField = find.widgetWithText(TextFormField, 'OLD-46');
      expect(declField, findsOneWidget);
      await tester.enterText(declField, 'USER-DRAFT-46');
      await tester.pumpAndSettle();

      final saveLabel = const AppLocalizationsEn().customsClearanceSaveRecordBtn;
      await tester.tap(find.text(saveLabel));
      await tester.pumpAndSettle();

      expect(ccNotifier.lastUpdateRecordId, 77);
      expect(ccNotifier.lastUpdatePayload?['version'], 2);
      expect(ccNotifier.lastUpdatePayload?['declaration_46_no'], 'USER-DRAFT-46');
      expect(find.byType(ConcurrencyConflictDialog), findsOneWidget);

      // Keep and review -> dialog closes and user's typed draft is preserved
      await tester.tap(find.text('Review Form'));
      await tester.pumpAndSettle();

      expect(find.byType(ConcurrencyConflictDialog), findsNothing);
      expect(find.widgetWithText(TextFormField, 'USER-DRAFT-46'), findsOneWidget);
    });
  });

  group('Batch D Round 2 regression tests', () {
    test('scoped X-Edit-Lock-Token never poisons unrelated mutating requests', () async {
      final lockService = _StubRecordLockService(
        acquireHandler: (entityType, entityId) async => RecordLockInfo(
          lockToken: 'tok-$entityType-$entityId',
          entityType: entityType,
          entityId: entityId,
          lockedBy: 'me',
          isOwner: true,
        ),
      );
      final container = ProviderContainer(
        overrides: [recordLockServiceProvider.overrideWithValue(lockService)],
      );
      addTearDown(container.dispose);

      // Acquire lock on import_files:1 through the real family provider (syncActiveToken: false).
      const key = RecordLockKey(entityType: 'import_files', entityId: 1);
      final sub = container.listen(recordLockControllerProvider(key), (_, __) {});
      addTearDown(sub.close);
      await container.read(recordLockControllerProvider(key).notifier).acquire();

      final registry = container.read(editLockTokenRegistryProvider);
      expect(
        registry.resolve(RequestOptions(method: 'PUT', path: '/api/v1/import-files/1')),
        'tok-import_files-1',
      );
      expect(
        registry.resolve(RequestOptions(method: 'DELETE', path: '/api/v1/customs-clearance/invoices/99')),
        isNull,
      );
      expect(
        registry.resolve(RequestOptions(method: 'PUT', path: '/api/v1/import-files/2')),
        isNull,
      );
      expect(
        registry.resolve(RequestOptions(
          method: 'POST',
          path: '/api/v1/some-unscoped-endpoint',
        )),
        isNull,
      );

      // Body-keyed customs clearance action matches its locked record.
      const ccKey = RecordLockKey(entityType: 'customs_clearance_records', entityId: 55);
      final ccSub = container.listen(recordLockControllerProvider(ccKey), (_, __) {});
      addTearDown(ccSub.close);
      await container.read(recordLockControllerProvider(ccKey).notifier).acquire();

      expect(
        registry.resolve(RequestOptions(
          method: 'POST',
          path: '/api/v1/customs-clearance/tariff-coding',
          data: {'customs_clearance_id': 55},
        )),
        'tok-customs_clearance_records-55',
      );
      expect(
        registry.resolve(RequestOptions(
          method: 'POST',
          path: '/api/v1/customs-clearance/tariff-coding',
          data: {'customs_clearance_id': 99},
        )),
        isNull,
      );

      // Explicit kEditLockKeyExtra never falls back to a different token.
      registry.setActiveToken('legacy-global-token');
      expect(
        registry.resolve(RequestOptions(
          method: 'PUT',
          path: '/api/v1/import-files/9',
          extra: {kEditLockKeyExtra: 'import_files:9'},
        )),
        isNull,
      );
      registry.setActiveToken(null);

      // Verify full Dio interceptor integration end-to-end (with syncActiveToken: false).
      final dio = container.read(dioProvider);
      final seenHeaders = <String, String?>{};
      dio.httpClientAdapter = _RecordingAdapter()
        ..handler = (opts) {
          seenHeaders['${opts.method} ${opts.path}'] =
              opts.headers[kEditLockTokenHeader]?.toString();
          return ResponseBody.fromString(
            '{}',
            200,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        };
      await dio.put<dynamic>('/api/v1/import-files/1', data: {'notes': 'ok'});
      await dio.delete<dynamic>('/api/v1/customs-clearance/invoices/99');
      expect(
        seenHeaders.entries.firstWhere((e) => e.key.startsWith('PUT ') && e.key.endsWith('/import-files/1')).value,
        'tok-import_files-1',
      );
      expect(
        seenHeaders.entries.firstWhere((e) => e.key.startsWith('DELETE ') && e.key.endsWith('/customs-clearance/invoices/99')).value,
        isNull,
      );
    });

    test('resolveEditLockRegistryKey maps all canonical BATCH-D-BE routes', () {
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/import-files/11')),
        'import_files:11',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/customs-clearance/22')),
        'customs_clearance_records:22',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/customs-clearance/invoices/33')),
        'clearance_expense_invoices:33',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/customs-clearance/adjustments/44')),
        'customs_declaration_adjustments:44',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/customs-clearance/lock-declaration/22')),
        'customs_clearance_records:22',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/customs-clearance/exemption-resolution/22')),
        'customs_clearance_records:22',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/import-documentation/acid-sessions/55')),
        'acid_registration_sessions:55',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/import-documentation/banking-documents/66')),
        'banking_document_sessions:66',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/bank-form4/77')),
        'bank_form4_records:77',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/logistics-invoices/88')),
        'logistics_service_invoices:88',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/logistics-invoices/advances/99/settle')),
        'clearance_advance_payments:99',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/file-closure/12')),
        'file_closure_records:12',
      );
      expect(
        resolveEditLockRegistryKey(RequestOptions(path: '/api/v1/financial-settlement/34')),
        'financial_settlement_records:34',
      );
    });

    testWidgets('AcidRegistrationFormService matches editingAcidSessionId before importFileId and honors explicit version',
        (tester) async {
      final adapter = _RecordingAdapter()
        ..handler = (opts) => ResponseBody.fromString(
              jsonEncode({
                'acid_id': 202,
                'acid_code': 'ACID-202',
                'acid_number': '1234567890123456789',
                'importer_name': 'Co',
                'importer_tax_id': '123',
                'exporter_name': 'Exp',
                'exporter_reg_id': '999',
                'exporter_country': 'CN',
                'proforma_invoice_no': 'PI-2',
                'pol_name': 'Shanghai',
                'pod_name': 'Alex',
                'status': 'Requested',
                'version': 9,
                'created_at': '2026-12-01',
                'updated_at': '2026-12-01',
              }),
              200,
              headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
            );
      final dio = Dio()..httpClientAdapter = adapter;

      final s1 = AcidRegistrationModel.fromJson({
        'acid_id': 101,
        'acid_code': 'ACID-101',
        'acid_number': '1111111111111111111',
        'import_file_id': 10,
        'importer_name': 'Co',
        'importer_tax_id': '123',
        'exporter_name': 'Exp',
        'exporter_reg_id': '999',
        'exporter_country': 'CN',
        'proforma_invoice_no': 'PI-1',
        'pol_name': 'Shanghai',
        'pod_name': 'Alex',
        'status': 'Requested',
        'is_active': true,
        'version': 2,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      final s2 = AcidRegistrationModel.fromJson({
        'acid_id': 202,
        'acid_code': 'ACID-202',
        'acid_number': '2222222222222222222',
        'import_file_id': 10,
        'importer_name': 'Co',
        'importer_tax_id': '123',
        'exporter_name': 'Exp',
        'exporter_reg_id': '999',
        'exporter_country': 'CN',
        'proforma_invoice_no': 'PI-2',
        'pol_name': 'Shanghai',
        'pod_name': 'Alex',
        'status': 'Requested',
        'is_active': true,
        'version': 7,
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });

      final acidNotifier = _StubAcidSessionsNotifier(dio, [s1, s2]);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [acidSessionsProvider.overrideWith((ref) => acidNotifier)],
          child: localizedApp(
            locale: AppLocales.english,
            home: Consumer(
              builder: (context, ref, _) => Scaffold(
                body: ElevatedButton(
                  onPressed: () => AcidRegistrationFormService.submitAcidRequest(
                    context: context,
                    ref: ref,
                    selectedImportFileId: 10,
                    editingAcidSessionId: 202,
                    editingAcidCode: 'ACID-202',
                    editingAcidSessionVersion: 8,
                    payload: {'import_file_id': 10},
                    onSaved: null,
                  ),
                  child: const Text('Submit Acid'),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Submit Acid'));
      await tester.pumpAndSettle();

      expect(acidNotifier.lastUpdateId, 202);
      expect(acidNotifier.lastUpdatePayload?['version'], 8);
    });

    testWidgets('ClearanceFinalReleaseFallbackDialog opens ConcurrencyConflictDialog on 409',
        (tester) async {
      final record = CustomsClearanceModel(
        customsClearanceId: 88,
        clearanceCode: 'CC-88',
        importFileId: 10,
        releasePermitNo: 'REL-OLD',
        version: 4,
        createdAt: '2026-12-01',
        updatedAt: '2026-12-01',
      );
      final lockService = _StubRecordLockService(
        acquireHandler: (entityType, entityId) async => RecordLockInfo(
          lockToken: 'tok-88',
          entityType: entityType,
          entityId: entityId,
          lockedBy: 'me',
          isOwner: true,
        ),
      );
      final ccNotifier = _CompleteRelease409Notifier([record]);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            recordLockServiceProvider.overrideWithValue(lockService),
            customsClearanceProvider.overrideWith((ref) => ccNotifier),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(body: ClearanceFinalReleaseFallbackDialog(record: record)),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(lockService.acquiredKeys, contains('customs_clearance_records:88'));
      final permitField = find.widgetWithText(TextFormField, 'REL-OLD');
      await tester.enterText(permitField, 'REL-DRAFT');
      await tester.pumpAndSettle();

      await tester.tap(find.text(const AppLocalizationsEn().customsClearanceConfirmReleaseBtn));
      await tester.pumpAndSettle();

      expect(ccNotifier.lastPayload?['version'], 4);
      expect(find.byType(ConcurrencyConflictDialog), findsOneWidget);
      await tester.tap(find.text('Review Form'));
      await tester.pumpAndSettle();
      expect(find.widgetWithText(TextFormField, 'REL-DRAFT'), findsOneWidget);
    });
  });
}

class _StubAcidSessionsNotifier extends StateNotifier<AsyncValue<List<AcidRegistrationModel>>>
    implements AcidSessionsNotifier {
  final Dio _unused;
  _StubAcidSessionsNotifier(this._unused, List<AcidRegistrationModel> initial)
      : super(AsyncValue.data(initial));

  int? lastUpdateId;
  Map<String, dynamic>? lastUpdatePayload;

  @override
  Future<AcidRegistrationModel?> updateAcidSession(int acidId, Map<String, dynamic> payload) async {
    lastUpdateId = acidId;
    lastUpdatePayload = Map<String, dynamic>.from(payload);
    final _ = _unused;
    return state.valueOrNull?.where((s) => s.acidId == acidId).firstOrNull;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _CompleteRelease409Notifier extends StateNotifier<AsyncValue<List<CustomsClearanceModel>>>
    implements CustomsClearanceNotifier {
  _CompleteRelease409Notifier(List<CustomsClearanceModel> records)
      : super(AsyncValue.data(records));

  Map<String, dynamic>? lastPayload;

  @override
  Future<CustomsClearanceModel?> completeRelease(int recordId, Map<String, dynamic> payload) async {
    lastPayload = Map<String, dynamic>.from(payload);
    final reqOpts = RequestOptions(path: '/api/v1/customs-clearance/$recordId/complete-release');
    throw DioException(
      requestOptions: reqOpts,
      type: DioExceptionType.badResponse,
      response: Response(
        requestOptions: reqOpts,
        statusCode: 409,
        data: {
          'detail': {
            'code': ApiErrorCode.recordVersionConflict,
            'message': 'Conflict',
            'table': 'customs_clearance_records',
            'record_id': recordId,
            'client_version': payload['version'] ?? 1,
            'server_version': ((payload['version'] as num?)?.toInt() ?? 1) + 1,
          },
        },
      ),
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}
