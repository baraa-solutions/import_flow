import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../../core/widgets/standard_form_action_bar.dart';
import '../logistics_exceptions_provider.dart';

class ExceptionLoggerDialog extends ConsumerStatefulWidget {
  const ExceptionLoggerDialog({super.key});

  @override
  ConsumerState<ExceptionLoggerDialog> createState() => _ExceptionLoggerDialogState();
}

class _ExceptionLoggerDialogState extends ConsumerState<ExceptionLoggerDialog> {
  final _formKey = GlobalKey<FormState>();

  String _exceptionType = 'VESSEL_ROLLOVER';
  String _severity = 'HIGH';
  final _titleArController = TextEditingController();
  final _descController = TextEditingController();
  final _delayDaysController = TextEditingController(text: '7');
  final _acidNumberController = TextEditingController();
  DateTime? _acidOriginalExpiry;
  DateTime? _acidAdjustedExpiry;
  bool _delayKpiSuspended = true;
  late final TextEditingController _suspensionReasonController;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    _suspensionReasonController = TextEditingController();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_suspensionReasonController.text.isEmpty) {
      _suspensionReasonController.text = context.l10n.logisticsExceptionsDefaultSuspensionReason;
    }
  }

  @override
  void dispose() {
    _titleArController.dispose();
    _descController.dispose();
    _delayDaysController.dispose();
    _acidNumberController.dispose();
    _suspensionReasonController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _isSaving = true);

    try {
      final delayDays = int.tryParse(_delayDaysController.text.trim()) ?? 0;
      final payload = {
        'exception_type': _exceptionType,
        'severity': _severity,
        'title_ar': _titleArController.text.trim(),
        'title_en': _titleArController.text.trim(),
        'description': _descController.text.trim().isEmpty ? null : _descController.text.trim(),
        'delay_impact_days': delayDays,
        'acid_number': _acidNumberController.text.trim().isEmpty ? null : _acidNumberController.text.trim(),
        'acid_original_expiry': _acidOriginalExpiry?.toIso8601String().substring(0, 10),
        'acid_adjusted_expiry': _acidAdjustedExpiry?.toIso8601String().substring(0, 10),
        'delay_kpi_suspended': _delayKpiSuspended,
        'suspension_reason': _delayKpiSuspended ? _suspensionReasonController.text.trim() : null,
      };

      await ref.read(logisticsExceptionsActionsProvider).createException(payload);
      if (mounted) {
        Navigator.of(context).pop();
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, context.l10n.logisticsExceptionsSaveSuccess, severity: AppSeverity.success),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, context.l10n.logisticsExceptionsSaveError(e), severity: AppSeverity.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    final typeOptions = [
      SearchableDropdownItem(value: 'VESSEL_ROLLOVER', label: l10n.logisticsExceptionsTypeVesselRollover),
      SearchableDropdownItem(value: 'BLANK_SAILING', label: l10n.logisticsExceptionsTypeBlankSailing),
      SearchableDropdownItem(value: 'PORT_CONGESTION', label: l10n.logisticsExceptionsTypePortCongestion),
      SearchableDropdownItem(value: 'VALUATION_DISPUTE', label: l10n.logisticsExceptionsTypeValuationDispute),
      SearchableDropdownItem(value: 'CUSTOMS_HOLD', label: l10n.logisticsExceptionsTypeCustomsHold),
      SearchableDropdownItem(value: 'DEMURRAGE_RISK', label: l10n.logisticsExceptionsTypeDemurrageRisk),
      SearchableDropdownItem(value: 'OTHER', label: l10n.logisticsExceptionsTypeOther),
    ];

    final severityOptions = [
      SearchableDropdownItem(value: 'LOW', label: l10n.logisticsExceptionsSeverityLow),
      SearchableDropdownItem(value: 'MEDIUM', label: l10n.logisticsExceptionsSeverityMedium),
      SearchableDropdownItem(value: 'HIGH', label: l10n.logisticsExceptionsSeverityHigh),
      SearchableDropdownItem(value: 'CRITICAL', label: l10n.logisticsExceptionsSeverityCritical),
    ];

    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppTheme.radiusLg)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 680, maxHeight: 720),
        child: SelectionArea(
          child: Padding(
            padding: const EdgeInsets.all(24.0),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: AppTheme.crimson.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: const Icon(Icons.warning_amber_rounded, color: AppTheme.crimson, size: 24),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              l10n.logisticsExceptionsLogDialogTitle,
                              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              l10n.logisticsExceptionsLogDialogSubtitle,
                              style: const TextStyle(fontSize: 12, color: AppTheme.textSecondary),
                            ),
                          ],
                        ),
                      ),
                      IconButton(
                        onPressed: () => Navigator.of(context).pop(),
                        icon: const Icon(Icons.close),
                      ),
                    ],
                  ),
                  const Divider(height: 24),
                  Expanded(
                    child: SingleChildScrollView(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: SearchableDropdownField<String>(
                                  labelText: l10n.logisticsExceptionsTypeLabel,
                                  value: _exceptionType,
                                  items: typeOptions,
                                  onChanged: (v) => setState(() => _exceptionType = v ?? 'OTHER'),
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: SearchableDropdownField<String>(
                                  labelText: l10n.logisticsExceptionsSeverityLabel,
                                  value: _severity,
                                  items: severityOptions,
                                  onChanged: (v) => setState(() => _severity = v ?? 'MEDIUM'),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 16),
                          TextFormField(
                            controller: _titleArController,
                            decoration: InputDecoration(
                              labelText: l10n.logisticsExceptionsTitleFieldLabel,
                              hintText: l10n.logisticsExceptionsTitleFieldHint,
                            ),
                            validator: (v) => (v == null || v.trim().isEmpty) ? l10n.logisticsExceptionsTitleRequired : null,
                          ),
                          const SizedBox(height: 16),
                          Row(
                            children: [
                              Expanded(
                                child: TextFormField(
                                  controller: _delayDaysController,
                                  keyboardType: TextInputType.number,
                                  decoration: InputDecoration(
                                    labelText: l10n.logisticsExceptionsExpectedDelayDays,
                                    suffixText: l10n.logisticsExceptionsDaysSuffix,
                                  ),
                                  validator: (v) => (v == null || int.tryParse(v.trim()) == null) ? l10n.logisticsExceptionsEnterValidInteger : null,
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: TextFormField(
                                  controller: _acidNumberController,
                                  decoration: InputDecoration(
                                    labelText: l10n.logisticsExceptionsAcidFieldLabel,
                                    hintText: l10n.logisticsExceptionsAcidFieldHint,
                                  ),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 16),
                          Row(
                            children: [
                              Expanded(
                                child: AppDatePickerField(
                                  label: l10n.logisticsExceptionsOriginalExpiry,
                                  value: _acidOriginalExpiry,
                                  onChanged: (d) => setState(() => _acidOriginalExpiry = d),
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: AppDatePickerField(
                                  label: l10n.logisticsExceptionsAdjustedExpiry,
                                  value: _acidAdjustedExpiry,
                                  onChanged: (d) => setState(() => _acidAdjustedExpiry = d),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 16),
                          Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: AppTheme.orange.withValues(alpha: 0.08),
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: AppTheme.orange.withValues(alpha: 0.3)),
                            ),
                            child: Column(
                              children: [
                                SwitchListTile(
                                  contentPadding: EdgeInsets.zero,
                                  title: Text(l10n.logisticsExceptionsSuspendKpiSwitchTitle),
                                  subtitle: Text(l10n.logisticsExceptionsSuspendKpiSwitchSub),
                                  value: _delayKpiSuspended,
                                  activeThumbColor: AppTheme.orange,
                                  onChanged: (v) => setState(() => _delayKpiSuspended = v),
                                ),
                                if (_delayKpiSuspended) ...[
                                  const SizedBox(height: 8),
                                  TextFormField(
                                    controller: _suspensionReasonController,
                                    maxLines: 2,
                                    decoration: InputDecoration(
                                      labelText: l10n.logisticsExceptionsSuspensionReasonLabel,
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                          const SizedBox(height: 16),
                          TextFormField(
                            controller: _descController,
                            maxLines: 3,
                            decoration: InputDecoration(
                              labelText: l10n.logisticsExceptionsAdditionalDetailsLabel,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  StandardFormActionBar(
                    isSaving: _isSaving,
                    submitLabel: l10n.logisticsExceptionsSubmitLogBtn,
                    closeLabel: l10n.cancel,
                    onSubmit: _submit,
                    onClose: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
