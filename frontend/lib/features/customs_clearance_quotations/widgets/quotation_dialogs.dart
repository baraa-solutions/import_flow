import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../providers/customs_clearance_quotations_provider.dart';

export 'quotation_dialog_helpers.dart';
export 'create_rfq_dialog.dart';
export 'add_quotation_dialog.dart';
export 'add_price_item_dialog.dart';

// =============================================================================
// Confirmations
// =============================================================================

/// Confirms and awards a quotation; shows the success / backend-error snackbar.
Future<void> confirmAwardQuotation(BuildContext context, WidgetRef ref, int rfqId, int quotationId) async {
  final l10n = context.l10n;
  final messenger = ScaffoldMessenger.of(context);
  final confirm = await AppConfirmDialog.show(
    context,
    title: l10n.clearanceQuotesConfirmAwardTitle,
    message: l10n.clearanceQuotesConfirmAwardContent,
    confirmLabel: l10n.clearanceQuotesConfirmAwardBtn,
    cancelLabel: l10n.cancel,
    confirmVariant: AppButtonVariant.success,
    icon: Icons.verified_rounded,
  );

  if (confirm != true) return;
  try {
    await ref.read(customsClearanceQuotationsProvider.notifier).awardQuotation(rfqId, quotationId);
    if (!context.mounted) return;
    messenger.showSnackBar(
      AppTheme.snackBar(
        context,
        l10n.clearanceQuotesAwardSuccessSnackbar,
        severity: AppSeverity.success,
      ),
    );
  } catch (e) {
    if (!context.mounted) return;
    messenger.showSnackBar(
      AppTheme.snackBar(
        context,
        '${l10n.errorPrefix}: ${ApiErrorText.of(l10n, e)}',
        severity: AppSeverity.danger,
      ),
    );
  }
}

/// Confirms and deletes a quotation (backend errors are shown, not swallowed).
Future<void> confirmDeleteQuotation(BuildContext context, WidgetRef ref, int quotationId) async {
  final l10n = context.l10n;
  final messenger = ScaffoldMessenger.of(context);
  final confirm = await AppConfirmDialog.showDelete(
    context,
    title: l10n.clearanceQuotesConfirmDeleteQuoteTitle,
    message: l10n.clearanceQuotesConfirmDeleteQuoteContent,
  );

  if (confirm != true) return;
  try {
    await ref.read(customsClearanceQuotationsProvider.notifier).deleteQuotation(quotationId);
  } catch (e) {
    if (!context.mounted) return;
    messenger.showSnackBar(
      AppTheme.snackBar(
        context,
        '${l10n.errorPrefix}: ${ApiErrorText.of(l10n, e)}',
        severity: AppSeverity.danger,
      ),
    );
  }
}
