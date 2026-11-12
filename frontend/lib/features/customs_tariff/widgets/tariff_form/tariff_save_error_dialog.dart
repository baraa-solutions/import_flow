import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';

/// Error dialog presented when saving customs tariff encounters validation or backend errors.
/// Decomposed to strictly enforce the 400-line ceiling and eliminate ad-hoc styling.
class TariffSaveErrorDialog extends StatelessWidget {
  final String title;
  final String intro;
  final String errorMessage;
  final String actionLabel;

  const TariffSaveErrorDialog({
    super.key,
    required this.title,
    required this.intro,
    required this.errorMessage,
    required this.actionLabel,
  });

  static Future<void> show(
    BuildContext context, {
    required String title,
    required String intro,
    required String errorMessage,
    required String actionLabel,
  }) {
    return showDialog(
      context: context,
      builder: (ctx) => TariffSaveErrorDialog(
        title: title,
        intro: intro,
        errorMessage: errorMessage,
        actionLabel: actionLabel,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Row(
        children: [
          const Icon(Icons.error_outline_rounded, color: AppTheme.crimson),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              title,
              style: const TextStyle(
                color: AppTheme.crimson,
                fontWeight: FontWeight.bold,
                fontSize: 15,
              ),
            ),
          ),
        ],
      ),
      content: SizedBox(
        width: 480,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                intro,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 13,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
              const SizedBox(height: 10),
              Container(
                width: double.infinity,
                padding: const EdgeInsetsDirectional.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.crimson.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.25)),
                ),
                child: SelectableText(
                  errorMessage,
                  style: const TextStyle(
                    fontSize: 12,
                    height: 1.5,
                    color: AppTheme.crimson,
                    fontFamily: 'monospace',
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        AppButton(
          label: actionLabel,
          variant: AppButtonVariant.primary,
          onPressed: () => Navigator.pop(context),
        ),
      ],
    );
  }
}
