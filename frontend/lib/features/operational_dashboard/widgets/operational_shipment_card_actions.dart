import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../import_files/models/import_file_model.dart';

/// Action buttons toolbar for an operational shipment card conforming to canonical AppButton design rules.
class OperationalShipmentCardActions extends StatelessWidget {
  final ImportFileModel shipment;
  final VoidCallback? onRecordDailyUpdate;
  final VoidCallback? onSkipStep;
  final VoidCallback? onCloseShipment;
  final VoidCallback? onOpenComprehensiveReport;

  const OperationalShipmentCardActions({
    super.key,
    required this.shipment,
    this.onRecordDailyUpdate,
    this.onSkipStep,
    this.onCloseShipment,
    this.onOpenComprehensiveReport,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final s = shipment;

    return Wrap(
      spacing: 8,
      runSpacing: 6,
      alignment: WrapAlignment.end,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        if (onOpenComprehensiveReport != null)
          AppButton(
            label: l.operationalReportTitle,
            variant: AppButtonVariant.primary,
            size: AppButtonSize.small,
            icon: Icons.description_outlined,
            onPressed: onOpenComprehensiveReport,
          ),
        if (onRecordDailyUpdate != null)
          AppButton(
            label: l.recordDailyUpdate,
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            icon: Icons.post_add_rounded,
            onPressed: onRecordDailyUpdate,
          ),
        if (s.status != 'Closed' && onSkipStep != null)
          AppButton(
            label: l.skipStepBtn,
            variant: AppButtonVariant.warning,
            size: AppButtonSize.small,
            icon: Icons.fast_forward_rounded,
            onPressed: onSkipStep,
          ),
        if (s.status != 'Closed' && onCloseShipment != null)
          AppButton(
            label: l.closeStopShipment,
            variant: AppButtonVariant.danger,
            size: AppButtonSize.small,
            icon: Icons.cancel_outlined,
            onPressed: onCloseShipment,
          ),
      ],
    );
  }
}
