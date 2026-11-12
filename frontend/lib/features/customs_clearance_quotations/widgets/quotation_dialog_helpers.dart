import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../external_service_providers/models/partner_model.dart';
import '../../external_service_providers/providers/partners_provider.dart';

Widget copySuffix(BuildContext ctx, AppLocalizations l10n, TextEditingController c, {double size = 16}) =>
    IconButton(
      icon: Icon(Icons.copy_rounded, size: size),
      tooltip: l10n.copy,
      onPressed: () => CopyHelper.copy(ctx, c.text),
    );

InputDecoration quotationDec(String label, {Widget? suffix, Widget? prefix}) => InputDecoration(
      labelText: label,
      border: const OutlineInputBorder(),
      isDense: true,
      suffixIcon: suffix,
      prefixIcon: prefix,
    );

/// Footer of every quotation dialog: neutral cancel + one primary action with
/// an in-button spinner (no repeat taps while saving).
List<Widget> quotationActions(
  BuildContext ctx,
  AppLocalizations l10n, {
  required String confirmLabel,
  required bool busy,
  required VoidCallback onConfirm,
  AppButtonVariant variant = AppButtonVariant.primary,
}) =>
    [
      AppButton(
        label: l10n.cancel,
        variant: AppButtonVariant.secondary,
        size: AppButtonSize.small,
        onPressed: busy ? null : () => Navigator.pop(ctx),
      ),
      AppButton(
        label: confirmLabel,
        variant: variant,
        size: AppButtonSize.small,
        isLoading: busy,
        onPressed: busy ? null : onConfirm,
      ),
    ];

/// Runs [action]; on failure shows the backend error (ApiErrorText) and keeps
/// the dialog open. Returns true when it succeeded.
Future<bool> guardedQuotationAction(
  BuildContext ctx,
  AppLocalizations l10n,
  Future<void> Function() action,
) async {
  final messenger = ScaffoldMessenger.of(ctx);
  try {
    await action();
    return true;
  } catch (e) {
    if (!ctx.mounted) return false;
    messenger.showSnackBar(
      AppTheme.snackBar(
        ctx,
        '${l10n.errorPrefix}: ${ApiErrorText.of(l10n, e)}',
        severity: AppSeverity.danger,
      ),
    );
    return false;
  }
}

List<PartnerModel> getBrokerPartners(WidgetRef ref) =>
    ref.read(partnersProvider).value?.where((p) => p.partnerType == 'Customs Broker' || p.partnerType == 'Freight Forwarder').toList() ?? [];
