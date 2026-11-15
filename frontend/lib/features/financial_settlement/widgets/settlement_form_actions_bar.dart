import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/buttons/app_button.dart';

class SettlementFormActionsBar extends StatelessWidget {
  final bool isLoading;
  final VoidCallback onLiveReload;
  final VoidCallback onReset;
  final VoidCallback onCancel;
  final VoidCallback onSave;

  const SettlementFormActionsBar({
    super.key,
    required this.isLoading,
    required this.onLiveReload,
    required this.onReset,
    required this.onCancel,
    required this.onSave,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Row(
      mainAxisAlignment: MainAxisAlignment.end,
      children: [
        AppButton(
          label: l10n.financialSettlementLiveReloadBtn,
          variant: AppButtonVariant.ghost,
          size: AppButtonSize.small,
          icon: Icons.refresh,
          onPressed: isLoading ? null : onLiveReload,
        ),
        const SizedBox(width: 8),
        AppButton(
          label: l10n.financialSettlementResetFormBtn,
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.small,
          icon: Icons.cleaning_services_outlined,
          onPressed: isLoading ? null : onReset,
        ),
        const SizedBox(width: 8),
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.secondary,
          onPressed: isLoading ? null : onCancel,
        ),
        const SizedBox(width: 8),
        AppButton(
          key: const Key('settlementSaveButton'),
          label: l10n.financialSettlementSaveAndAllocateBtn,
          variant: AppButtonVariant.success,
          icon: Icons.check_circle_outline,
          isLoading: isLoading,
          onPressed: isLoading ? null : onSave,
        ),
      ],
    );
  }
}
