import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/auth/models/rbac_models.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/auth/providers/rbac_provider.dart';
import 'package:frontend/features/auth/providers/users_provider.dart';
import 'package:frontend/features/auth/screens/users_management_screen.dart';
import 'package:frontend/features/auth/widgets/users_management/user_form_dialog.dart';
import 'package:frontend/features/home/widgets/home_collapsed_rail.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_documentation/widgets/coo_review/coo_review_verification_card.dart';
import 'package:frontend/features/import_documentation/widgets/inspection_review/inspection_review_controllers.dart';
import 'package:frontend/features/import_documentation/widgets/inspection_review/inspection_review_findings_table.dart';
import 'package:frontend/features/import_documentation/widgets/invoice_bl_matcher/invoice_bl_matcher_discrepancy_banner.dart';
import 'package:frontend/features/import_documentation/widgets/material_exception_dialog.dart';

class _MockAdapter implements HttpClientAdapter {
  final ResponseBody Function(RequestOptions options) handler;

  _MockAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    return handler(options);
  }

  @override
  void close({bool force = false}) {}
}

class _FakeAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _FakeAuthNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeUsersNotifier extends UsersNotifier {
  String? lastCreatedRole;

  _FakeUsersNotifier(List<UserDetail> initial) : super(Dio()) {
    state = UsersState(users: initial, isLoading: false);
  }

  @override
  Future<void> fetchUsers() async {}

  @override
  Future<String?> createUser({
    required String username,
    required String email,
    required String fullName,
    required String role,
    required String password,
  }) async {
    lastCreatedRole = role;
    return null;
  }
}

class _FakeRbacNotifier extends RbacNotifier {
  _FakeRbacNotifier() : super(Dio()) {
    state = const RbacState(
      roles: [
        RoleModel(
          roleId: 1,
          roleCode: 'ADMIN',
          nameEn: 'Administrator',
          nameAr: 'مدير النظام',
          isSystemRole: true,
          isActive: true,
          permissions: ['*'],
        ),
        RoleModel(
          roleId: 9,
          roleCode: 'OPERATIONS_MANAGER',
          nameEn: 'Operations Manager',
          nameAr: 'مدير العمليات',
          isSystemRole: true,
          isActive: true,
          permissions: ['import_documentation.approve', 'smart_checklists.override'],
        ),
      ],
      permissionGroups: [],
      isLoading: false,
    );
  }

  @override
  Future<void> fetchRbacData() async {}
}

