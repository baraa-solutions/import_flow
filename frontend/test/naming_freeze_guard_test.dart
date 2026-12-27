import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/localization/domain_enum_labels.dart';
import 'package:frontend/core/localization/system_messages/system_message_renderer.dart';
import 'package:frontend/core/services/display_name_resolver.dart';
import 'package:frontend/features/home/widgets/home_screen_registry.dart';

void main() {
  late Map<String, dynamic> frozenRef;

  setUpAll(() {
    File refFile = File('docs/frozen_reference_2_5_1.json');
    if (!refFile.existsSync()) {
      refFile = File('../docs/frozen_reference_2_5_1.json');
    }
    expect(refFile.existsSync(), isTrue, reason: 'docs/frozen_reference_2_5_1.json must exist');
    frozenRef = jsonDecode(refFile.readAsStringSync()) as Map<String, dynamic>;
  });

  group('Permanent Freeze Guard — 2.5.1 Architecture & Naming', () {
    test('SystemMessageRenderer.phaseTitles is strictly locked to 6 phases', () {
      expect(frozenRef['phase_count'], equals(6));
      expect(frozenRef['step_count'], equals(25));

      const phaseTitles = SystemMessageRenderer.phaseTitles;
      expect(phaseTitles.length, equals(6), reason: 'Must have exactly 6 phases in phaseTitles');
      expect(phaseTitles.containsKey(7), isFalse);
      expect(phaseTitles.containsKey(8), isFalse);
      expect(phaseTitles.containsKey(9), isFalse);
      expect(phaseTitles.containsKey(10), isFalse);

      expect(phaseTitles[1]![0], equals('1. Pre-Planning & Studies'));
      expect(phaseTitles[1]![1], equals('المرحلة الأولى: التخطيط والدراسات المسبقة'));

      expect(phaseTitles[2]![0], equals('2. Shipment Initiation'));
      expect(phaseTitles[2]![1], equals('المرحلة الثانية: بداية الشحنة'));

      expect(phaseTitles[3]![0], equals('3. Booking & Doc Prep'));
      expect(phaseTitles[3]![1], equals('المرحلة الثالثة: حجز الشحن والتدقيق المستندي المبدئي'));

      expect(phaseTitles[4]![0], equals('4. Digital & Banking'));
      expect(phaseTitles[4]![1], equals('المرحلة الرابعة: التوثيق الرقمي والاعتماد البنكي'));

      expect(phaseTitles[5]![0], equals('5. Port Operations & Clearance'));
      expect(phaseTitles[5]![1], equals('المرحلة الخامسة: عمليات الميناء والتخليص الجمركي'));

      expect(phaseTitles[6]![0], equals('6. Inbound & Final Closure'));
      expect(phaseTitles[6]![1], equals('المرحلة السادسة: الاستلام المخزني والتسوية المالية'));
    });

    test('DisplayNameResolver enforces canonical 2.5.1 step labels (including STEP_07)', () {
      // STEP_07 must strictly resolve to Container Allocation
      final ar07 = DisplayNameResolver.resolveStepName('STEP_07', isArabic: true);
      final en07 = DisplayNameResolver.resolveStepName('STEP_07', isArabic: false);
      expect(en07, equals('Container Allocation'));
      expect(ar07, equals('تخصيص وتوزيع الحاويات والبضائع'));

      // All 21 canonical step codes resolve
      for (int i = 1; i <= 21; i++) {
        final code = 'STEP_${i.toString().padLeft(2, '0')}';
        final arName = DisplayNameResolver.resolveStepName(code, isArabic: true);
        final enName = DisplayNameResolver.resolveStepName(code, isArabic: false);
        expect(arName, isNotEmpty, reason: '$code must have Arabic name');
        expect(enName, isNotEmpty, reason: '$code must have English name');
        expect(arName, isNot(equals(code)), reason: '$code should resolve to meaningful name');
      }

      // Screen numbers are NOT canonical step codes
      const forbiddenSteps = [
        'STEP_88', 'STEP_89', 'STEP_70', 'STEP_65', 'STEP_51',
        'STEP_71', 'STEP_73', 'STEP_74', 'STEP_79', 'STEP_80'
      ];
      for (final forbidden in forbiddenSteps) {
        expect(
          DisplayNameResolver.stepDisplayNames.containsKey(forbidden),
          isFalse,
          reason: '$forbidden is a screen number and must NOT be in stepDisplayNames',
        );
      }
    });

    test('DomainEnumLabels has no unauthorized phases (PHASE_7..9)', () {
      final stageCodes = DomainEnums.codes[DomainEnumType.stage] ?? [];
      final phaseCodes = stageCodes.where((c) => c.startsWith('PHASE_')).toList();

      expect(phaseCodes.length, equals(6), reason: 'DomainEnumType.stage must only have 6 PHASE_* codes');
      expect(phaseCodes, containsAll(['PHASE_1', 'PHASE_2', 'PHASE_3', 'PHASE_4', 'PHASE_5', 'PHASE_6']));
      expect(phaseCodes, isNot(contains('PHASE_7')));
      expect(phaseCodes, isNot(contains('PHASE_8')));
      expect(phaseCodes, isNot(contains('PHASE_9')));
    });

    test('AppLocalizations lifecyclePhaseName strictly supports 1 through 6', () {
      const AppLocalizations ar = AppLocalizationsAr();
      const AppLocalizations en = AppLocalizationsEn();

      for (int i = 1; i <= 6; i++) {
        expect(ar.lifecyclePhaseName(i, '', ''), isNotEmpty);
        expect(en.lifecyclePhaseName(i, '', ''), isNotEmpty);
      }

      // Check canonical English titles in AppLocalizations
      expect(en.lifecyclePhaseName(1, '', ''), equals('Shipping & Customs Planning'));
      expect(en.lifecyclePhaseName(2, '', ''), equals('Budgeting & ACID Operations'));
      expect(en.lifecyclePhaseName(3, '', ''), equals('Booking & Draft Docs'));
      expect(en.lifecyclePhaseName(4, '', ''), equals('Digital Transfer & Banking'));
      expect(en.lifecyclePhaseName(5, '', ''), equals('Customs Clearance & Valuation'));
      expect(en.lifecyclePhaseName(6, '', ''), equals('Inbound Logistics & Landed Cost'));

      // Check canonical Arabic titles in AppLocalizations
      expect(ar.lifecyclePhaseName(1, '', ''), equals('دراسات الشحن والجمارك'));
      expect(ar.lifecyclePhaseName(2, '', ''), equals('اعتماد الميزانية وإجراءات التسجيل'));
      expect(ar.lifecyclePhaseName(3, '', ''), equals('الحجز الملاحي ومراجعة المسودات'));
      expect(ar.lifecyclePhaseName(4, '', ''), equals('التحويل الرقمي والإجراءات البنكية'));
      expect(ar.lifecyclePhaseName(5, '', ''), equals('التخليص الجمركي والكشف والتثمين'));
      expect(ar.lifecyclePhaseName(6, '', ''), equals('الاستلام المخزني والتكلفة الإجمالية'));
    });

    test('kHomeScreenRegistry matches canonical screens 0..87 with allowed additions 88..92', () {
      expect(kHomeScreenRegistry.length, equals(93));
      final List<dynamic> canonicalScreens = frozenRef['screens'] as List<dynamic>;
      expect(canonicalScreens.length, equals(88));

      // Screen 80 is ContainerTrackingBoardScreen
      expect(kHomeScreenRegistry[80].runtimeType.toString(), equals('ContainerTrackingBoardScreen'));
      // Screen 86 is DepositsRecoveryScreen
      expect(kHomeScreenRegistry[86].runtimeType.toString(), equals('DepositsRecoveryScreen'));
      // Screen 88 is AirFreightScreen
      expect(kHomeScreenRegistry[88].runtimeType.toString(), equals('AirFreightScreen'));
      // Screen 89 is PulseScreen
      expect(kHomeScreenRegistry[89].runtimeType.toString(), equals('PulseScreen'));
      // Screen 90 is CertificatesCenterScreen
      expect(kHomeScreenRegistry[90].runtimeType.toString(), equals('CertificatesCenterScreen'));
      // Screen 91 is DocumentValidityRulesScreen
      expect(kHomeScreenRegistry[91].runtimeType.toString(), equals('DocumentValidityRulesScreen'));
      // Screen 92 is DocumentValidityReportScreen
      expect(kHomeScreenRegistry[92].runtimeType.toString(), equals('DocumentValidityReportScreen'));

      for (int i = 0; i < 88; i++) {
        final expectedWidget = canonicalScreens[i]['widget'];
        expect(
          kHomeScreenRegistry[i].runtimeType.toString(),
          equals(expectedWidget),
          reason: 'Screen index $i must match canonical widget $expectedWidget',
        );
      }
    });

    test('Screen 70 placement enforces agreed deviation to Phase 6', () {
      final List<dynamic> deviations = frozenRef['agreed_deviations'] as List<dynamic>;
      expect(deviations.length, equals(1));
      final dev70 = deviations.firstWhere((d) => d['screen_index'] == 70);
      expect(dev70['agreed_hub_en'], equals('6. Inbound & Closure'));
      expect(dev70['base_hub_en'], equals('2. Shipment Initiation'));
    });
  });
}
