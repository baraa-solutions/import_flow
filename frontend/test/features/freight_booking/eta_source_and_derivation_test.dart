import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/freight_booking/models/freight_booking_model.dart';
import 'package:frontend/features/freight_booking/models/shipment_eta_tracking_log_model.dart';
import 'package:frontend/features/freight_booking/widgets/booking_form/booking_form_controller.dart';
import 'package:frontend/features/freight_booking/widgets/freight_booking_registry_row.dart';
import 'package:frontend/features/freight_booking/widgets/freight_booking_ui.dart';
import 'package:frontend/features/freight_booking/widgets/freight_booking_view_dialog.dart';

import '../../helpers/localized_app.dart';

void main() {
  group('G-06 ETA Derivation & Source Badge Tests', () {
    test('ShipmentBookingModel parses and serializes etaSource', () {
      final json = {
        'booking_id': 11,
        'booking_code': 'BKG-2026-0011',
        'etd': '2026-11-01T08:00:00Z',
        'eta': '2026-11-19T08:00:00Z',
        'eta_source': 'ESTIMATED',
        'transit_time_days': 18,
        'status': 'Draft',
        'created_at': '2026-11-01T08:00:00Z',
        'updated_at': '2026-11-01T08:00:00Z',
      };
      final model = ShipmentBookingModel.fromJson(json);
      expect(model.etaSource, 'ESTIMATED');
      expect(model.transitTimeDays, 18);
      expect(model.toJson()['eta_source'], 'ESTIMATED');
    });

    test('ShipmentEtaTrackingLogModel parses previousEta and etaSource', () {
      final log = ShipmentEtaTrackingLogModel.fromJson({
        'log_id': 3,
        'booking_id': 11,
        'import_file_id': 1,
        'tracking_date': '2026-11-10T09:00:00Z',
        'previous_eta': '2026-11-19T08:00:00Z',
        'current_eta': '2026-11-22T08:00:00Z',
        'eta_source': 'AIS_LIVE',
        'delay_days': 3,
        'created_at': '2026-11-10T09:00:00Z',
      });
      expect(log.previousEta, '2026-11-19T08:00:00Z');
      expect(log.etaSource, 'AIS_LIVE');
    });

    test('BookingFormController auto-derives ETA from ETD + transit days and switches to MANUAL on override', () {
      final ctrl = BookingFormController();
      ctrl.init(null, false);
      addTearDown(ctrl.dispose);

      ctrl.updateEtd(DateTime(2026, 11, 1));
      ctrl.transitDays.text = '15';
      ctrl.updateTransitDays('15');

      expect(ctrl.eta, DateTime(2026, 11, 16));
      expect(ctrl.etaSource, 'ESTIMATED');

      // Explicit manual override updates etaSource to MANUAL
      ctrl.updateEta(DateTime(2026, 11, 20));
      expect(ctrl.etaSource, 'MANUAL');
      expect(ctrl.transitDays.text, '19');

      final payload = ctrl.buildPayload();
      expect(payload['eta_source'], 'MANUAL');
      expect(payload['transit_time_days'], 19);
    });

    testWidgets('Registry row and view dialog display ETA source badges clearly', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1280, 900));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      final trackedBooking = ShipmentBookingModel(
        bookingId: 12,
        bookingCode: 'BKG-2026-0012',
        etd: '2026-11-01T00:00:00Z',
        eta: '2026-11-21T00:00:00Z',
        etaSource: 'TRACKING',
        transitTimeDays: 20,
        status: 'Sailed',
        createdAt: '2026-11-01T00:00:00Z',
        updatedAt: '2026-11-10T00:00:00Z',
      );

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  FbkRegistryRow(
                    booking: trackedBooking,
                    fileName: 'Test File',
                    fileCode: 'IMP-2026-0012',
                    fileTitle: 'IMP-2026-0012',
                    actions: FbkRowActions(
                      onView: () {},
                      onEdit: () {},
                      onClone: () {},
                      onPrint: () {},
                      onDelete: () {},
                      onCopyRow: () {},
                      onConfirmBooking: () {},
                      onDeparture: () {},
                      onReviewDraftBl: () {},
                    ),
                  ),
                  const FbkEtaSourceBadge(eta: '2026-11-21', etaSource: 'ESTIMATED'),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Live Tracking'), findsOneWidget);
      expect(find.text('Estimated'), findsOneWidget);

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: FreightBookingViewDialog(booking: trackedBooking),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Live Tracking'), findsOneWidget);
    });
  });
}