Widget _wrap(
  Widget child, {
  Locale locale = const Locale('ar'),
  AsyncValue<PermissionSet>? permsAsync,
  PermissionSet? perms,
  String? userRole,
  List<Override> extraOverrides = const [],
}) {
  return ProviderScope(
    key: UniqueKey(),
    overrides: [
      authProvider.overrideWith(
        (_) => _FakeAuthNotifier(
          AuthState(
            isAuthenticated: true,
            token: 'test-token',
            user: UserModel(
              userId: 10,
              username: 'test_user',
              email: 'test@sorour.com',
              fullName: 'Test User',
              role: userRole ?? 'CUSTOMS_OFFICER',
              isActive: true,
            ),
          ),
        ),
      ),
      if (permsAsync != null)
        currentPermissionsProvider.overrideWith((_) => permsAsync.when(
              data: (v) async => v,
              loading: () => Future<PermissionSet>.delayed(const Duration(days: 1)),
              error: (e, st) => Future<PermissionSet>.error(e, st),
            ))
      else if (perms != null)
        currentPermissionsProvider.overrideWith((_) async => perms),
      ...extraOverrides,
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
  group('Server-backed Material Exception Authority', () {
    test('PermissionSet.canApproveMaterialException enforces role + both permissions', () {
      expect(const PermissionSet({'*'}).canApproveMaterialException(), isTrue);
      expect(const PermissionSet({}, 'ADMIN').canApproveMaterialException(), isTrue);

      expect(
        const PermissionSet(
          {'import_documentation.approve', 'smart_checklists.override'},
          'GENERAL_MANAGER',
        ).canApproveMaterialException(),
        isTrue,
      );
      expect(
        const PermissionSet(
          {'import_documentation.approve', 'smart_checklists.override'},
          'OPERATIONS_MANAGER',
        ).canApproveMaterialException(),
        isTrue,
      );
      expect(
        const PermissionSet(
          {'import_documentation.approve', 'smart_checklists.override'},
          'MANAGER',
        ).canApproveMaterialException(),
        isTrue,
      );

      // Missing smart_checklists.override or missing import_documentation.approve => false
      expect(
        const PermissionSet(
          {'import_documentation.approve'},
          'OPERATIONS_MANAGER',
        ).canApproveMaterialException(),
        isFalse,
      );
      expect(
        const PermissionSet(
          {'smart_checklists.override'},
          'GENERAL_MANAGER',
        ).canApproveMaterialException(),
        isFalse,
      );

      // Non-manager roles denied even when holding both permissions
      expect(
        const PermissionSet(
          {'import_documentation.approve', 'smart_checklists.override'},
          'LOGISTICS_OPERATOR',
        ).canApproveMaterialException(),
        isFalse,
      );
      expect(
        const PermissionSet(
          {'import_documentation.approve'},
          'CUSTOMS_OFFICER',
        ).canApproveMaterialException(),
        isFalse,
      );
      expect(
        const PermissionSet(
          {'import_documentation.approve', 'smart_checklists.override'},
          'CUSTOMS_BROKER',
        ).canApproveMaterialException(),
        isFalse,
      );
    });

    test('currentPermissionsProvider preserves server role_code for OPERATIONS_MANAGER', () async {
      final dio = Dio();
      dio.httpClientAdapter = _MockAdapter((options) {
        return ResponseBody.fromString(
          jsonEncode({
            'user_id': 7,
            'username': 'ops_mgr',
            'role': 'OPERATIONS_MANAGER',
            'role_code': 'OPERATIONS_MANAGER',
            'effective_permissions': [
              'import_documentation.approve',
              'smart_checklists.override',
            ],
          }),
          200,
          headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
        );
      });

      final container = ProviderContainer(
        overrides: [
          authProvider.overrideWith(
            (_) => _FakeAuthNotifier(
              AuthState(
                isAuthenticated: true,
                token: 'tok',
                user: UserModel(
                  userId: 7,
                  username: 'ops_mgr',
                  email: 'ops@sorour.com',
                  fullName: 'Ops Manager',
                  role: 'OPERATIONS_MANAGER',
                  isActive: true,
                ),
              ),
            ),
          ),
          dioProvider.overrideWithValue(dio),
        ],
      );
      addTearDown(container.dispose);

      final perms = await container.read(currentPermissionsProvider.future);
      expect(perms.roleCode, 'OPERATIONS_MANAGER');
      expect(perms.canApproveMaterialException(), isTrue);
    });

    test('UserModel does not expand OPERATIONS_MANAGER permissions outside exceptions', () {
      final opsMgr = UserModel(
        userId: 9,
        username: 'ops_mgr',
        email: 'ops@sorour.com',
        fullName: 'Ops Manager',
        role: 'OPERATIONS_MANAGER',
        isActive: true,
      );
      expect(opsMgr.isOperationsManager, isTrue);
      expect(opsMgr.isAdmin, isFalse);
      expect(opsMgr.isManager, isFalse);
      expect(opsMgr.canViewAllRecords, isFalse);
      expect(opsMgr.canManageStepConfig, isFalse);
      expect(opsMgr.canManageUsers, isFalse);
      expect(opsMgr.canManageEmailSettings, isFalse);
    });
  });

  group('Shared MaterialExceptionBanner & Dialog Flows (AR RTL + EN LTR)', () {
    testWidgets('Shows exception button for OPERATIONS_MANAGER and hides for CUSTOMS_OFFICER & LOGISTICS_OPERATOR',
        (tester) async {
      // Authorized: OPERATIONS_MANAGER with required permissions
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {},
          ),
          userRole: 'OPERATIONS_MANAGER',
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'OPERATIONS_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);
      expect(find.byKey(const Key('materialExceptionNoAuthorityHint')), findsNothing);

      // Unauthorized: CUSTOMS_OFFICER with import_documentation.approve only
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {},
          ),
          userRole: 'CUSTOMS_OFFICER',
          perms: const PermissionSet({'import_documentation.approve'}, 'CUSTOMS_OFFICER'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsNothing);
      expect(find.byKey(const Key('materialExceptionNoAuthorityHint')), findsOneWidget);

      // Unauthorized: LOGISTICS_OPERATOR even with smart_checklists.override + import_documentation.approve
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {},
          ),
          userRole: 'LOGISTICS_OPERATOR',
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'LOGISTICS_OPERATOR',
          ),
        ),
      );
      await tester.pumpAndSettle();
      // Loading & error states on currentPermissionsProvider hide the button fail-closed
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {},
          ),
          userRole: 'OPERATIONS_MANAGER',
          permsAsync: const AsyncValue<PermissionSet>.loading(),
        ),
      );
      await tester.pump();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsNothing);
      expect(find.byKey(const Key('materialExceptionNoAuthorityHint')), findsOneWidget);

      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {},
          ),
          userRole: 'OPERATIONS_MANAGER',
          permsAsync: AsyncValue<PermissionSet>.error(Exception('500'), StackTrace.empty),
        ),
      );
      await tester.pump();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsNothing);
      expect(find.byKey(const Key('materialExceptionNoAuthorityHint')), findsOneWidget);
    });

    testWidgets('Rejects empty and <5 char reason without calling API', (tester) async {
      var submitCalled = false;
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {
              submitCalled = true;
            },
          ),
          locale: const Locale('ar'),
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'GENERAL_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('openMaterialExceptionDialogBtn')));
      await tester.pumpAndSettle();

      // Empty submit
      await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
      await tester.pump();
      expect(submitCalled, isFalse);
      expect(find.text('مبرر الاستثناء الإداري إلزامي'), findsOneWidget);

      // Too short (< 5 chars)
      await tester.enterText(find.byKey(const Key('materialExceptionReasonField')), 'abcd');
      await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
      await tester.pump();
      expect(submitCalled, isFalse);
      expect(find.text('يجب أن لا يقل مبرر الاستثناء عن 5 أحرف'), findsOneWidget);
    });

    testWidgets('Handles valid reason success in English LTR across COO, Inspection, and Invoice-BL banners',
        (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      String? capturedReason;
      final overrideCtrl = TextEditingController();
      final inspCtrls = InspectionReviewControllers();
      addTearDown(() {
        overrideCtrl.dispose();
        inspCtrls.dispose();
      });

      final blockedComp = {
        'has_discrepancies': true,
        'has_critical_mismatch': true,
        'comparison_matrix': [],
      };

      // 1. COO Verification Card trigger & success
      await tester.pumpWidget(
        _wrap(
          CooReviewVerificationCard(
            selectedImportFileId: 1,
            comparisonResult: blockedComp,
            activeDraftTemplate: null,
            certType: 'EUR.1',
            activeAcidNumber: '1234567890123456789',
            activeExemptionNotes: null,
            overrideReasonCtrl: overrideCtrl,
            isLoading: false,
            isSavingDraft: false,
            isCertifying: false,
            onApproveMaterialException: (reason, notes) async {
              capturedReason = reason;
            },
            onBackToStep1: () {},
            onSaveDraft: () {},
            onCertify: () {},
            onSaveWithJustification: () {},
            onSaveDraftJustification: () {},
            onReturnToEdit: () {},
            onOverrideReasonChanged: () {},
          ),
          locale: const Locale('en'),
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'OPERATIONS_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Approve Material Exception'), findsOneWidget);

      await tester.tap(find.byKey(const Key('openMaterialExceptionDialogBtn')));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('materialExceptionReasonField')),
        'Approved by ops manager',
      );
      await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
      await tester.pumpAndSettle();

      expect(capturedReason, 'Approved by ops manager');
      expect(find.byKey(const Key('materialExceptionDialogTitle')), findsNothing);
      expect(find.text('Manager material exception approved and logged'), findsOneWidget);

      // 2. Inspection Findings Table renders button for authorized user
      tester.view.physicalSize = const Size(2200, 1000);
      await tester.pumpWidget(
        _wrap(
          InspectionReviewFindingsTable(
            selectedImportFileId: 1,
            comparisonResult: blockedComp,
            controllers: inspCtrls,
            onReturnToStep1: () {},
            onExportTsv: () {},
            onExportExcel: () {},
            onExportPdf: () {},
            onCopyDossier: () {},
            onSaveReview: () {},
            onApproveMaterialException: (_, __) async {},
          ),
          locale: const Locale('en'),
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'OPERATIONS_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);

      // 3. Invoice-BL Discrepancy Banner renders button for authorized user
      await tester.pumpWidget(
        _wrap(
          InvoiceBlMatcherDiscrepancyBanner(
            matchResult: const {
              'critical_discrepancies_count': 1,
              'warning_discrepancies_count': 0,
              'is_safe_for_certification': false,
            },
            onApproveMaterialException: (_, __) async {},
          ),
          locale: const Locale('en'),
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'OPERATIONS_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('openMaterialExceptionDialogBtn')), findsOneWidget);
    });

    testWidgets('Handles HTTP 403 error inside dialog without closing and displays localized denial',
        (tester) async {
      await tester.pumpWidget(
        _wrap(
          MaterialExceptionBanner(
            hasDiscrepancies: true,
            onApproveException: (_, __) async {
              throw DioException(
                requestOptions: RequestOptions(path: '/api/v1/import-documentation/coo/1/material-exception'),
                response: Response(
                  requestOptions: RequestOptions(path: '/api/v1/import-documentation/coo/1/material-exception'),
                  statusCode: 403,
                  data: {'detail': 'غير مصرح باعتماد استثناء الفروق الجوهرية'},
                ),
                type: DioExceptionType.badResponse,
              );
            },
          ),
          locale: const Locale('ar'),
          perms: const PermissionSet(
            {'import_documentation.approve', 'smart_checklists.override'},
            'OPERATIONS_MANAGER',
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('openMaterialExceptionDialogBtn')));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byKey(const Key('materialExceptionReasonField')),
        'Valid length reason',
      );
      await tester.tap(find.byKey(const Key('materialExceptionSubmitBtn')));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('materialExceptionErrorBanner')), findsOneWidget);
      expect(
        find.text('ليس لديك صلاحية لتنفيذ هذا الإجراء. تواصل مع مدير النظام لمنحك الصلاحية.'),
        findsOneWidget,
      );
      expect(find.byKey(const Key('materialExceptionSubmitBtn')), findsOneWidget);
    });

    test('Provider exception methods call exact backend endpoints (COO, Inspection, Invoice-BL)', () async {
      final calledPaths = <String>[];
      final dio = Dio();
      dio.httpClientAdapter = _MockAdapter((options) {
        calledPaths.add('${options.method} ${options.path}');
        if (options.path.contains('/coo/11/material-exception')) {
          return ResponseBody.fromString(
            jsonEncode({
              'coo_review_id': 11,
              'coo_review_code': 'COO-011',
              'certificate_type': 'EUR.1',
              'certificate_number': 'C-11',
              'status': 'Approved',
              'reviewed_by': 'ops_mgr',
              'override_reason': 'Manager checked',
              'is_draft': false,
              'is_active': true,
              'created_at': '2026-12-14T10:00:00Z',
            }),
            200,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        if (options.path.contains('/inspection/22/material-exception')) {
          return ResponseBody.fromString(
            jsonEncode({
              'inspection_review_id': 22,
              'inspection_review_code': 'INSP-022',
              'inspection_type': 'COC (Certificate of Conformity)',
              'inspection_agency': 'SGS',
              'certificate_number': 'I-22',
              'status': 'Discrepancy_Accepted',
              'reviewed_by': 'ops_mgr',
              'override_reason': 'Manager checked',
              'is_active': true,
              'created_at': '2026-12-14T10:00:00Z',
            }),
            200,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        if (options.path.contains('/invoice-bl/sessions/33/material-exception')) {
          return ResponseBody.fromString(
            jsonEncode({
              'session_id': 33,
              'session_code': 'INVBL-033',
              'import_file_id': 1,
              'overall_status': 'CERTIFIED_SAVED',
              'is_draft': false,
              'is_safe_for_certification': true,
              'certified_by': 'ops_mgr',
              'is_active': true,
              'created_at': '2026-12-14T10:00:00Z',
              'updated_at': '2026-12-14T10:00:00Z',
            }),
            200,
            headers: {Headers.contentTypeHeader: [Headers.jsonContentType]},
          );
        }
        return ResponseBody.fromString('[]', 200, headers: {
          Headers.contentTypeHeader: [Headers.jsonContentType],
        });
      });

      final cooNotifier = COONotifier(dio);
      final cooRes = await cooNotifier.approveCooMaterialException(11, reason: 'Manager checked');
      expect(cooRes.status, 'Approved');
      expect(cooRes.approvedBy, 'ops_mgr');

      final inspNotifier = InspectionNotifier(dio);
      final inspRes = await inspNotifier.approveInspectionMaterialException(22, reason: 'Manager checked');
      expect(inspRes.status, 'Discrepancy_Accepted');

      final invBlNotifier = InvoiceBLMatchSessionsNotifier(dio);
      final invBlRes = await invBlNotifier.approveMaterialException(33, reason: 'Manager checked');
      expect(invBlRes.isDraft, isFalse);
      expect(invBlRes.certifiedBy, 'ops_mgr');

      expect(
        calledPaths.any((p) => p.endsWith('/api/v1/import-documentation/coo/11/material-exception') && p.startsWith('POST ')),
        isTrue,
      );
      expect(
        calledPaths.any((p) => p.endsWith('/api/v1/import-documentation/inspection/22/material-exception') && p.startsWith('POST ')),
        isTrue,
      );
      expect(
        calledPaths.any((p) => p.endsWith('/api/v1/import-documentation/invoice-bl/sessions/33/material-exception') && p.startsWith('POST ')),
        isTrue,
      );
    });
  });

  group('OPERATIONS_MANAGER role visibility & assignment in Users UI', () {
    testWidgets('OPERATIONS_MANAGER renders and is selectable in UserFormDialog & UsersManagementScreen',
        (tester) async {
      tester.view.physicalSize = const Size(1600, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final opsUser = UserDetail(
        userId: 50,
        username: 'ops_manager1',
        email: 'ops_manager1@sorour.com',
        fullName: 'Tarek Ops Manager',
        role: 'OPERATIONS_MANAGER',
        isActive: true,
        createdAt: '2026-12-14T09:00:00Z',
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            usersProvider.overrideWith((_) => _FakeUsersNotifier([opsUser])),
            rbacProvider.overrideWith((_) => _FakeRbacNotifier()),
            authProvider.overrideWith(
              (_) => _FakeAuthNotifier(
                AuthState(
                  isAuthenticated: true,
                  token: 'tok',
                  user: UserModel(
                    userId: 1,
                    username: 'admin',
                    email: 'admin@sorour.com',
                    fullName: 'Admin',
                    role: 'ADMIN',
                    isActive: true,
                  ),
                ),
              ),
            ),
            localeProvider.overrideWith((_) {
              final n = LocaleNotifier();
              n.setLocale(const Locale('ar'));
              return n;
            }),
          ],
          child: const MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: UsersManagementScreen(),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('@ops_manager1'), findsOneWidget);
      expect(find.text('مدير العمليات'), findsWidgets);

      // Edit dialog pre-selects OPERATIONS_MANAGER and shows its role description card
      await tester.pumpWidget(
        _wrap(
          UserFormDialog(editUser: opsUser),
          extraOverrides: [rbacProvider.overrideWith((_) => _FakeRbacNotifier())],
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('مدير العمليات — العمليات اللوجستية وصلاحية الاستثناء'), findsOneWidget);
      expect(getRoleColor('OPERATIONS_MANAGER'), isNot(getRoleColor('UNKNOWN_ROLE')));

      // Create dialog allows selecting and assigning OPERATIONS_MANAGER
      final fakeUsers = _FakeUsersNotifier([]);
      await tester.pumpWidget(
        _wrap(
          const UserFormDialog(),
          extraOverrides: [
            usersProvider.overrideWith((_) => fakeUsers),
            rbacProvider.overrideWith((_) => _FakeRbacNotifier()),
          ],
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextFormField).at(0), 'New Ops Manager');
      await tester.enterText(find.byType(TextFormField).at(1), 'new_ops_mgr');
      await tester.enterText(find.byType(TextFormField).at(2), 'ops2@sorour.com');
      await tester.enterText(find.byType(TextFormField).at(3), 'Pass@12345');

      await tester.tap(find.byType(SearchableDropdownField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('مدير العمليات — العمليات اللوجستية واعتماد الاستثناء الجوهري').last);
      await tester.pumpAndSettle();

      expect(find.text('مدير العمليات — العمليات اللوجستية وصلاحية الاستثناء'), findsOneWidget);
      await tester.tap(find.byType(ElevatedButton).last);
      await tester.pumpAndSettle();
      expect(fakeUsers.lastCreatedRole, 'OPERATIONS_MANAGER');
    });
  });
}
