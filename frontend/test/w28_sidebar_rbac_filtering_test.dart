import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/home/widgets/home_collapsed_rail.dart';
import 'package:frontend/features/home/widgets/home_screen_registry.dart';
import 'package:frontend/features/home/widgets/home_sidebar_nav_list.dart';

class _FakeAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _FakeAuthNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeLocaleNotifier extends StateNotifier<Locale> implements LocaleNotifier {
  _FakeLocaleNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _buildSidebarHarness({
  required UserModel user,
  required PermissionSet permissions,
  Locale locale = const Locale('en'),
}) {
  return ProviderScope(
    overrides: [
      authProvider.overrideWith(
        (ref) => _FakeAuthNotifier(
          AuthState(isAuthenticated: true, token: 'test-token', user: user),
        ),
      ),
      currentPermissionsProvider.overrideWith((ref) async => permissions),
      localeProvider.overrideWith((ref) => _FakeLocaleNotifier(locale)),
    ],
    child: MaterialApp(
      locale: locale,
      home: Scaffold(
        body: SizedBox(
          width: 300,
          height: 1600,
          child: HomeSidebarNavList(
            searchQuery: '',
            selectedIndex: 0,
            user: user,
          ),
        ),
      ),
    ),
  );
}

Widget _buildRailHarness({
  required UserModel user,
  required PermissionSet permissions,
}) {
  return ProviderScope(
    overrides: [
      authProvider.overrideWith(
        (ref) => _FakeAuthNotifier(
          AuthState(isAuthenticated: true, token: 'test-token', user: user),
        ),
      ),
      currentPermissionsProvider.overrideWith((ref) async => permissions),
    ],
    child: MaterialApp(
      home: Scaffold(
        body: HomeCollapsedRail(
          selectedIndex: 0,
          user: user,
          onExpandSidebar: () {},
        ),
      ),
    ),
  );
}

UserModel _user(String role) => UserModel(
      userId: 1,
      username: 'user_${role.toLowerCase()}',
      email: '${role.toLowerCase()}@sorour.test',
      fullName: 'Test $role',
      role: role,
      isActive: true,
    );

const _customsBrokerPerms = PermissionSet({
  'import_files.view',
  'lifecycle_board.view',
  'master_data.view',
  'freight_booking.view',
  'cargo_shipping.view',
  'vessel_tracking.view',
  'air_freight.view',
  'cargox_nafeza.view',
  'compliance.view',
  'import_documentation.view',
  'import_documentation.upload',
  'smart_checklists.view',
  'customs_tariff.view',
  'customs_clearance.view',
  'customs_clearance.update',
  'customs_consultation.manage',
  'demurrage_detention.view',
  'container_tracking.view',
  'customs_regimes.view',
  'trade_agreements.view',
  'regulatory_matrix.view',
  'broker_custody.view',
});

const _warehouseKeeperPerms = PermissionSet({
  'import_files.view',
  'lifecycle_board.view',
  'master_data.view',
  'purchase_orders.view',
  'freight_booking.view',
  'cargo_shipping.view',
  'vessel_tracking.view',
  'demurrage_detention.view',
  'container_tracking.view',
  'warehouse_receiving.view',
  'warehouse_receiving.receive',
  'legal_claims.view',
});

const _generalManagerPerms = PermissionSet({
  'import_files.view',
  'import_files.close',
  'lifecycle_board.view',
  'lifecycle_board.advance',
  'purchase_orders.view',
  'purchase_orders.create',
  'purchase_orders.edit',
  'purchase_orders.delete',
  'cbm.manage',
  'quotations.view',
  'quotations.manage',
  'shipping_scenarios.manage',
  'customs_consultation.manage',
  'import_requirements.manage',
  'financial_approval.view',
  'financial_approval.manage',
  'financial_approval.approve',
  'cargox_nafeza.view',
  'import_documentation.view',
  'import_documentation.approve',
  'freight_booking.view',
  'freight_booking.confirm',
  'cargo_shipping.view',
  'cargo_shipping.approve',
  'customs_clearance.view',
  'customs_clearance.release',
  'demurrage_detention.view',
  'warehouse_receiving.view',
  'financial_settlement.view',
  'financial_settlement.calculate',
  'customs_tariff.view',
  'master_data.view',
  'audit_logs.view',
  'users.view',
  'reports.view',
  'reports.export',
  'bank_form4.view',
  'bank_form4.manage',
  'air_freight.view',
  'compliance.view',
  'container_loader.view',
  'smart_checklists.view',
  'vessel_tracking.view',
  'cargo_insurance.view',
  'regulatory_matrix.view',
  'trade_finance.view',
  'container_tracking.view',
  'split_shipments.view',
  'multimodal_freight.view',
  'customs_regimes.view',
  'trade_agreements.view',
  'broker_custody.view',
  'legal_claims.view',
});

void main() {
  testWidgets('Screens 90, 91, 92 remain registered in kHomeScreenRegistry',
      (WidgetTester tester) async {
    expect(kHomeScreenRegistry.length, greaterThan(92));
    expect(kHomeScreenRegistry[90].runtimeType.toString(), 'CertificatesCenterScreen');
    expect(kHomeScreenRegistry[91].runtimeType.toString(), 'DocumentValidityRulesScreen');
    expect(kHomeScreenRegistry[92].runtimeType.toString(), 'DocumentValidityReportScreen');
  });

  testWidgets('CUSTOMS_BROKER sees customs/ACID/cert90 hubs & items, hides finance/warehouse/admin items',
      (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(user: _user('CUSTOMS_BROKER'), permissions: _customsBrokerPerms),
    );
    await tester.pumpAndSettle();

    // Permitted hubs visible (2. Shipment Initiation contains ACID Operations 11)
    expect(find.text('Master Data & Tables'), findsOneWidget);
    expect(find.text('2. Shipment Initiation'), findsOneWidget);
    expect(find.text('4. Digital & Banking'), findsOneWidget);
    expect(find.text('5. Port & Clearance'), findsOneWidget);

    // Out-of-scope items in Inbound & Closure hidden (Broker has import_files.view for Closure 30 and Deposits 86, but not Warehouse Hub 28 or Invoices 70)
    expect(find.text('6. Inbound & Closure'), findsOneWidget);
    await tester.ensureVisible(find.text('6. Inbound & Closure'));
    await tester.tap(find.text('6. Inbound & Closure'));
    await tester.pumpAndSettle();
    expect(find.text('Deposits & Guarantees Recovery'), findsOneWidget);
    expect(find.text('Inbound & Warehouse Hub'), findsNothing);
    expect(find.text('Logistics Invoices & Payments'), findsNothing);
    expect(find.text('Import File Final Closure'), findsOneWidget);

    // Verify Shipment Initiation only exposes ACID (hides Finance Approvals & Trade Finance)
    await tester.tap(find.text('2. Shipment Initiation'));
    await tester.pumpAndSettle();
    expect(find.text('ACID Operations'), findsOneWidget);
    expect(find.text('Finance Approvals & Budget'), findsNothing);
    expect(find.text('Trade Finance & Letters of Credit'), findsNothing);

    // Verify Screen 90, 91 & master_data.view reference screens (32, 34) in Master Data (RBAC-176 alignment)
    await tester.tap(find.text('Master Data & Tables'));
    await tester.pumpAndSettle();
    expect(find.text('Unified Certificates Center'), findsOneWidget);
    expect(find.text('Document Validity Rules & GAFTA'), findsOneWidget);
    expect(find.text('Customs Tariff & HS Explorer'), findsOneWidget);
    expect(find.text('Import Companies'), findsOneWidget);
    expect(find.text('Partners & Banks'), findsOneWidget);

    // Verify Port & Clearance items
    await tester.ensureVisible(find.text('5. Port & Clearance'));
    await tester.tap(find.text('5. Port & Clearance'));
    await tester.pumpAndSettle();
    expect(find.text('Customs Declaration 46'), findsOneWidget);
    expect(find.text('Customs Clearance Hub'), findsOneWidget);
    expect(find.text('Customs Special Regimes'), findsOneWidget);
    expect(find.text('Inbound & Warehouse Hub'), findsNothing);
    expect(find.text('System Audit Logs'), findsNothing);
    expect(find.text('Users & Permissions'), findsNothing);
  });

