import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../logistics_exceptions_provider.dart';

class AcidImpactResolverCard extends ConsumerWidget {
  final LogisticsExceptionModel exception;

  const AcidImpactResolverCard({super.key, required this.exception});

  void _showResolutionDialog(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    DateTime? adjustedDate = exception.acidAdjustedExpiry != null
        ? DateTime.tryParse(exception.acidAdjustedExpiry!)
        : DateTime.now().add(const Duration(days: 30));
    String status = 'EXTENSION_REQUESTED';
    final notesController = TextEditingController();

    final screenSize = MediaQuery.sizeOf(context);
    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(520.0, screenSize.width * 0.9),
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
                      l10n.logisticsExceptionsAcidResolverTitle,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      '${l10n.logisticsExceptionsAcidNumberLabel} ${exception.acidNumber ?? l10n.logisticsExceptionsUnspecified}',
                      style: const TextStyle(fontSize: 13, color: AppTheme.textSecondary),
                    ),
                    const Divider(height: 24),
                    AppDatePickerField(
                      label: l10n.logisticsExceptionsNewAdjustedExpiryLabel,
                      value: adjustedDate,
                      onChanged: (d) => setDialogState(() => adjustedDate = d),
                    ),
                    const SizedBox(height: 16),
                    SearchableDropdownField<String>(
                      labelText: l10n.logisticsExceptionsExtensionStatusLabel,
                      value: status,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsExtensionStatusLabel),
                      items: [
                        SearchableDropdownItem(value: 'EXTENSION_REQUESTED', label: l10n.logisticsExceptionsOptExtensionRequested),
                        SearchableDropdownItem(value: 'SUSPENDED', label: l10n.logisticsExceptionsOptSuspended),
                        SearchableDropdownItem(value: 'RESOLVED', label: l10n.logisticsExceptionsOptResolved),
                      ],
                      onChanged: (v) => setDialogState(() => status = v ?? 'EXTENSION_REQUESTED'),
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: notesController,
                      maxLines: 2,
                      decoration: InputDecoration(labelText: l10n.logisticsExceptionsNafezaNotesLabel),
                    ),
                    const SizedBox(height: 24),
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
                          label: l10n.logisticsExceptionsConfirmValidityBtn,
                          variant: AppButtonVariant.primary,
                          onPressed: () async {
                            if (adjustedDate == null) return;
                            final dateStr = adjustedDate!.toIso8601String().substring(0, 10);
                            await ref.read(logisticsExceptionsActionsProvider).resolveAcid(
                                  exception.id,
                                  dateStr,
                                  status,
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
    final isActionRequired = exception.acidImpactStatus == 'ACTION_REQUIRED';

    return SelectionArea(
      child: Container(
        margin: EdgeInsets.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
        padding: density.cardPadding,
        decoration: BoxDecoration(
          color: isActionRequired ? AppTheme.orange.withValues(alpha: 0.05) : AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(
            color: isActionRequired ? AppTheme.orange.withValues(alpha: 0.4) : AppTheme.border,
          ),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: isActionRequired
                    ? AppTheme.orange.withValues(alpha: 0.15)
                    : AppTheme.cobalt.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: Icon(
                Icons.verified_outlined,
                color: isActionRequired ? AppTheme.orange : AppTheme.cobalt,
                size: 22,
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
                        label: exception.acidImpactStatus == 'ACTION_REQUIRED'
                            ? l10n.logisticsExceptionsBadgeUrgentExtension
                            : exception.acidImpactStatus == 'EXTENSION_REQUESTED'
                                ? l10n.logisticsExceptionsBadgeExtensionUnderway
                                : l10n.logisticsExceptionsBadgeValidityIntact,
                        severity: isActionRequired ? AppSeverity.warning : AppSeverity.success,
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 16,
                    runSpacing: 4,
                    children: [
                      if (exception.acidNumber != null)
                        InkWell(
                          onTap: () => CopyHelper.copy(context, exception.acidNumber!),
                          child: Text(
                            '${l10n.logisticsExceptionsAcidNumberLabel} ${exception.acidNumber}',
                            style: const TextStyle(fontSize: 12, color: AppTheme.charcoal),
                          ),
                        ),
                      Text(
                        '${l10n.logisticsExceptionsOriginalExpiryLabel} ${exception.acidOriginalExpiry ?? l10n.logisticsExceptionsNotRegistered}',
                        style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
                      ),
                      if (exception.acidAdjustedExpiry != null)
                        Text(
                          '${l10n.logisticsExceptionsAdjustedExpiryLabel} ${exception.acidAdjustedExpiry}',
                          style: const TextStyle(fontSize: 12, color: AppTheme.emerald, fontWeight: FontWeight.bold),
                        ),
                      Text(
                        l10n.logisticsExceptionsDeadlineImpact(exception.delayImpactDays),
                        style: const TextStyle(fontSize: 12, color: AppTheme.crimson),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 12),
            AppButton(
              label: l10n.logisticsExceptionsAlignValidityBtn,
              icon: Icons.edit_calendar,
              variant: AppButtonVariant.secondary,
              onPressed: () => _showResolutionDialog(context, ref),
            ),
          ],
        ),
      ),
    );
  }
}
