import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/vessel_tracking/widgets/container_track_trace_timeline_widget.dart';

void main() {
  Widget buildTestApp({
    required Widget child,
    Locale locale = const Locale('ar'),
  }) {
    return AppLocalizationsProvider(
      locale: locale,
      child: MaterialApp(
        locale: locale,
        home: Scaffold(
          body: SingleChildScrollView(
            child: child,
          ),
        ),
      ),
    );
  }

  group('ContainerTrackTraceTimelineWidget Tests', () {
    testWidgets('renders empty state when milestones list is empty', (tester) async {
      bool addTapped = false;
      await tester.pumpWidget(
        buildTestApp(
          child: ContainerTrackTraceTimelineWidget(
            milestones: const [],
            onAddMilestone: () => addTapped = true,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('لا توجد حركات ميدانية مسجلة لهذه الحاوية'), findsOneWidget);
      expect(find.text('تسجيل حركة جديدة'), findsOneWidget);

      await tester.tap(find.text('تسجيل حركة جديدة'));
      await tester.pump();
      expect(addTapped, isTrue);
    });

    testWidgets('renders collapsed view with latest move, destination arrival and toggle button', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          child: ContainerTrackTraceTimelineWidget.sample(initiallyExpanded: false),
        ),
      );
      await tester.pumpAndSettle();

      // Header title in Arabic
      expect(find.text('سجل الحركات الميدانية والتايم لاين الرأسي'), findsOneWidget);
      expect(find.text('MSCU9876543'), findsOneWidget);
      expect(find.text('MEDUST123456'), findsOneWidget);

      // Collapsed button shows "+ عرض كافة المحطات"
      expect(find.text('+ عرض كافة المحطات'), findsOneWidget);

      // Collapsed shows destination ETA and latest move
      expect(find.text('Estimated Time of Arrival'), findsOneWidget);
      expect(find.text('Full Transshipment Loaded'), findsOneWidget);

      // Intermediate stops pill is visible
      expect(find.text('+ 2 محطات ترانزيت وسيطة'), findsOneWidget);

      // Intermediate hidden nodes not visible yet
      expect(find.text('Full Transshipment Discharged'), findsNothing);
      expect(find.text('Export Loaded on Vessel'), findsNothing);

      // Tap toggle button to expand
      await tester.tap(find.text('+ عرض كافة المحطات'));
      await tester.pumpAndSettle();

      // Now expanded button shows "- أحدث حركة فقط"
      expect(find.text('- أحدث حركة فقط'), findsOneWidget);

      // All 4 milestones visible
      expect(find.text('Estimated Time of Arrival'), findsOneWidget);
      expect(find.text('Full Transshipment Loaded'), findsOneWidget);
      expect(find.text('Full Transshipment Discharged'), findsOneWidget);
      expect(find.text('Export Loaded on Vessel'), findsOneWidget);

      // Intermediate stops pill is gone
      expect(find.text('+ 2 محطات ترانزيت وسيطة'), findsNothing);
    });

    testWidgets('renders pure English single-locale without bilingual stacking', (tester) async {
      await tester.pumpWidget(
        buildTestApp(
          locale: const Locale('en'),
          child: ContainerTrackTraceTimelineWidget.sample(initiallyExpanded: true),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Field Movements & Vertical Timeline'), findsOneWidget);
      expect(find.text('- Latest Only'), findsOneWidget);
      expect(find.text('Container: '), findsOneWidget);
      expect(find.text('B/L: '), findsOneWidget);
      expect(find.text('Latest Move'), findsOneWidget);
    });
  });
}
