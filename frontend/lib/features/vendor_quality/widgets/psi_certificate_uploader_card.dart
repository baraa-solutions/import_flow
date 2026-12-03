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
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../vendor_quality_provider.dart';

class PsiCertificateUploaderCard extends ConsumerWidget {
  final VendorQualityModel assessment;

  const PsiCertificateUploaderCard({super.key, required this.assessment});

  void _showUploadDialog(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final certNoController = TextEditingController(text: assessment.psiCertificateNumber ?? '');
    final filePathController = TextEditingController(text: assessment.inspectionCertificateFile ?? '');
    final defectsController = TextEditingController(text: assessment.defectsCount.toString());
    final critDefectsController = TextEditingController(text: assessment.criticalDefectsCount.toString());
    DateTime? inspectionDate = assessment.inspectionDate != null ? DateTime.tryParse(assessment.inspectionDate!) : DateTime.now();
    String psiResult = assessment.psiResult == 'PENDING' ? 'PASSED' : assessment.psiResult;
    final notesController = TextEditingController(text: assessment.inspectorNotes ?? '');

    final resultOptions = [
      SearchableDropdownItem(value: 'PASSED', label: l10n.psiResultPassed),
      SearchableDropdownItem(value: 'PASSED_WITH_CONDITIONS', label: l10n.psiResultPassedWithConditions),
      SearchableDropdownItem(value: 'FAILED', label: l10n.psiResultFailed),
      SearchableDropdownItem(value: 'WAIVED', label: l10n.psiResultWaived),
    ];

    final screenSize = MediaQuery.sizeOf(context);
    showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: math.min(540.0, screenSize.width * 0.9),
              maxHeight: screenSize.height * 0.85,
            ),
            child: SelectionArea(
              child: Padding(
                padding: const EdgeInsetsDirectional.all(20.0),
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        l10n.psiUploadDialogTitle,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(16),
                          fontWeight: FontWeight.bold,
                          color: AppTheme.textPrimaryOf(ctx),
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        l10n.psiUploadDialogSubtitle(assessment.vendorName, assessment.inspectionAgency),
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          color: AppTheme.textSecondaryOf(ctx),
                        ),
                      ),
                      const Divider(height: 20),
                      CustomTextField(
                        controller: certNoController,
                        label: l10n.psiCertNoLabel,
                        isRequired: true,
                        textDirection: TextDirection.ltr,
                      ),
                      const SizedBox(height: 12),
                      AppDatePickerField(
                        label: l10n.psiInspectionDateLabel,
                        value: inspectionDate,
                        onChanged: (d) => setDialogState(() => inspectionDate = d),
                      ),
                      const SizedBox(height: 12),
                      SearchableDropdownField<String>(
                        labelText: l10n.psiResultLabel,
                        value: psiResult,
                        items: resultOptions,
                        onChanged: (v) => setDialogState(() => psiResult = v ?? 'PASSED'),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: CustomTextField(
                              controller: defectsController,
                              label: l10n.psiTotalDefectsLabel,
                              keyboardType: TextInputType.number,
                              textDirection: TextDirection.ltr,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: CustomTextField(
                              controller: critDefectsController,
                              label: l10n.psiCriticalDefectsLabel,
                              keyboardType: TextInputType.number,
                              textDirection: TextDirection.ltr,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      CustomTextField(
                        controller: filePathController,
                        label: l10n.psiFilePathLabel,
                        textDirection: TextDirection.ltr,
                      ),
                      const SizedBox(height: 12),
                      CustomTextField(
                        controller: notesController,
                        label: l10n.psiInspectorNotesLabel,
                        maxLines: 2,
                      ),
                      const SizedBox(height: 20),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          AppButton(
                            label: l10n.vendorAssessmentCancelBtn,
                            variant: AppButtonVariant.ghost,
                            onPressed: () => Navigator.of(ctx).pop(),
                          ),
                          const SizedBox(width: 8),
                          AppButton(
                            label: l10n.psiSaveAndCertifyBtn,
                            variant: AppButtonVariant.primary,
                            onPressed: () async {
                              final defs = int.tryParse(defectsController.text.trim()) ?? 0;
                              final crit = int.tryParse(critDefectsController.text.trim()) ?? 0;
                              if (inspectionDate == null || certNoController.text.trim().isEmpty) return;

                              await ref.read(vendorQualityActionsProvider).uploadPsi(
                                assessment.id,
                                {
                                  'psi_certificate_number': certNoController.text.trim(),
                                  'inspection_date': inspectionDate!.toIso8601String().substring(0, 10),
                                  'psi_result': psiResult,
                                  'inspection_certificate_file': filePathController.text.trim(),
                                  'defects_count': defs,
                                  'critical_defects_count': crit,
                                  'inspector_notes': notesController.text.trim(),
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

    final isPassed = assessment.psiResult == 'PASSED';
    final isFailed = assessment.psiResult == 'FAILED';

    return SelectionArea(
      child: Container(
        margin: EdgeInsetsDirectional.only(bottom: density.byDensity(12.0, 8.0, 6.0)),
        padding: density.cardPadding,
        decoration: BoxDecoration(
          color: AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.border),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsetsDirectional.all(10),
              decoration: BoxDecoration(
                color: isPassed
                    ? AppTheme.emerald.withValues(alpha: 0.1)
                    : isFailed
                        ? AppTheme.crimson.withValues(alpha: 0.1)
                        : AppTheme.cobalt.withValues(alpha: 0.1),
                shape: BoxShape.circle,
              ),
              child: Icon(
                isPassed
                    ? Icons.verified_user_rounded
                    : isFailed
                        ? Icons.gpp_bad_rounded
                        : Icons.fact_check_rounded,
                color: isPassed
                    ? AppTheme.emerald
                    : isFailed
                        ? AppTheme.crimson
                        : AppTheme.cobalt,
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
                                assessment.vendorName,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: DisplayDensityMode.clampFontSize(14),
                                  color: AppTheme.textPrimaryOf(context),
                                ),
                              ),
                            ),
                            const SizedBox(width: 8),
                            InkWell(
                              onTap: () => CopyHelper.copy(context, assessment.assessmentCode),
                              child: Text(
                                assessment.assessmentCode,
                                style: TextStyle(
                                  color: AppTheme.cobalt,
                                  fontSize: DisplayDensityMode.clampFontSize(12),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      AppStatusBadge(
                        label: isPassed
                            ? l10n.psiBadgePassed
                            : isFailed
                                ? l10n.psiBadgeFailed
                                : assessment.psiResult == 'PASSED_WITH_CONDITIONS'
                                    ? l10n.psiBadgeConditional
                                    : l10n.psiBadgePending,
                        severity: isPassed
                            ? AppSeverity.success
                            : isFailed
                                ? AppSeverity.danger
                                : AppSeverity.warning,
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 16,
                    runSpacing: 4,
                    children: [
                      Text(
                        l10n.psiAgencyLabel(assessment.inspectionAgency),
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          color: AppTheme.textSecondaryOf(context),
                        ),
                      ),
                      if (assessment.psiCertificateNumber != null)
                        InkWell(
                          onTap: () => CopyHelper.copy(context, assessment.psiCertificateNumber!),
                          child: Text(
                            l10n.psiCertNoBadge(assessment.psiCertificateNumber!),
                            style: TextStyle(
                              fontSize: DisplayDensityMode.clampFontSize(12),
                              color: AppTheme.charcoal,
                            ),
                          ),
                        ),
                      if (assessment.inspectionDate != null)
                        Text(
                          l10n.psiInspectionDateBadge(assessment.inspectionDate!),
                          style: TextStyle(
                            fontSize: DisplayDensityMode.clampFontSize(12),
                            color: AppTheme.textSecondaryOf(context),
                          ),
                        ),
                      Text(
                        l10n.psiTotalDefectsBadge(assessment.defectsCount),
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          color: assessment.defectsCount > 0 ? AppTheme.orange : AppTheme.emerald,
                        ),
                      ),
                      if (assessment.criticalDefectsCount > 0)
                        Text(
                          l10n.psiCriticalDefectsBadge(assessment.criticalDefectsCount),
                          style: TextStyle(
                            fontSize: DisplayDensityMode.clampFontSize(12),
                            fontWeight: FontWeight.bold,
                            color: AppTheme.crimson,
                          ),
                        ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 12),
            AppButton(
              label: assessment.psiCertificateNumber == null
                  ? l10n.vendorQualityRegisterCertBtn
                  : l10n.vendorQualityUpdateInspectionBtn,
              icon: Icons.upload_file_rounded,
              variant: AppButtonVariant.secondary,
              onPressed: () => _showUploadDialog(context, ref),
            ),
          ],
        ),
      ),
    );
  }
}