  testWidgets('WAREHOUSE_KEEPER sees Inbound & Warehouse + Cert 90, hides Customs/Finance/System items',
      (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(user: _user('WAREHOUSE_KEEPER'), permissions: _warehouseKeeperPerms),
    );
    await tester.pumpAndSettle();

    // Permitted hubs visible
    expect(find.text('6. Inbound & Closure'), findsOneWidget);
    expect(find.text('Master Data & Tables'), findsOneWidget);
    expect(find.text('5. Port & Clearance'), findsOneWidget);

    // Out-of-scope hubs hidden completely
    expect(find.text('2. Shipment Initiation'), findsNothing);
    expect(find.text('4. Digital & Banking'), findsNothing);

    await tester.ensureVisible(find.text('6. Inbound & Closure'));
    await tester.tap(find.text('6. Inbound & Closure'));
    await tester.pumpAndSettle();
    expect(find.text('Inbound & Warehouse Hub'), findsOneWidget);
    expect(find.text('Logistics Invoices & Payments'), findsNothing);
    expect(find.text('Import File Final Closure'), findsOneWidget);

    await tester.ensureVisible(find.text('5. Port & Clearance'));
    await tester.tap(find.text('5. Port & Clearance'));
    await tester.pumpAndSettle();
    expect(find.text('Demurrage & Detention'), findsOneWidget);
    expect(find.text('Container Lifecycle & Demurrage'), findsOneWidget);
    expect(find.text('Customs Declaration 46'), findsNothing);
    expect(find.text('Customs Clearance Hub'), findsNothing);
    expect(find.text('ACID Operations'), findsNothing);
    expect(find.text('System Audit Logs'), findsNothing);
    expect(find.text('Users & Permissions'), findsNothing);
  });

  testWidgets('GENERAL_MANAGER retains full operational, Wave 1-4, Cert 90 & manager System items (except Admin-only 59)',
      (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(user: _user('GENERAL_MANAGER'), permissions: _generalManagerPerms),
    );
    await tester.pumpAndSettle();

    expect(find.text('Master Data & Tables'), findsOneWidget);
    expect(find.text('6. Inbound & Closure'), findsOneWidget);
    expect(find.text('Dashboard & Reports'), findsOneWidget);

    await tester.tap(find.text('Master Data & Tables'));
    await tester.pumpAndSettle();
    expect(find.text('Unified Certificates Center'), findsOneWidget);
    expect(find.text('Document Validity Rules & GAFTA'), findsOneWidget);
    expect(find.text('Regulatory Requirements Matrix'), findsOneWidget);
    expect(find.text('Preferential Trade Agreements'), findsOneWidget);

    // Collapse Master Data or tap Dashboard & Reports to inspect System items (39, 59, 66, 67, 69, 92)
    await tester.ensureVisible(find.text('Dashboard & Reports'));
    await tester.tap(find.text('Dashboard & Reports'));
    await tester.pumpAndSettle();
    expect(find.text('Document Validity Report'), findsOneWidget);
    expect(find.text('System Audit Logs'), findsOneWidget);
    expect(find.text('Users & Permissions'), findsOneWidget);
    expect(find.text('System Observability & Health'), findsOneWidget);
    expect(find.text('Production Sync Hub'), findsNothing);
  });

  testWidgets('Limited role with no permissions hides Screen 90 and all hubs', (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(user: _user('LIMITED_GUEST'), permissions: const PermissionSet({})),
    );
    await tester.pumpAndSettle();

    expect(find.text('Master Data & Tables'), findsNothing);
    expect(find.text('5. Port & Clearance'), findsNothing);
    expect(find.text('6. Inbound & Closure'), findsNothing);
    expect(find.text('Dashboard & Reports'), findsNothing);
    expect(find.text('Unified Certificates Center'), findsNothing);
    expect(find.text('Document Validity Rules & GAFTA'), findsNothing);
    expect(find.text('Document Validity Report'), findsNothing);
    expect(find.text('Operational Dashboard'), findsNothing);
  });

  testWidgets('ADMIN bypasses permission filtering and sees Production Sync Hub & Screen 90',
      (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(user: _user('ADMIN'), permissions: const PermissionSet({'*'})),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Master Data & Tables'));
    await tester.pumpAndSettle();
    expect(find.text('Unified Certificates Center'), findsOneWidget);

    // Expand Dashboard & Reports to verify admin-only Production Sync Hub
    await tester.ensureVisible(find.text('Dashboard & Reports'));
    await tester.tap(find.text('Dashboard & Reports'));
    await tester.pumpAndSettle();
    expect(find.text('Production Sync Hub'), findsOneWidget);
    expect(find.text('Users & Permissions'), findsOneWidget);
  });

  testWidgets('Collapsed rail filters out unauthorized shortcuts for WAREHOUSE_KEEPER',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      _buildRailHarness(user: _user('WAREHOUSE_KEEPER'), permissions: _warehouseKeeperPerms),
    );
    await tester.pumpAndSettle();

    // Only operational dashboard, lifecycle board, import files, master items/ports, warehouse hub are accessible;
    // Phase 1 scenarios (4), Phase 2 ACID (11), Phase 4 CargoX (54), Phase 5 Customs (27), Inquiries RFQ (49), Reports (47) hidden.
    expect(find.byIcon(Icons.inventory_outlined), findsOneWidget);
    expect(find.byIcon(Icons.view_kanban_outlined), findsOneWidget);
    expect(find.byIcon(Icons.anchor_outlined), findsNothing);
    expect(find.byIcon(Icons.app_registration_outlined), findsNothing);
  });

  testWidgets('Arabic RTL locale shows Screen 90 in Master Data for WAREHOUSE_KEEPER',
      (WidgetTester tester) async {
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(
      _buildSidebarHarness(
        user: _user('WAREHOUSE_KEEPER'),
        permissions: _warehouseKeeperPerms,
        locale: const Locale('ar'),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('البيانات والجداول الأساسية'), findsOneWidget);
    await tester.tap(find.text('البيانات والجداول الأساسية'));
    await tester.pumpAndSettle();
    expect(find.text('المركز الموحد للشهادات والصلاحية'), findsOneWidget);
  });

  testWidgets('Authenticated user shows fail-closed error and retry when permissions fail to load (EN & AR)',
      (WidgetTester tester) async {
    var attempts = 0;
    await tester.binding.setSurfaceSize(const Size(1280, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    Future<PermissionSet> loadWithFirstFailure(Ref ref) async {
      attempts++;
      if (attempts == 1) {
        throw Exception('network_timeout');
      }
      return _customsBrokerPerms;
    }

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(
            (ref) => _FakeAuthNotifier(
              AuthState(isAuthenticated: true, token: 'tok', user: _user('CUSTOMS_BROKER')),
            ),
          ),
          currentPermissionsProvider.overrideWith(loadWithFirstFailure),
          localeProvider.overrideWith((ref) => _FakeLocaleNotifier(const Locale('ar'))),
        ],
        child: MaterialApp(
          locale: const Locale('ar'),
          home: Scaffold(
            body: SizedBox(
              width: 300,
              height: 1800,
              child: HomeSidebarNavList(
                searchQuery: '',
                selectedIndex: 0,
                user: _user('CUSTOMS_BROKER'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Fail-closed: zero screens or hubs shown while error state is active
    expect(find.byKey(const Key('sidebar_permissions_error_state')), findsOneWidget);
    expect(find.text('تعذّر تحميل الصلاحيات'), findsOneWidget);
    expect(find.text('البيانات والجداول الأساسية'), findsNothing);
    expect(find.text('المركز الموحد للشهادات والصلاحية'), findsNothing);
    expect(attempts, 1);

    // Retry re-triggers currentPermissionsProvider and renders permitted hubs on success
    await tester.tap(find.byKey(const Key('sidebar_permissions_retry_btn')));
    await tester.pumpAndSettle();

    expect(attempts, 2);
    expect(find.byKey(const Key('sidebar_permissions_error_state')), findsNothing);
    expect(find.text('البيانات والجداول الأساسية'), findsOneWidget);

    // English locale check on fresh error state
    await tester.pumpWidget(
      ProviderScope(
        key: const ValueKey('perm_error_en'),
        overrides: [
          authProvider.overrideWith(
            (ref) => _FakeAuthNotifier(
              AuthState(isAuthenticated: true, token: 'tok', user: _user('LOGISTICS_OPERATOR')),
            ),
          ),
          currentPermissionsProvider.overrideWith((ref) => Future<PermissionSet>.error(Exception('500'))),
          localeProvider.overrideWith((ref) => _FakeLocaleNotifier(const Locale('en'))),
        ],
        child: MaterialApp(
          locale: const Locale('en'),
          home: Scaffold(
            body: SizedBox(
              width: 300,
              height: 1800,
              child: HomeSidebarNavList(
                searchQuery: '',
                selectedIndex: 0,
                user: _user('LOGISTICS_OPERATOR'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Failed to load permissions'), findsOneWidget);
    expect(find.byKey(const Key('sidebar_permissions_retry_btn')), findsOneWidget);
    expect(find.text('Master Data & Tables'), findsNothing);
    expect(find.text('Operational Dashboard'), findsNothing);
  });
}
