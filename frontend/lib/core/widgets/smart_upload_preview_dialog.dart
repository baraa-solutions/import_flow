import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/customs_tariff/widgets/duty_calculator_dialog.dart';
import '../localization/app_localizations.dart';
import '../theme/app_theme.dart';
import 'buttons/app_button.dart';
import 'copyable_data_helper.dart';
import 'smart_upload_field_helpers.dart';
import 'smart_upload_field_modals.dart';
import 'smart_upload_models.dart';
import 'smart_upload_preview_banners.dart';
import 'smart_upload_preview_rows.dart';

/// Shows extracted fields to the user for review before applying to the form.
class SmartUploadPreviewDialog extends ConsumerStatefulWidget {
  final SmartUploadResult result;
  final ValueChanged<SmartUploadResult> onConfirm;
  final VoidCallback onCancel;

  const SmartUploadPreviewDialog({
    super.key,
    required this.result,
    required this.onConfirm,
    required this.onCancel,
  });

  @override
  ConsumerState<SmartUploadPreviewDialog> createState() =>
      _SmartUploadPreviewDialogState();
}

class _SmartUploadPreviewDialogState
    extends ConsumerState<SmartUploadPreviewDialog> {
  late Map<String, dynamic> _currentFields;

  @override
  void initState() {
    super.initState();
    _currentFields = Map<String, dynamic>.from(widget.result.extractedFields);
  }

  bool get _canSendToCustomsCalc =>
      _currentFields['items'] != null ||
      _currentFields['line_items'] != null ||
      _currentFields['packing_items'] != null ||
      _currentFields['packing_list_items'] != null ||
      _currentFields['lines'] != null ||
      _currentFields['hs_code'] != null;

  void _openCustomsDutyCalculator() {
    final rawItems = _currentFields['items'] ??
        _currentFields['line_items'] ??
        _currentFields['packing_items'] ??
        _currentFields['packing_list_items'] ??
        _currentFields['lines'];

    final extractedLines = <Map<String, dynamic>>[];
    if (rawItems is List) {
      for (final item in rawItems) {
        if (item is Map<String, dynamic>) {
          extractedLines.add(item);
        } else if (item is Map) {
          extractedLines.add(Map<String, dynamic>.from(item));
        }
      }
    }

    final rawCurrency = _currentFields['currency']?.toString().trim();
    final currency =
        (rawCurrency != null && rawCurrency.isNotEmpty) ? rawCurrency : null;
    final freight =
        double.tryParse(_currentFields['freight_amount']?.toString() ?? '');
    final hsCode = _currentFields['hs_code']?.toString();

    showDutyCalculatorDialog(
      context,
      ref,
      initialHsCode: hsCode,
      initialCurrency: currency,
      initialFreightAmount: (freight != null && freight > 0) ? freight : null,
      initialExtractedLines: extractedLines.isNotEmpty ? extractedLines : null,
    );
  }

  Future<void> _handleAddCustomField() async {
    final entry = await showAddCustomFieldModal(context);
    if (entry == null || !mounted) return;
    setState(() {
      _currentFields[entry.key] = entry.value;
    });
  }

  Future<void> _handleEditField(String key, dynamic value) async {
    final label = formatSmartUploadFieldName(context, key);
    final updated = await showEditFieldModal(
      context,
      fieldLabel: label,
      initialValue: value,
    );
    if (updated == null || !mounted) return;
    setState(() {
      _currentFields[key] = updated;
    });
  }

  void _copyAllExtractedData() {
    final payload = buildSmartUploadCopyText(context, widget.result, _currentFields);
    CopyHelper.copy(
      context,
      payload,
      customMessage: context.l10n.smartUploadCopyAllSuccess,
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final l = context.l10n;
    final result = widget.result;

    final (statusSeverity, statusIcon, statusLabel) =
        switch (result.extractionStatus) {
      'SUCCESS' => (
          AppSeverity.success,
          Icons.check_circle_rounded,
          l.fullExtraction,
        ),
      'PARTIAL' => (
          AppSeverity.warning,
          Icons.warning_amber_rounded,
          l.partialExtraction,
        ),
      _ => (
          AppSeverity.danger,
          Icons.error_rounded,
          l.extractionFailedStatus,
        ),
    };
    final statusColor = AppTheme.severityForegroundOf(context, statusSeverity);
    final statusBg = AppTheme.severityBackgroundOf(context, statusSeverity);

    final nonNullFields = _currentFields.entries
        .where((e) =>
            e.value != null &&
            e.value.toString().trim().isNotEmpty &&
            e.value.toString() != '[]' &&
            !internalMetaKeys.contains(e.key))
        .toList();

    return Dialog(
      backgroundColor: AppTheme.surfaceOf(context),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppTheme.radiusXl),
      ),
      child: SelectionArea(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 680, maxHeight: 600),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // ─ Header ─────────────────────────────────────────────────────
              Container(
                decoration: BoxDecoration(
                  color: statusBg,
                  borderRadius: const BorderRadiusDirectional.only(
                    topStart: Radius.circular(AppTheme.radiusXl),
                    topEnd: Radius.circular(AppTheme.radiusXl),
                  ),
                ),
                padding: const EdgeInsetsDirectional.symmetric(
                  horizontal: 20,
                  vertical: 14,
                ),
                child: Row(
                  children: [
                    Icon(statusIcon, color: statusColor, size: 24),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${l.extractionResultHeader} — $statusLabel',
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.bold,
                              color: statusColor,
                            ),
                          ),
                          Text(
                            '${result.filename} · ${l.extractionConfidenceLabel}: ${result.confidencePercent}%',
                            style: theme.textTheme.bodySmall?.copyWith(
                              color: AppTheme.textSecondaryOf(context),
                            ),
                          ),
                        ],
                      ),
                    ),
                    SizedBox(
                      width: 80,
                      child: Column(
                        children: [
                          Text(
                            '${result.confidencePercent}%',
                            style: TextStyle(
                              fontWeight: FontWeight.bold,
                              color: statusColor,
                            ),
                          ),
                          const SizedBox(height: 4),
                          LinearProgressIndicator(
                            value: result.confidenceScore,
                            color: statusColor,
                            backgroundColor: statusColor.withValues(alpha: 0.2),
                            minHeight: 6,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    IconButton(
                      icon: Icon(
                        Icons.copy_all_rounded,
                        size: 20,
                        color: AppTheme.cobaltTextOf(context),
                      ),
                      tooltip: l.smartUploadCopyAllTooltip,
                      onPressed: _copyAllExtractedData,
                    ),
                  ],
                ),
              ),

              // ─ Fields List ────────────────────────────────────────────────
              Flexible(
                child: SingleChildScrollView(
                  padding: const EdgeInsetsDirectional.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              '${l.extractedFieldsTitle} (${nonNullFields.length})',
                              style: theme.textTheme.labelMedium?.copyWith(
                                color: AppTheme.textPrimaryOf(context),
                                fontWeight: FontWeight.bold,
                              ),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          const SizedBox(width: 8),
                          AppButton(
                            label: l.addManualFieldBtn,
                            variant: AppButtonVariant.success,
                            size: AppButtonSize.small,
                            icon: Icons.add_rounded,
                            onPressed: _handleAddCustomField,
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      if (result.hasExtractionWarnings) ...[
                        SmartUploadWarningsBanner(result: result),
                        const SizedBox(height: 10),
                      ],
                      if (result.supplierVerified != null ||
                          result.importerVerified != null) ...[
                        const SizedBox(height: 6),
                        SmartUploadEntityVerificationPanel(
                          result: result,
                          currentFields: _currentFields,
                        ),
                        const SizedBox(height: 8),
                      ],
                      if (nonNullFields.isNotEmpty)
                        ...nonNullFields.map(
                          (e) => SmartUploadFieldRow(
                            fieldKey: e.key,
                            label: formatSmartUploadFieldName(context, e.key),
                            value: formatSmartUploadValue(context, e.value),
                            isCustom: !standardExtractedFieldKeys.contains(e.key),
                            canCopyOrEdit: isSmartUploadScalarValue(e.value),
                            onEdit: () => _handleEditField(e.key, e.value),
                            onRemove: () {
                              setState(() {
                                _currentFields.remove(e.key);
                              });
                            },
                          ),
                        )
                      else
                        Center(
                          child: Padding(
                            padding: const EdgeInsetsDirectional.all(20),
                            child: Text(
                              l.smartUploadNoDataExtracted,
                              textAlign: TextAlign.center,
                              style: theme.textTheme.bodyMedium?.copyWith(
                                color: AppTheme.crimsonTextOf(context),
                              ),
                            ),
                          ),
                        ),
                      if (_currentFields['hs_code_compliance_warning'] != null) ...[
                        const SizedBox(height: 12),
                        SmartUploadHsCodeWarningBanner(
                          warningMessage: _currentFields['hs_code_compliance_warning'].toString(),
                        ),
                      ],
                      if (result.missingFields.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        SmartUploadMissingFieldsBanner(
                          missingFields: result.missingFields,
                        ),
                      ],
                      if (result.extractionNotes != null) ...[
                        const SizedBox(height: 8),
                        Text(
                          result.extractionNotes!,
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: AppTheme.textMutedOf(context),
                            fontStyle: FontStyle.italic,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),

              // ─ Actions Footer ─────────────────────────────────────────────
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsetsDirectional.symmetric(
                  horizontal: 20,
                  vertical: 12,
                ),
                child: Row(
                  children: [
                    if (_canSendToCustomsCalc)
                      AppButton(
                        label: l.smartUploadSendToCustomsCalc,
                        variant: AppButtonVariant.outline,
                        size: AppButtonSize.small,
                        icon: Icons.calculate_outlined,
                        onPressed: _openCustomsDutyCalculator,
                      ),
                    const Spacer(),
                    AppButton(
                      label: l.cancel,
                      variant: AppButtonVariant.ghost,
                      onPressed: widget.onCancel,
                    ),
                    const SizedBox(width: 12),
                    AppButton(
                      label: result.hasExtractionWarnings
                          ? l.smartUploadApplyForReview
                          : l.smartUploadApplyToForm,
                      variant: result.hasExtractionWarnings
                          ? AppButtonVariant.warning
                          : AppButtonVariant.primary,
                      icon: result.hasExtractionWarnings
                          ? Icons.warning_amber_rounded
                          : Icons.check_rounded,
                      onPressed: nonNullFields.isEmpty
                          ? null
                          : () => widget.onConfirm(
                                result.copyWith(extractedFields: _currentFields),
                              ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
