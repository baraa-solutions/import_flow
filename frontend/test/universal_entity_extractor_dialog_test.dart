import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/widgets/universal_entity_extractor_dialog.dart';

void main() {
  group('UniversalEntityExtractorDialog Tests', () {
    test('EntityTarget enum covers all logistics parties', () {
      expect(EntityTarget.values.length, 10);
      expect(EntityTarget.values, contains(EntityTarget.supplier));
      expect(EntityTarget.values, contains(EntityTarget.company));
      expect(EntityTarget.values, contains(EntityTarget.customsBroker));
      expect(EntityTarget.values, contains(EntityTarget.shippingLine));
      expect(EntityTarget.values, contains(EntityTarget.freightForwarder));
      expect(EntityTarget.values, contains(EntityTarget.inlandTransport));
      expect(EntityTarget.values, contains(EntityTarget.inspectionAgency));
      expect(EntityTarget.values, contains(EntityTarget.insuranceCompany));
      expect(EntityTarget.values, contains(EntityTarget.bank));
      expect(EntityTarget.values, contains(EntityTarget.partner));
    });

    testWidgets(
        'renders dialog with SelectionArea and pure localized Arabic strings',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: UniversalEntityExtractorDialog(
                    initialTarget: EntityTarget.supplier,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      // Verify SelectionArea exists
      expect(find.byType(SelectionArea), findsOneWidget);

      // Verify Target selector button is rendered
      expect(find.text('مورد أجنبي'), findsOneWidget);

      // Verify tabs are rendered without slashes
      expect(find.text('لصق نص حر'), findsOneWidget);
      expect(find.text('مستند أو صورة أو ملف'), findsOneWidget);

      // Verify title containing target name
      expect(find.textContaining('المورد الأجنبي'), findsWidgets);
    });

    testWidgets('renders dialog with English strings when in LTR mode',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('en'),
              child: Directionality(
                textDirection: TextDirection.ltr,
                child: Scaffold(
                  body: UniversalEntityExtractorDialog(
                    initialTarget: EntityTarget.company,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      expect(find.byType(SelectionArea), findsOneWidget);
      expect(find.text('Paste Free Text'), findsOneWidget);
      expect(find.text('Document or Image File'), findsOneWidget);
      expect(find.textContaining('Importing Company'), findsWidgets);
    });

    testWidgets('renders specialized importer fields in company mode',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: UniversalEntityExtractorDialog(
                    initialTarget: EntityTarget.company,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      // Verify manager/legal representative and Nafeza token fields
      expect(find.text('الممثل القانوني / مدير الاستيراد'), findsOneWidget);
      expect(find.text('معرف توكن نافذة المعتمد'), findsOneWidget);
      expect(find.text('بيانات البنك المعتمد للتعاملات الجمركية'), findsOneWidget);
    });

    testWidgets('renders supplier compliance and cargoX fields in supplier mode',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        const ProviderScope(
          child: MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: UniversalEntityExtractorDialog(
                    initialTarget: EntityTarget.supplier,
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      expect(find.text('معرف منصة كارجو إكس المعتمد'), findsOneWidget);
      expect(find.text('شهادة آيزو العالمية'), findsOneWidget);
      expect(find.text('قرار 43'), findsOneWidget);
      expect(find.text('القائمة البيضاء'), findsOneWidget);
    });

    for (final size in [const Size(800, 600), const Size(1024, 600)]) {
      testWidgets(
        'fits proportionally without overflow and reaches last form field and save button at ${size.width.toInt()}x${size.height.toInt()}',
        (tester) async {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(tester.view.resetPhysicalSize);

          await tester.pumpWidget(
            const ProviderScope(
              child: MaterialApp(
                home: AppLocalizationsProvider(
                  locale: Locale('en'),
                  child: Directionality(
                    textDirection: TextDirection.ltr,
                    child: Scaffold(
                      body: UniversalEntityExtractorDialog(
                        initialTarget: EntityTarget.company,
                      ),
                    ),
                  ),
                ),
              ),
            ),
          );
          await tester.pumpAndSettle();

          final fixed720Box = find.descendant(
            of: find.byType(Dialog),
            matching: find.byWidgetPredicate(
              (w) =>
                  w is Container &&
                  (w.constraints?.maxHeight == 720 ||
                      w.constraints?.minHeight == 720),
            ),
          );
          expect(
            fixed720Box,
            findsNothing,
            reason: 'UniversalEntityExtractorDialog must not hardcode height: 720',
          );

          final selectionSize = tester.getSize(find.byType(SelectionArea));
          expect(selectionSize.height, lessThanOrEqualTo(size.height * 0.95));
          expect(selectionSize.width, lessThanOrEqualTo(size.width * 0.96));

          // Scroll to the very last form field in EntityTarget.company
          final lastField = find.text('Additional Notes');
          final formScroll = find
              .descendant(
                of: find.byType(Form),
                matching: find.byType(Scrollable),
              )
              .first;
          await tester.scrollUntilVisible(
            lastField,
            150.0,
            scrollable: formScroll,
          );
          await tester.pumpAndSettle();

          final lastRect = tester.getRect(lastField);
          expect(lastRect.bottom, lessThanOrEqualTo(size.height));
          expect(lastRect.right, lessThanOrEqualTo(size.width));

          // Save button must be visible/reachable inside viewport
          final saveBtn = find.textContaining('Save');
          expect(saveBtn, findsWidgets);
          await tester.ensureVisible(saveBtn.first);
          await tester.pumpAndSettle();
          expect(tester.getRect(saveBtn.first).bottom, lessThanOrEqualTo(size.height));
          expect(tester.takeException(), isNull);
        },
      );
    }
  });
}
