import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/providers/navigation_provider.dart';
import 'package:frontend/features/home/widgets/home_sidebar_nav_list.dart';
import 'package:frontend/features/home/widgets/home_screen_registry.dart';
import 'package:frontend/features/air_freight/screens/air_freight_screen.dart';
import 'package:frontend/features/pulse/screens/pulse_screen.dart';
import 'package:frontend/features/logistics_invoices/screens/logistics_invoices_screen.dart';
import 'package:frontend/features/container_tracking/container_tracking_board_screen.dart';
import 'package:frontend/features/deposits_recovery/deposits_recovery_screen.dart';
import 'package:frontend/features/document_validity/screens/document_validity_rules_screen.dart';
import 'package:frontend/features/document_validity/screens/document_validity_report_screen.dart';

Widget _buildTestWrapper({required ProviderContainer container, required Locale locale}) {
  return UncontrolledProviderScope(
    container: container,
    child: const MaterialApp(
      home: Scaffold(
        body: SizedBox(
          width: 350,
          height: 1200,
          child: HomeSidebarNavList(
            searchQuery: '',
            selectedIndex: 0,
            user: null,
          ),
        ),
      ),
    ),
  );
}

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('Screens 88, 89, 70 Sidebar Navigation & Registry Widget Tests', () {
    testWidgets('Screen 88 (Air Freight) opens from Phase 3 in Sidebar (EN)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      // Find Phase 3 Hub: "3. Booking & Doc Prep"
      final phase3Hub = find.text('3. Booking & Doc Prep');
      expect(phase3Hub, findsOneWidget);
      await tester.ensureVisible(phase3Hub);
      await tester.tap(phase3Hub);
      await tester.pumpAndSettle();

      // Find Screen 88: "Air Freight & Draft AWB"
      final screen88Item = find.text('Air Freight & Draft AWB');
      expect(screen88Item, findsOneWidget);
      await tester.ensureVisible(screen88Item);
      await tester.tap(screen88Item);
      await tester.pumpAndSettle();

      // Verify navigation index updated to 88
      expect(container.read(navigationIndexProvider), 88);

      // Verify registry contains AirFreightScreen at index 88
      expect(kHomeScreenRegistry[88], isA<AirFreightScreen>());
    });

    testWidgets("Screen 89 (Today's Pulse) opens from Dashboard & Reports in Sidebar (EN)", (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      // Find Dashboard & Reports Hub
      final dashboardHub = find.text('Dashboard & Reports');
      expect(dashboardHub, findsOneWidget);
      await tester.ensureVisible(dashboardHub);
      await tester.tap(dashboardHub);
      await tester.pumpAndSettle();

      // Find Screen 89: "Today's Pulse"
      final screen89Item = find.text("Today's Pulse");
      expect(screen89Item, findsOneWidget);
      await tester.ensureVisible(screen89Item);
      await tester.tap(screen89Item);
      await tester.pumpAndSettle();

      // Verify navigation index updated to 89
      expect(container.read(navigationIndexProvider), 89);

      // Verify registry contains PulseScreen at index 89
      expect(kHomeScreenRegistry[89], isA<PulseScreen>());
    });

    testWidgets('Screen 70 (Logistics Invoices) opens from Phase 6 in Sidebar (EN)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      // Find Phase 6 Hub: "6. Inbound & Closure"
      final phase6Hub = find.text('6. Inbound & Closure');
      expect(phase6Hub, findsOneWidget);
      await tester.ensureVisible(phase6Hub);
      await tester.tap(phase6Hub);
      await tester.pumpAndSettle();

      // Find Screen 70: "Logistics Invoices & Payments"
      final screen70Item = find.text('Logistics Invoices & Payments');
      expect(screen70Item, findsOneWidget);
      await tester.ensureVisible(screen70Item);
      await tester.tap(screen70Item);
      await tester.pumpAndSettle();

      // Verify navigation index updated to 70
      expect(container.read(navigationIndexProvider), 70);

      // Verify registry contains LogisticsInvoicesScreen at index 70
      expect(kHomeScreenRegistry[70], isA<LogisticsInvoicesScreen>());
    });

    testWidgets('Screen 88 (Air Freight) opens in Arabic mode', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final p3HubAr = find.text('المرحلة 3: حجز الشحن والتدقيق المستندي المبدئي');
      expect(p3HubAr, findsOneWidget);
      await tester.ensureVisible(p3HubAr);
      await tester.tap(p3HubAr);
      await tester.pumpAndSettle();

      final s88Ar = find.text('عمليات الشحن الجوي وبوليصة AWB');
      expect(s88Ar, findsOneWidget);
      await tester.ensureVisible(s88Ar);
      await tester.tap(s88Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 88);
    });

    testWidgets('Screen 70 (Logistics Invoices) opens in Arabic mode', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final p6HubAr = find.text('المرحلة 6: الاستلام المخزني والتسوية المالية');
      expect(p6HubAr, findsOneWidget);
      await tester.ensureVisible(p6HubAr);
      await tester.tap(p6HubAr);
      await tester.pumpAndSettle();

      final s70Ar = find.text('فواتير ومدفوعات الخدمات اللوجستية');
      expect(s70Ar, findsOneWidget);
      await tester.ensureVisible(s70Ar);
      await tester.tap(s70Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 70);
    });

    testWidgets("Screen 89 (Today's Pulse) opens in Arabic mode", (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final dashHubAr = find.text('لوحة القيادة والتقارير والرقابة');
      expect(dashHubAr, findsOneWidget);
      await tester.ensureVisible(dashHubAr);
      await tester.tap(dashHubAr);
      await tester.pumpAndSettle();

      final s89Ar = find.text('نبضة اليوم');
      expect(s89Ar, findsOneWidget);
      await tester.ensureVisible(s89Ar);
      await tester.tap(s89Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 89);
    });

    testWidgets('Screen 80 (Container Tracking) opens from Phase 5 in Sidebar (EN)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      final phase5Hub = find.text('5. Port & Clearance');
      expect(phase5Hub, findsOneWidget);
      await tester.ensureVisible(phase5Hub);
      await tester.tap(phase5Hub);
      await tester.pumpAndSettle();

      final screen80Item = find.text('Container Lifecycle & Demurrage');
      expect(screen80Item, findsOneWidget);
      await tester.ensureVisible(screen80Item);
      await tester.tap(screen80Item);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 80);
      expect(kHomeScreenRegistry[80], isA<ContainerTrackingBoardScreen>());
    });

    testWidgets('Screen 80 (Container Tracking) opens in Arabic mode', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final p5HubAr = find.text('المرحلة 5: الميناء والتخليص الجمركي');
      expect(p5HubAr, findsOneWidget);
      await tester.ensureVisible(p5HubAr);
      await tester.tap(p5HubAr);
      await tester.pumpAndSettle();

      final s80Ar = find.text('دورة حياة الحاويات الفردية وغرامات التأخير');
      expect(s80Ar, findsOneWidget);
      await tester.ensureVisible(s80Ar);
      await tester.tap(s80Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 80);
      expect(kHomeScreenRegistry[80], isA<ContainerTrackingBoardScreen>());
    });

    testWidgets('Screen 86 (Deposits Recovery) opens from Phase 6 in Sidebar (EN)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      final phase6Hub = find.text('6. Inbound & Closure');
      expect(phase6Hub, findsOneWidget);
      await tester.ensureVisible(phase6Hub);
      await tester.tap(phase6Hub);
      await tester.pumpAndSettle();

      final screen86Item = find.text('Deposits & Guarantees Recovery');
      expect(screen86Item, findsOneWidget);
      await tester.ensureVisible(screen86Item);
      await tester.tap(screen86Item);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 86);
      expect(kHomeScreenRegistry[86], isA<DepositsRecoveryScreen>());
    });

    testWidgets('Screen 86 (Deposits Recovery) opens in Arabic mode', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final p6HubAr = find.text('المرحلة 6: الاستلام المخزني والتسوية المالية');
      expect(p6HubAr, findsOneWidget);
      await tester.ensureVisible(p6HubAr);
      await tester.tap(p6HubAr);
      await tester.pumpAndSettle();

      final s86Ar = find.text('استرداد تأمينات الحاويات والضمانات البنكية');
      expect(s86Ar, findsOneWidget);
      await tester.ensureVisible(s86Ar);
      await tester.tap(s86Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 86);
      expect(kHomeScreenRegistry[86], isA<DepositsRecoveryScreen>());
    });

    testWidgets('Screen 91 (Document Validity Rules) opens from Master Data in Sidebar (EN)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('en'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('en')));
      await tester.pumpAndSettle();

      final masterHub = find.text('Master Data & Tables');
      expect(masterHub, findsOneWidget);
      await tester.ensureVisible(masterHub);
      await tester.tap(masterHub);
      await tester.pumpAndSettle();

      final s91Item = find.text('Document Validity Rules & GAFTA');
      expect(s91Item, findsOneWidget);
      await tester.ensureVisible(s91Item);
      await tester.tap(s91Item);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 91);
      expect(kHomeScreenRegistry[91], isA<DocumentValidityRulesScreen>());
    });

    testWidgets('Screen 92 (Document Validity Report) opens from Dashboard & Reports in Sidebar (AR)', (tester) async {
      tester.view.physicalSize = const Size(1920, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: [navigationIndexProvider.overrideWith((ref) => 0)],
      );
      container.read(localeProvider.notifier).setLocale(const Locale('ar'));

      await tester.pumpWidget(_buildTestWrapper(container: container, locale: const Locale('ar')));
      await tester.pumpAndSettle();

      final dashHubAr = find.text('لوحة القيادة والتقارير والرقابة');
      expect(dashHubAr, findsOneWidget);
      await tester.ensureVisible(dashHubAr);
      await tester.tap(dashHubAr);
      await tester.pumpAndSettle();

      final s92Ar = find.text('تقرير صلاحية المستندات');
      expect(s92Ar, findsOneWidget);
      await tester.ensureVisible(s92Ar);
      await tester.tap(s92Ar);
      await tester.pumpAndSettle();

      expect(container.read(navigationIndexProvider), 92);
      expect(kHomeScreenRegistry[92], isA<DocumentValidityReportScreen>());
    });
  });
}
