import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../freight_booking_ui.dart';

/// Direct single-vessel schedule and vessel information card.
class BookingFormDirectVesselCard extends StatelessWidget {
  final DateTime? etd;
  final DateTime? eta;
  final String? etaSource;
  final DateTime? atd;
  final ValueChanged<DateTime> onEtdChanged;
  final ValueChanged<DateTime> onEtaChanged;
  final ValueChanged<DateTime> onAtdChanged;
  final VoidCallback onClearAtd;

  final TextEditingController? transitDaysController;
  final ValueChanged<String>? onTransitDaysChanged;
  final TextEditingController vesselNameController;
  final TextEditingController voyageNoController;
  final TextEditingController releaseOrderNoController;
  final int expectedWhDays;

  const BookingFormDirectVesselCard({
    super.key,
    required this.etd,
    required this.eta,
    this.etaSource,
    required this.atd,
    required this.onEtdChanged,
    required this.onEtaChanged,
    required this.onAtdChanged,
    required this.onClearAtd,
    this.transitDaysController,
    this.onTransitDaysChanged,
    required this.vesselNameController,
    required this.voyageNoController,
    required this.releaseOrderNoController,
    this.expectedWhDays = 7,
  });

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final int delayDays = (atd != null && etd != null) ? atd!.difference(etd!).inDays : 0;
    final DateTime? computedWhArrival =
        eta?.add(Duration(days: (delayDays > 0 ? delayDays : 0) + expectedWhDays));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        CcFormSection(
          title: l.fbkSectionSchedule,
          icon: Icons.event_note,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              CcFieldRow(
                children: [
                  AppDatePickerField(
                    label: l.freightBookingEtdLabel,
                    value: etd,
                    validator: (_) => etd == null ? l.fbkValidatorEtd : null,
                    onChanged: (d) {
                      if (d != null) onEtdChanged(d);
                    },
                  ),
                  AppDatePickerField(
                    label: l.freightBookingEtaLabel,
                    value: eta,
                    validator: (_) => eta == null ? l.fbkValidatorEta : null,
                    onChanged: (d) {
                      if (d != null) onEtaChanged(d);
                    },
                  ),
                  AppDatePickerField(
                    label: l.freightBookingAtdLabel,
                    value: atd,
                    onChanged: (d) {
                      if (d != null) {
                        onAtdChanged(d);
                      } else {
                        onClearAtd();
                      }
                    },
                  ),
                ],
              ),
              if (transitDaysController != null) ...[
                const SizedBox(height: 10),
                CcFieldRow(
                  children: [
                    CcField(
                      label: l.freightBookingTransitDaysInput,
                      child: TextFormField(
                        controller: transitDaysController,
                        keyboardType: TextInputType.number,
                        decoration: ccInputDecoration(
                          prefix: Icons.timelapse_outlined,
                          hint: l.freightBookingEtaAutoCalculatedHint,
                        ),
                        onChanged: onTransitDaysChanged,
                        validator: (v) {
                          if (v == null || v.trim().isEmpty) return null;
                          final n = int.tryParse(v.trim());
                          return (n == null || n < 0) ? l.fbkWarehouseExpectedDaysInvalid : null;
                        },
                      ),
                    ),
                    if (eta != null)
                      CcField(
                        label: l.freightBookingEtaSourceLabel,
                        child: Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: Padding(
                            padding: const EdgeInsets.symmetric(vertical: 8),
                            child: FbkEtaSourceBadge(
                              eta: eta!.toIso8601String(),
                              etaSource: etaSource,
                              size: AppStatusBadgeSize.medium,
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
              ],
              const SizedBox(height: 10),
              FbkNotice(
                message: delayDays > 0 ? l.freightBookingDelayBannerDelayed(delayDays) : l.freightBookingDelayBannerOnTime,
                severity: delayDays > 0 ? AppSeverity.danger : AppSeverity.success,
                icon: delayDays > 0 ? Icons.alarm_off : Icons.check_circle,
                trailing: computedWhArrival == null
                    ? null
                    : l.freightBookingExpectedWhArrival(FbkFormat.pickedDate(computedWhArrival)),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        CcFormSection(
          title: l.fbkSectionVessel,
          icon: Icons.directions_boat_filled_outlined,
          child: CcFieldRow(
            children: [
              CcField(
                label: l.freightBookingVesselNameInput,
                child: TextFormField(
                  controller: vesselNameController,
                  decoration: ccInputDecoration(prefix: Icons.directions_boat_filled_outlined),
                ),
              ),
              CcField(
                label: l.freightBookingVoyageNoInput,
                child: TextFormField(
                  controller: voyageNoController,
                  textDirection: TextDirection.ltr,
                  decoration: ccInputDecoration(prefix: Icons.tag),
                ),
              ),
              CcField(
                label: l.freightBookingReleaseOrderInput,
                child: TextFormField(
                  controller: releaseOrderNoController,
                  textDirection: TextDirection.ltr,
                  decoration: ccInputDecoration(prefix: Icons.assignment_turned_in_outlined),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
