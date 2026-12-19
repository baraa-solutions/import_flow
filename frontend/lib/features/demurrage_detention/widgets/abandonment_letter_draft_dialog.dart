import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';

/// No draft data, clipboard action or export path during the legal review.
class AbandonmentLetterHold extends StatelessWidget {
  const AbandonmentLetterHold({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        AppButton(
          label: l10n.extensionLetterDraft,
          icon: Icons.lock_outline,
          variant: AppButtonVariant.secondary,
          size: AppButtonSize.small,
          onPressed: null,
        ),
        const SizedBox(height: 4),
        Text(
          l10n.customsLegalReview,
          style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
        ),
      ],
    );
  }
}
