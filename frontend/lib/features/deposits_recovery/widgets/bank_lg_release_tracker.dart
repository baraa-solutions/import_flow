import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../deposits_recovery_provider.dart';

class BankLgReleaseTracker extends ConsumerWidget {
  final List<RefundableDepositModel> lgDeposits;

  const BankLgReleaseTracker({super.key, required this.lgDeposits});

  void _showReleaseDialog(BuildContext context, WidgetRef ref, RefundableDepositModel deposit) {
    final l10n = context.l10n;
    final refController = TextEditingController();
    DateTime? releaseDate = DateTime.now();
    final notesController = TextEditingController();

    final screenSize = MediaQuery.sizeOf(context);
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(480.0, screenSize.width * 0.9),
              maxHeight: screenSize.height * 0.85,
            ),
            child: SelectionArea(
              child: SingleChildScrollView(
                child: Padding(
                  padding: const EdgeInsets.all(20.0),
                  child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.depositsRecoveryReleaseDialogTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 4),
                    Text('${l10n.depositsRecoveryLgNumberPrefix} ${deposit.bankLgNumber ?? l10n.logisticsExceptionsUnspecified}', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                    const Divider(height: 20),
                    TextField(
                      controller: refController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryReleaseLetterRefLabel),
                    ),
                    const SizedBox(height: 12),
                    AppDatePickerField(
                      label: l10n.depositsRecoveryOriginalReturnDateLabel,
                      value: releaseDate,
                      onChanged: (d) => setDialogState(() => releaseDate = d),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: notesController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryReleaseNotesLabel),
                    ),
                    const SizedBox(height: 20),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        AppButton(label: l10n.cancel, variant: AppButtonVariant.ghost, onPressed: () => Navigator.of(ctx).pop()),
                        const SizedBox(width: 8),
                        AppButton(
                          label: l10n.depositsRecoveryConfirmReleaseBtn,
                          variant: AppButtonVariant.primary,
                          onPressed: () async {
                            if (releaseDate == null || refController.text.trim().isEmpty) return;
                            await ref.read(depositsRecoveryActionsProvider).releaseBankLg(
                                  deposit.id,
                                  refController.text.trim(),
                                  releaseDate!.toIso8601String().substring(0, 10),
                                  notesController.text.trim(),
                                );
                            if (ctx.mounted) Navigator.of(ctx).pop();
                          },
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;

    if (lgDeposits.isEmpty) {
      return Center(child: Text(l10n.depositsRecoveryBankLgEmpty));
    }

    return SelectionArea(
      child: ListView.builder(
        padding: density.contentPadding,
        itemCount: lgDeposits.length,
        itemBuilder: (ctx, idx) {
          final item = lgDeposits[idx];
          final isReleased = item.recoveryStatus == 'LG_RELEASED';

          return Card(
            margin: EdgeInsets.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
            child: Padding(
              padding: density.cardPadding,
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: isReleased
                          ? AppTheme.emerald.withValues(alpha: 0.1)
                          : AppTheme.charcoal.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Icon(
                      Icons.account_balance_rounded,
                      color: isReleased ? AppTheme.emerald : AppTheme.charcoal,
                      size: 24,
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Row(
                                children: [
                                  Flexible(
                                    child: Text(
                                      item.beneficiaryName,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        fontWeight: FontWeight.bold,
                                        fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  if (item.bankLgNumber != null)
                                    InkWell(
                                      onTap: () => CopyHelper.copy(ctx, item.bankLgNumber!),
                                      child: Text(
                                        '${l10n.depositsRecoveryLgNumberPrefix} ${item.bankLgNumber}',
                                        style: TextStyle(
                                          color: AppTheme.cobalt,
                                          fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            AppStatusBadge(
                              label: isReleased ? l10n.depositsRecoveryStatusLgReleased : l10n.depositsRecoveryStatusLgActive,
                              severity: isReleased ? AppSeverity.success : AppSeverity.warning,
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Wrap(
                          spacing: 16,
                          runSpacing: 4,
                          children: [
                            Text('${l10n.depositsRecoveryIssuingBankCol} ${item.bankLgIssuingBank ?? l10n.logisticsExceptionsUnspecified}', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                            Text('${l10n.depositsRecoveryGuaranteeAmtLabel} ${item.depositAmount.toStringAsFixed(2)} ${l10n.egpCurrency}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.charcoal)),
                            if (item.bankLgExpiryDate != null)
                              Text('${l10n.depositsRecoveryExpiryDateCol} ${item.bankLgExpiryDate}', style: const TextStyle(fontSize: 12, color: AppTheme.crimson)),
                            if (isReleased && item.refundReference != null)
                              Text('${l10n.depositsRecoveryReleaseDateCol} ${item.refundReference}', style: const TextStyle(fontSize: 12, color: AppTheme.emerald, fontWeight: FontWeight.bold)),
                          ],
                        ),
                      ],
                    ),
                  ),
                  if (!isReleased) ...[
                    const SizedBox(width: 12),
                    AppButton(
                      label: l10n.depositsRecoveryReleaseLgBtn,
                      icon: Icons.lock_open_rounded,
                      variant: AppButtonVariant.primary,
                      onPressed: () => _showReleaseDialog(ctx, ref, item),
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
