import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../logistics_exceptions_provider.dart';

class ValuationAppealTracker extends ConsumerWidget {
  final LogisticsExceptionModel exception;

  const ValuationAppealTracker({super.key, required this.exception});

  void _showAppealDialog(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final customsValController = TextEditingController(
      text: exception.valuationOriginalCustomsVal?.toString() ?? '',
    );
    final declaredValController = TextEditingController(
      text: exception.valuationDeclaredVal?.toString() ?? '',
    );
    final disputeAmtController = TextEditingController(
      text: exception.valuationDisputeAmount?.toString() ?? '',
    );
    final groundsController = TextEditingController();
    final strategyController = TextEditingController(
      text: exception.resolutionStrategy ?? '',
    );
    String appealStatus = exception.appealStatus ?? 'PENDING_APPEAL';

    final appealStatusOptions = [
      SearchableDropdownItem(value: 'PENDING_APPEAL', label: l10n.logisticsExceptionsAppealStatusPending),
      SearchableDropdownItem(value: 'COMMITTEE_HEARING', label: l10n.logisticsExceptionsAppealStatusHearing),
      SearchableDropdownItem(value: 'APPEAL_ACCEPTED', label: l10n.logisticsExceptionsAppealStatusAccepted),
      SearchableDropdownItem(value: 'APPEAL_REJECTED', label: l10n.logisticsExceptionsAppealStatusRejected),
    ];

    final screenSize = MediaQuery.sizeOf(context);
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(580.0, screenSize.width * 0.9),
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
                    Text(
                      l10n.logisticsExceptionsAppealDialogTitle,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                    const Divider(height: 20),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: declaredValController,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l10n.logisticsExceptionsDeclaredInvoiceValLabel),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: TextField(
                            controller: customsValController,
                            keyboardType: TextInputType.number,
                            decoration: InputDecoration(labelText: l10n.logisticsExceptionsAssessedCustomsValLabel),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: disputeAmtController,
                      keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsDisputeAmtLabel),
                    ),
                    const SizedBox(height: 12),
                    SearchableDropdownField<String>(
                      labelText: l10n.logisticsExceptionsAppealStageLabel,
                      value: appealStatus,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsAppealStageLabel),
                      items: appealStatusOptions,
                      onChanged: (v) => setDialogState(() => appealStatus = v ?? 'PENDING_APPEAL'),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: groundsController,
                      maxLines: 2,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsLegalGroundsLabel),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: strategyController,
                      maxLines: 2,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsStrategyLabel),
                    ),
                    const SizedBox(height: 20),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        AppButton(
                          label: l10n.cancel,
                          variant: AppButtonVariant.ghost,
                          onPressed: () => Navigator.of(ctx).pop(),
                        ),
                        const SizedBox(width: 8),
                        AppButton(
                          label: l10n.logisticsExceptionsConfirmResolutionBtn,
                          variant: AppButtonVariant.primary,
                          onPressed: () async {
                            final cVal = double.tryParse(customsValController.text.trim()) ?? 0.0;
                            final dVal = double.tryParse(declaredValController.text.trim()) ?? 0.0;
                            final amt = double.tryParse(disputeAmtController.text.trim()) ?? (cVal - dVal);

                            await ref.read(logisticsExceptionsActionsProvider).submitValuationAppeal(
                                  exception.id,
                                  {
                                    'valuation_original_customs_val': cVal,
                                    'valuation_declared_val': dVal,
                                    'valuation_dispute_amount': amt,
                                    'appeal_status': appealStatus,
                                    'appeal_grounds': groundsController.text.trim(),
                                    'resolution_strategy': strategyController.text.trim(),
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
    final disputeAmt = exception.valuationDisputeAmount ?? 0.0;

    return SelectionArea(
      child: Container(
        margin: EdgeInsets.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
        padding: density.cardPadding,
        decoration: BoxDecoration(
          color: AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.border),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: const Icon(Icons.gavel_rounded, color: AppTheme.crimson, size: 22),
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
                                exception.titleAr,
                                overflow: TextOverflow.ellipsis,
                                maxLines: 2,
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),
                            InkWell(
                              onTap: () => CopyHelper.copy(context, exception.exceptionCode),
                              child: Text(
                                exception.exceptionCode,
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
                        label: exception.appealStatus == 'COMMITTEE_HEARING'
                            ? l10n.logisticsExceptionsAppealStatusHearing
                            : exception.appealStatus == 'APPEAL_ACCEPTED'
                                ? l10n.logisticsExceptionsAppealStatusAccepted
                                : l10n.logisticsExceptionsAppealStatusPending,
                        severity: exception.appealStatus == 'APPEAL_ACCEPTED'
                            ? AppSeverity.success
                            : AppSeverity.warning,
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 16,
                    runSpacing: 4,
                    children: [
                      Text(
                        '${l10n.logisticsExceptionsDisputeAmtLabel}: ${disputeAmt.toStringAsFixed(2)} ${l10n.egpCurrency}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.crimson),
                      ),
                      if (exception.valuationDeclaredVal != null)
                        Text(
                          '${l10n.logisticsExceptionsDeclaredInvoiceValLabel}: ${exception.valuationDeclaredVal!.toStringAsFixed(2)}',
                          style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
                        ),
                      if (exception.valuationOriginalCustomsVal != null)
                        Text(
                          '${l10n.logisticsExceptionsAssessedCustomsValLabel}: ${exception.valuationOriginalCustomsVal!.toStringAsFixed(2)}',
                          style: const TextStyle(fontSize: 12, color: AppTheme.charcoal),
                        ),
                    ],
                  ),
                  if (exception.resolutionStrategy != null && exception.resolutionStrategy!.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(
                      '${l10n.logisticsExceptionsStrategyLabel}: ${exception.resolutionStrategy}',
                      style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary, fontStyle: FontStyle.italic),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(width: 12),
            AppButton(
              label: l10n.logisticsExceptionsAppealTrackerBtn,
              icon: Icons.assignment_turned_in,
              variant: AppButtonVariant.secondary,
              onPressed: () => _showAppealDialog(context, ref),
            ),
          ],
        ),
      ),
    );
  }
}
