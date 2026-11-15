import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_controller.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_origin_agent_card.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_precision_cutoffs_card.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_route_switcher.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_transshipment_legs_card.dart';

import '../../helpers/localized_app.dart';

void main() {
  group('Carrier Freight Booking Overhaul — Multi-Leg & Precision Cut-offs', () {
    testWidgets('Route Switcher toggles direct and indirect transshipment states cleanly', (tester) async {
      bool isDirect = true;

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: StatefulBuilder(
              builder: (context, setState) {
                return BookingFormRouteSwitcher(
                  isDirectRoute: isDirect,
                  isArabic: true,
                  onRouteTypeChanged: (val) => setState(() => isDirect = val),
                );
              },
            ),
          ),
        ),
      );

      expect(find.text('شحنة مباشرة'), findsOneWidget);
      expect(find.text('ترانزيت متعدد المراحل'), findsOneWidget);

      // Tap on Transshipment
      await tester.tap(find.text('ترانزيت متعدد المراحل'));
      await tester.pumpAndSettle();
      expect(isDirect, isFalse);

      // Tap on Direct
      await tester.tap(find.text('شحنة مباشرة'));
      await tester.pumpAndSettle();
      expect(isDirect, isTrue);
    });

    testWidgets('Transshipment Legs Card renders summary pill bar and supports adding legs', (tester) async {
      List<TransshipmentLegModel> legs = [
        const TransshipmentLegModel(
          legSequence: 1,
          legType: 'mother_vessel',
          fromPort: 'Shanghai Port',
          toPort: 'Port Said Hub',
          vesselName: 'TRAIGUEN',
          voyageNumber: '646S',
          serviceLoopCode: 'EMX',
          transitDays: 16,
          dwellWindowDays: 2,
        ),
        const TransshipmentLegModel(
          legSequence: 2,
          legType: 'connecting_vessel',
          fromPort: 'Port Said Hub',
          toPort: 'Alexandria Port',
          vesselName: 'MAERSK WAKAYAMA',
          voyageNumber: '650S',
          serviceLoopCode: 'EM1',
          transitDays: 6,
          dwellWindowDays: 0,
        ),
      ];

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: StatefulBuilder(
              builder: (context, setState) {
                return SingleChildScrollView(
                  child: BookingFormTransshipmentLegsCard(
                    legs: legs,
                    polName: 'Shanghai Port',
                    podName: 'Alexandria Port',
                    onLegsChanged: (updated) => setState(() => legs = updated),
                  ),
                );
              },
            ),
          ),
        ),
      );

      // Verify Header summary pill bar components
      expect(find.text('Shanghai Port'), findsWidgets);
      expect(find.text('Alexandria Port'), findsWidgets);
      expect(find.text('24 يوم إجمالي'), findsOneWidget);
      expect(find.text('EMX'), findsWidgets);
      expect(find.text('EM1'), findsWidgets);
      expect(find.text('TRAIGUEN (646S)'), findsOneWidget);
      expect(find.text('MAERSK WAKAYAMA (650S)'), findsOneWidget);

      // Verify Leg Cards
      expect(find.text('السفينة الرئيسية'), findsOneWidget);
      expect(find.text('السفينة الوسيطة'), findsOneWidget);

      // Add a third leg
      final addBtnFinder = find.text('إضافة مرحلة ترانزيت');
      await tester.ensureVisible(addBtnFinder);
      await tester.tap(addBtnFinder);
      await tester.pumpAndSettle();

      expect(legs.length, 3);
      expect(legs[2].legSequence, 3);
      expect(legs[2].legType, 'feeder_vessel');
      expect(find.text('سفينة التغذية'), findsOneWidget);
    });

    testWidgets('Origin Agent Details Card displays inputs and validates email format', (tester) async {
      final nameCtrl = TextEditingController(text: 'Shanghai Freight Forwarding Ltd');
      final contactCtrl = TextEditingController(text: 'Mr. Zhang Wei');
      final emailCtrl = TextEditingController(text: 'invalid-email');
      final phoneCtrl = TextEditingController(text: '+86 21 6888 8888');
      final depotCtrl = TextEditingController(text: 'Pudong Container Yard #4');
      DateTime? sentDate = DateTime(2026, 11, 10);
      final formKey = GlobalKey<FormState>();

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: Form(
              key: formKey,
              child: SingleChildScrollView(
                child: BookingFormOriginAgentCard(
                  agentNameController: nameCtrl,
                  agentContactController: contactCtrl,
                  agentEmailController: emailCtrl,
                  agentPhoneController: phoneCtrl,
                  emptyPickupDepotController: depotCtrl,
                  agentDataSentDate: sentDate,
                  onAgentDataSentDateChanged: (d) => sentDate = d,
                ),
              ),
            ),
          ),
        ),
      );

      expect(find.text('بيانات وكيل الشحن في دولة المصدر'), findsOneWidget);
      expect(find.text('Shanghai Freight Forwarding Ltd'), findsOneWidget);
      expect(find.text('Mr. Zhang Wei'), findsOneWidget);
      expect(find.text('Pudong Container Yard #4'), findsOneWidget);

      // Validate email format
      final isValid = formKey.currentState!.validate();
      await tester.pumpAndSettle();
      expect(isValid, isFalse);
      expect(find.text('البريد الإلكتروني غير صحيح'), findsOneWidget);

      // Enter valid email
      emailCtrl.text = 'zhang.wei@shanghai-freight.cn';
      final isNowValid = formKey.currentState!.validate();
      await tester.pumpAndSettle();
      expect(isNowValid, isTrue);
    });

    testWidgets('Precision Cut-offs Card displays dates, times, and early storage warning notice', (tester) async {
      final docTimeCtrl = TextEditingController(text: '12:00');
      final vgmTimeCtrl = TextEditingController(text: '15:00');
      final fclTimeCtrl = TextEditingController(text: '18:00');
      final dgTimeCtrl = TextEditingController(text: '10:00');
      final polTerminalCtrl = TextEditingController(text: 'Mpet K1742 Deurganck Terminal');
      final podTerminalCtrl = TextEditingController(text: 'Dekheila Container Terminal');
      DateTime? docDate = DateTime(2026, 11, 12);
      DateTime? vgmDate = DateTime(2026, 11, 13);
      DateTime? fclDate = DateTime(2026, 11, 14);
      DateTime? dgDate = DateTime(2026, 11, 11);
      DateTime? gateInDate = DateTime(2026, 11, 8);

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: BookingFormPrecisionCutoffsCard(
                docCutoffDate: docDate,
                onDocCutoffDateChanged: (d) => docDate = d,
                docCutoffTimeController: docTimeCtrl,
                vgmCutoffDate: vgmDate,
                onVgmCutoffDateChanged: (d) => vgmDate = d,
                vgmCutoffTimeController: vgmTimeCtrl,
                fclCutoffDate: fclDate,
                onFclCutoffDateChanged: (d) => fclDate = d,
                fclCutoffTimeController: fclTimeCtrl,
                dgCutoffDate: dgDate,
                onDgCutoffDateChanged: (d) => dgDate = d,
                dgCutoffTimeController: dgTimeCtrl,
                earliestGateInDate: gateInDate,
                onEarliestGateInDateChanged: (d) => gateInDate = d,
                polTerminalController: polTerminalCtrl,
                podTerminalController: podTerminalCtrl,
              ),
            ),
          ),
        ),
      );

      expect(find.text('المواعيد النهائية الدقيقة للشحن والمحطات'), findsOneWidget);
      expect(find.text('Mpet K1742 Deurganck Terminal'), findsOneWidget);
      expect(find.text('Dekheila Container Terminal'), findsOneWidget);
      expect(find.text('تاريخ بدء قبول الحاويات لتجنب غرامات الأرضيات المبكرة (Early Storage)'), findsOneWidget);
    });

    test('BookingFormController correctly serializes multi-leg routing and precision cutoffs in payload', () {
      final ctrl = BookingFormController();
      ctrl.init(null, false);

      ctrl.isDirectRoute = false;
      ctrl.transshipmentLegs = [
        const TransshipmentLegModel(
          legSequence: 1,
          fromPort: 'Ningbo',
          toPort: 'Port Said',
          vesselName: 'TRAIGUEN',
          voyageNumber: '646S',
          serviceLoopCode: 'EMX',
          transitDays: 14,
          dwellWindowDays: 3,
        ),
        const TransshipmentLegModel(
          legSequence: 2,
          fromPort: 'Port Said',
          toPort: 'Dekheila',
          vesselName: 'FEEDER 1',
          voyageNumber: '101N',
          serviceLoopCode: 'FD1',
          transitDays: 2,
          dwellWindowDays: 0,
        ),
      ];

      ctrl.originAgentName.text = 'China Logistics Co.';
      ctrl.originAgentContact.text = 'Li Na';
      ctrl.originAgentEmail.text = 'lina@chinalogistics.cn';
      ctrl.originAgentPhone.text = '+86 21 00000000';
      ctrl.emptyPickupDepot.text = 'Ningbo Port Yard 3';
      ctrl.agentDataSentToSupplierDate = DateTime(2026, 11, 5);

      ctrl.docCutoffDate = DateTime(2026, 11, 10);
      ctrl.docCutoffTime.text = '14:30';
      ctrl.vgmCutoffDate = DateTime(2026, 11, 11);
      ctrl.vgmCutoffTime.text = '16:00';
      ctrl.fclCutoffDate = DateTime(2026, 11, 12);
      ctrl.fclCutoffTime.text = '18:00';
      ctrl.dgCutoffDate = DateTime(2026, 11, 9);
      ctrl.dgCutoffTime.text = '12:00';
      ctrl.earliestGateInDate = DateTime(2026, 11, 6);
      ctrl.polTerminalName.text = 'Ningbo Beilun Terminal';
      ctrl.podTerminalName.text = 'Dekheila Pier 4';

      final payload = ctrl.buildPayload();

      expect(payload['is_direct_route'], isFalse);
      expect((payload['routing_legs_data'] as List).length, 2);
      expect(payload['total_transit_days'], 19);

      expect(payload['origin_agent_name'], 'China Logistics Co.');
      expect(payload['origin_agent_contact_person'], 'Li Na');
      expect(payload['origin_agent_email'], 'lina@chinalogistics.cn');
      expect(payload['empty_pickup_depot'], 'Ningbo Port Yard 3');
      expect(payload['agent_data_sent_to_supplier_date'], contains('2026-11-05'));

      expect(payload['doc_cutoff_date'], contains('2026-11-10T14:30'));
      expect(payload['si_cutoff_date'], contains('2026-11-10T14:30'));
      expect(payload['vgm_cutoff_date'], contains('2026-11-11T16:00'));
      expect(payload['fcl_cutoff_date'], contains('2026-11-12T18:00'));
      expect(payload['cargo_cutoff_date'], contains('2026-11-12T18:00'));
      expect(payload['dg_cutoff_date'], contains('2026-11-09T12:00'));
      expect(payload['earliest_gate_in_date'], contains('2026-11-06'));
      expect(payload['pol_terminal_name'], 'Ningbo Beilun Terminal');
      expect(payload['pod_terminal_name'], 'Dekheila Pier 4');

      ctrl.dispose();
    });
  });
}
