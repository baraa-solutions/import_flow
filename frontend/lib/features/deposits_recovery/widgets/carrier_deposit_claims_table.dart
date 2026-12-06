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

class CarrierDepositClaimsTable extends ConsumerWidget {
  final List<RefundableDepositModel> deposits;

  const CarrierDepositClaimsTable({super.key, required this.deposits});

  void _showLinkEirDialog(BuildContext context, WidgetRef ref, RefundableDepositModel deposit) {
    final l10n = context.l10n;
    final eirController = TextEditingController(text: deposit.eirNumber ?? '');
    final containerController = TextEditingController(text: deposit.containerNumber ?? '');
    DateTime? returnDate = deposit.eirReturnDate != null ? DateTime.tryParse(deposit.eirReturnDate!) : DateTime.now();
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
                    Text(l10n.depositsRecoveryLinkEirDialogTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 4),
                    Text('${l10n.depositsRecoveryCarrierLineLabel} ${deposit.beneficiaryName}', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                    const Divider(height: 20),
                    TextField(
                      controller: containerController,
                      decoration: InputDecoration(labelText: l10n.containerTrackingColNumber),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: eirController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryEirNumberLabel),
                    ),
                    const SizedBox(height: 12),
                    AppDatePickerField(
                      label: l10n.depositsRecoveryEirReturnDateLabel,
                      value: returnDate,
                      onChanged: (d) => setDialogState(() => returnDate = d),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: notesController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryConditionNotesLabel),
                    ),
                    const SizedBox(height: 20),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        AppButton(label: l10n.cancel, variant: AppButtonVariant.ghost, onPressed: () => Navigator.of(ctx).pop()),
                        const SizedBox(width: 8),
                        AppButton(
                          label: l10n.depositsRecoveryConfirmLinkEirBtn,
                          variant: AppButtonVariant.primary,
                          onPressed: () async {
                            if (returnDate == null || eirController.text.trim().isEmpty) return;
                            await ref.read(depositsRecoveryActionsProvider).linkEir(
                                  deposit.id,
                                  containerController.text.trim(),
                                  eirController.text.trim(),
                                  returnDate!.toIso8601String().substring(0, 10),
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

  void _showSettleDialog(BuildContext context, WidgetRef ref, RefundableDepositModel deposit) {
    final l10n = context.l10n;
    final refundedController = TextEditingController(text: deposit.depositAmount.toStringAsFixed(2));
    final deductionController = TextEditingController(text: '0.00');
    final refController = TextEditingController();
    final reasonController = TextEditingController();
    DateTime? refundDate = DateTime.now();
    final screenSize = MediaQuery.sizeOf(context);

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(500.0, screenSize.width * 0.9),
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
                    Text(l10n.depositsRecoverySettleDialogTitle, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 4),
                    Text(l10n.depositsRecoveryOriginalDepositAmt(deposit.depositAmount.toStringAsFixed(2), l10n.egpCurrency), style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                    const Divider(height: 20),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: refundedController,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l10n.depositsRecoveryRefundedAmtLabel),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextField(
                            controller: deductionController,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l10n.depositsRecoveryDeductionAmtLabel),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    AppDatePickerField(
                      label: l10n.depositsRecoveryRefundDateLabel,
                      value: refundDate,
                      onChanged: (d) => setDialogState(() => refundDate = d),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: refController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryTransferRefLabel),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: reasonController,
                      decoration: InputDecoration(labelText: l10n.depositsRecoveryDeductionReasonLabel),
                    ),
                    const SizedBox(height: 20),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        AppButton(label: l10n.cancel, variant: AppButtonVariant.ghost, onPressed: () => Navigator.of(ctx).pop()),
                        const SizedBox(width: 8),
                        AppButton(
                          label: l10n.depositsRecoveryConfirmSettlementBtn,
                          variant: AppButtonVariant.primary,
                          onPressed: () async {
                            final refAmt = double.tryParse(refundedController.text.trim()) ?? 0.0;
                            final dedAmt = double.tryParse(deductionController.text.trim()) ?? 0.0;
                            if (refundDate == null) return;
                            await ref.read(depositsRecoveryActionsProvider).settleRefund(
                                  deposit.id,
                                  {
                                    'refunded_amount': refAmt,
                                    'deduction_amount': dedAmt,
                                    'refund_date': refundDate!.toIso8601String().substring(0, 10),
                                    'refund_reference': refController.text.trim(),
                                    'deduction_reason': reasonController.text.trim(),
                                  },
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

    if (deposits.isEmpty) {
      return Center(child: Text(l10n.depositsRecoveryCarrierEmpty));
    }

    return SelectionArea(
      child: ListView.builder(
        padding: density.contentPadding,
        itemCount: deposits.length,
        itemBuilder: (ctx, idx) {
          final item = deposits[idx];
          return Card(
            margin: EdgeInsets.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
            child: Padding(
              padding: density.cardPadding,
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.cobalt.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: const Icon(Icons.directions_boat_rounded, color: AppTheme.cobalt, size: 24),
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
                                  InkWell(
                                    onTap: () => CopyHelper.copy(ctx, item.depositCode),
                                    child: Text(
                                      item.depositCode,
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
                              label: item.recoveryStatus == 'REFUNDED'
                                  ? l10n.depositsRecoveryStatusRefunded
                                  : item.recoveryStatus == 'SUBMITTED'
                                      ? l10n.depositsRecoveryStatusSubmitted
                                      : l10n.depositsRecoveryStatusPending,
                              severity: item.recoveryStatus == 'REFUNDED' ? AppSeverity.success : AppSeverity.warning,
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Wrap(
                          spacing: 16,
                          runSpacing: 4,
                          children: [
                            Text('${l10n.depositsRecoveryDepositAmtLabel} ${item.depositAmount.toStringAsFixed(2)} ${l10n.egpCurrency}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.charcoal)),
                            if (item.containerNumber != null)
                              InkWell(
                                onTap: () => CopyHelper.copy(ctx, item.containerNumber!),
                                child: Text('${l10n.depositsRecoveryContainerLabel} ${item.containerNumber}', style: const TextStyle(fontSize: 12, color: AppTheme.cobalt)),
                              ),
                            if (item.eirNumber != null)
                              Text('${l10n.depositsRecoveryEirLabel} ${item.eirNumber}', style: const TextStyle(fontSize: 12, color: AppTheme.emerald))
                            else
                              Text('${l10n.depositsRecoveryEirLabel} ${l10n.depositsRecoveryEirNotRecorded}', style: const TextStyle(fontSize: 12, color: AppTheme.crimson)),
                            if (item.eirReturnDate != null)
                              Text('${l10n.depositsRecoveryReturnDateLabel} ${item.eirReturnDate}', style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary)),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 12),
                  if (item.eirNumber == null)
                    AppButton(
                      label: l10n.depositsRecoveryLinkEirBtn,
                      icon: Icons.receipt_long_rounded,
                      variant: AppButtonVariant.secondary,
                      onPressed: () => _showLinkEirDialog(ctx, ref, item),
                    )
                  else if (item.recoveryStatus != 'REFUNDED')
                    AppButton(
                      label: l10n.depositsRecoverySettleRefundBtn,
                      icon: Icons.payments_rounded,
                      variant: AppButtonVariant.primary,
                      onPressed: () => _showSettleDialog(ctx, ref, item),
                    ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
