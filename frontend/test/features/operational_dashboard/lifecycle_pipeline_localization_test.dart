import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/operational_dashboard/widgets/control/control.dart';
import 'package:frontend/features/operational_dashboard/widgets/pipeline/pipeline.dart';
import 'package:frontend/features/operational_dashboard/widgets/split_pane/split_pane.dart';

Widget _buildBilingualTestable({required Widget child, required Locale locale}) {
  final isArabic = locale.languageCode == 'ar';
  return MaterialApp(
    locale: locale,
    home: AppLocalizationsProvider(
      locale: locale,
      child: Directionality(
        textDirection: isArabic ? TextDirection.rtl : TextDirection.ltr,
        child: Scaffold(
          body: SingleChildScrollView(child: child),
        ),
      ),
    ),
  );
}

void main() {
  group('Lifecycle Pipeline 9 Phases & 37 Steps Localization Tests', () {
    testWidgets('LifecyclePipelineTrack renders pure English in English locale', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 900));

      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('en'),
          child: const LifecyclePipelineTrack(),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Header bar in English
      expect(find.text('Shipment Pipeline Across 9 Phases'), findsOneWidget);
      expect(find.text('Normal'), findsOneWidget);
      expect(find.text('Approaching'), findsOneWidget);
      expect(find.text('Delayed / Exceeded'), findsOneWidget);
      expect(find.text('Show All Steps (37)'), findsOneWidget);

      // 2. Phase 1 Title & Badge in English
      expect(find.text('Phase 1: Planning & Studies'), findsOneWidget);
      expect(find.text('\u200E0\u200E Files'), findsWidgets);

      // 3. Inactive footer pill in English before expansion
      expect(find.text('+ \u200E4\u200E Empty Steps'), findsWidgets);

      // 4. Click 'Show All Steps (37)' to expand all 37 steps
      await tester.tap(find.text('Show All Steps (37)'));
      await tester.pumpAndSettle();

      // 5. Phase 1 Steps in English
      expect(find.text('Freight Studies & Timeline'), findsOneWidget);
      expect(find.text('Customs Consultation'), findsOneWidget);
      expect(find.text('Import Requirements'), findsOneWidget);
      expect(find.text('Cargo Insurance & Preliminary Docs'), findsOneWidget);

      // 6. Column 10 Exceptions in English
      expect(find.text('Out-of-Track Exceptions'), findsOneWidget);
      expect(find.text('Demurrage Exceeded'), findsOneWidget);
      expect(find.text('ACID Expired or Missing'), findsOneWidget);
      expect(find.text('Held Shipments'), findsOneWidget);
      expect(find.text('Open Claims'), findsOneWidget);
      expect(find.text('Pending Gate Closure'), findsOneWidget);

      // 7. Ensure no Arabic text leaked in the header or titles
      expect(find.text('مسار الشحنات عبر المراحل التسع'), findsNothing);
      expect(find.text('المرحلة 1: التخطيط ودراسة الشحن'), findsNothing);
      expect(find.text('استثناءات خارج المسار'), findsNothing);
    });

    testWidgets('LifecyclePipelineTrack renders pure Arabic in Arabic locale', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 900));

      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('ar'),
          child: const LifecyclePipelineTrack(),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Header bar in Arabic
      expect(find.text('مسار الشحنات عبر المراحل التسع'), findsOneWidget);
      expect(find.text('طبيعي'), findsOneWidget);
      expect(find.text('يقترب الموعد'), findsOneWidget);
      expect(find.text('متأخر / متجاوز الحد'), findsOneWidget);
      expect(find.text('عرض كل الخطوات (37)'), findsOneWidget);

      // 2. Phase 1 Title & Badge in Arabic
      expect(find.text('المرحلة 1: التخطيط ودراسة الشحن'), findsOneWidget);
      expect(find.text('\u200E0\u200E ملف'), findsWidgets);

      // 3. Inactive footer pill in Arabic before expansion
      expect(find.text('+ \u200E4\u200E خطوات بلا ملفات'), findsWidgets);

      // 4. Click 'عرض كل الخطوات (37)' to expand all 37 steps
      await tester.tap(find.text('عرض كل الخطوات (37)'));
      await tester.pumpAndSettle();

      // 5. Phase 1 Steps in Arabic
      expect(find.text('دراسة النولون والجدول الزمني'), findsOneWidget);
      expect(find.text('الاستشارات الجمركية'), findsOneWidget);
      expect(find.text('اشتراطات الاستيراد'), findsOneWidget);
      expect(find.text('تأمين البضائع والوثائق المبدئية'), findsOneWidget);

      // 6. Column 10 Exceptions in Arabic
      expect(find.text('استثناءات خارج المسار'), findsOneWidget);
      expect(find.text('أرضيات تجاوزت الحد'), findsOneWidget);
      expect(find.text('ACID منتهٍ أو غائب'), findsOneWidget);
      expect(find.text('شحنات موقوفة'), findsOneWidget);
      expect(find.text('مطالبات مفتوحة'), findsOneWidget);
      expect(find.text('بوابة إغلاق مفتوحة'), findsOneWidget);

      // 7. Ensure no English text leaked in the header or titles
      expect(find.text('Shipment Pipeline Across 9 Phases'), findsNothing);
      expect(find.text('Phase 1: Planning & Studies'), findsNothing);
      expect(find.text('Out-of-Track Exceptions'), findsNothing);
    });

    testWidgets('UrgentActionsTable renders headers properly in English and Arabic', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1000, 600));

      // English
      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('en'),
          child: UrgentActionsTable(
            items: const [],
            onSelectShipment: (_) {},
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Urgent Actions Required'), findsOneWidget);
      expect(find.text('File / B/L'), findsOneWidget);
      expect(find.text('Supplier'), findsOneWidget);
      expect(find.text('Phase & Step'), findsOneWidget);
      expect(find.text('Critical Countdown'), findsOneWidget);
      expect(find.text('Action Required'), findsOneWidget);

      // Arabic
      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('ar'),
          child: UrgentActionsTable(
            items: const [],
            onSelectShipment: (_) {},
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('الإجراءات المطلوبة الآن'), findsOneWidget);
      expect(find.text('الملف'), findsOneWidget);
      expect(find.text('المورد'), findsOneWidget);
      expect(find.text('المرحلة والخطوة'), findsOneWidget);
      expect(find.text('العداد الحرج'), findsOneWidget);
      expect(find.text('الإجراء المطلوب'), findsOneWidget);
    });

    testWidgets('ExecutiveKpiStrip7 renders bilingual subtitles', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1400, 400));

      // English
      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('en'),
          child: const ExecutiveKpiStrip7(
            data: ExecutiveKpiData(
              activeFilesCount: 5,
              activeFilesSubtitle: 'مسودة 2 • نهائي 3',
              activeFilesSubtitleEn: '2 Draft • 3 Final',
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Active Files'), findsOneWidget);
      expect(find.text('2 Draft • 3 Final'), findsOneWidget);

      // Arabic
      await tester.pumpWidget(
        _buildBilingualTestable(
          locale: const Locale('ar'),
          child: const ExecutiveKpiStrip7(
            data: ExecutiveKpiData(
              activeFilesCount: 5,
              activeFilesSubtitle: 'مسودة 2 • نهائي 3',
              activeFilesSubtitleEn: '2 Draft • 3 Final',
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('ملفات نشطة'), findsOneWidget);
      expect(find.text('مسودة 2 • نهائي 3'), findsOneWidget);
    });
  });
}
