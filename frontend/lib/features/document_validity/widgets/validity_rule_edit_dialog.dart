import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/document_validity_models.dart';
import '../providers/document_validity_provider.dart';

class ValidityRuleEditDialog extends ConsumerStatefulWidget {
  final DocumentValidityRuleModel? existing;

  const ValidityRuleEditDialog({super.key, this.existing});

  static Future<bool?> show(
    BuildContext context, {
    DocumentValidityRuleModel? existing,
  }) {
    return showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => ValidityRuleEditDialog(existing: existing),
    );
  }

  @override
  ConsumerState<ValidityRuleEditDialog> createState() =>
      _ValidityRuleEditDialogState();
}

class _ValidityRuleEditDialogState
    extends ConsumerState<ValidityRuleEditDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _codeCtrl;
  late final TextEditingController _docTypeCtrl;
  late final TextEditingController _nameArCtrl;
  late final TextEditingController _nameEnCtrl;
  late final TextEditingController _daysCtrl;
  late final TextEditingController _monthsCtrl;
  late final TextEditingController _basisEventCtrl;
  late final TextEditingController _warningDaysCtrl;
  late final TextEditingController _sourceCtrl;
  late final TextEditingController _notesCtrl;

  DateTime? _effectiveDate;
  String _verificationStatus = 'TEMPORARY';
  bool _isActive = true;
  bool _isSaving = false;

  bool get _isEditing => widget.existing != null;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _codeCtrl = TextEditingController(text: e?.ruleCode ?? '');
    _docTypeCtrl = TextEditingController(text: e?.documentType ?? '');
    _nameArCtrl = TextEditingController(text: e?.ruleNameAr ?? '');
    _nameEnCtrl = TextEditingController(text: e?.ruleNameEn ?? '');
    _daysCtrl = TextEditingController(text: e?.validityDays?.toString() ?? '');
    _monthsCtrl =
        TextEditingController(text: e?.validityMonths?.toString() ?? '');
    _basisEventCtrl = TextEditingController(text: e?.basisEvent ?? '');
    _warningDaysCtrl =
        TextEditingController(text: e?.warningDaysBefore?.toString() ?? '');
    _sourceCtrl = TextEditingController(text: e?.sourceReference ?? '');
    _notesCtrl = TextEditingController(text: e?.notes ?? '');
    _effectiveDate = e?.parsedEffectiveDate;
    _verificationStatus = e?.verificationStatus ?? 'TEMPORARY';
    _isActive = e?.isActive ?? true;
  }

  @override
  void dispose() {
    _codeCtrl.dispose();
    _docTypeCtrl.dispose();
    _nameArCtrl.dispose();
    _nameEnCtrl.dispose();
    _daysCtrl.dispose();
    _monthsCtrl.dispose();
    _basisEventCtrl.dispose();
    _warningDaysCtrl.dispose();
    _sourceCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  int? _parseNullableInt(String text) {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return null;
    return int.tryParse(trimmed);
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _isSaving = true);

    final payload = <String, dynamic>{
      'rule_code': _codeCtrl.text.trim(),
      'document_type': _docTypeCtrl.text.trim(),
      'rule_name_ar': _nameArCtrl.text.trim(),
      'rule_name_en': _nameEnCtrl.text.trim(),
      'validity_days': _parseNullableInt(_daysCtrl.text),
      'validity_months': _parseNullableInt(_monthsCtrl.text),
      'basis_event': _basisEventCtrl.text.trim().isEmpty
          ? null
          : _basisEventCtrl.text.trim(),
      'warning_days_before': _parseNullableInt(_warningDaysCtrl.text),
      'source_reference':
          _sourceCtrl.text.trim().isEmpty ? null : _sourceCtrl.text.trim(),
      'effective_date': _effectiveDate != null
          ? AppDatePickerField.format(_effectiveDate!)
          : null,
      'verification_status': _verificationStatus,
      'notes': _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
      'is_active': _isActive,
    };

    try {
      final notifier = ref.read(documentValidityRulesProvider.notifier);
      if (_isEditing) {
        await notifier.updateRule(widget.existing!.ruleId, payload);
      } else {
        await notifier.createRule(payload);
      }
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(context.l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = ref.watch(localeProvider).languageCode == 'ar';
    final l10n = context.l10n;

    return AppDialogLayout(
      title: _isEditing
          ? (isArabic ? 'تعديل قاعدة صلاحية' : 'Edit Validity Rule')
          : (isArabic ? 'إضافة قاعدة صلاحية' : 'Add Validity Rule'),
      subtitle: widget.existing?.ruleCode,
      icon: Icons.rule_folder_outlined,
      maxWidth: 720,
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.outline,
          size: AppButtonSize.small,
          onPressed: _isSaving ? null : () => Navigator.of(context).pop(false),
        ),
        const SizedBox(width: 8),
        AppButton(
          label: l10n.save,
          variant: AppButtonVariant.primary,
          size: AppButtonSize.small,
          icon: Icons.save_outlined,
          isLoading: _isSaving,
          onPressed: _isSaving ? null : _save,
        ),
      ],
      child: Form(
        key: _formKey,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: _codeCtrl,
                      label: isArabic ? 'كود القاعدة' : 'Rule Code',
                      isRequired: true,
                      enabled: !_isEditing,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: _docTypeCtrl,
                      label: isArabic ? 'نوع المستند' : 'Document Type',
                      isRequired: true,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: _nameArCtrl,
                      label: isArabic ? 'الاسم بالعربية' : 'Arabic Name',
                      isRequired: true,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: _nameEnCtrl,
                      label: isArabic ? 'الاسم بالإنجليزية' : 'English Name',
                      isRequired: true,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: _monthsCtrl,
                      label: isArabic ? 'المدة بالأشهر' : 'Validity Months',
                      keyboardType: TextInputType.number,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: _daysCtrl,
                      label: isArabic ? 'المدة بالأيام' : 'Validity Days',
                      keyboardType: TextInputType.number,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: CustomTextField(
                      controller: _warningDaysCtrl,
                      label: isArabic ? 'التنبيه قبل (أيام)' : 'Warning Days',
                      keyboardType: TextInputType.number,
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: CustomTextField(
                      controller: _basisEventCtrl,
                      label: isArabic ? 'حدث بداية الحساب' : 'Basis Event',
                      textDirection: TextDirection.ltr,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: AppDatePickerField(
                      label: isArabic ? 'تاريخ السريان' : 'Effective Date',
                      value: _effectiveDate,
                      onChanged: (d) => setState(() => _effectiveDate = d),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: SearchableDropdownField<String>(
                      value: _verificationStatus,
                      labelText: isArabic ? 'حالة الاعتماد' : 'Rule Status',
                      items: const [
                        SearchableDropdownItem(
                          value: 'TEMPORARY',
                          label: 'TEMPORARY',
                        ),
                        SearchableDropdownItem(
                          value: 'CONFIRMED',
                          label: 'CONFIRMED',
                        ),
                      ],
                      onChanged: (v) {
                        if (v != null) {
                          setState(() => _verificationStatus = v);
                        }
                      },
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: SwitchListTile(
                      contentPadding: EdgeInsetsDirectional.zero,
                      title: Text(
                        isArabic ? 'نشط' : 'Active',
                        style: const TextStyle(fontSize: 13),
                      ),
                      value: _isActive,
                      onChanged: (v) => setState(() => _isActive = v),
                    ),
                  ),
                ],
              ),
              if (_verificationStatus == 'CONFIRMED') ...[
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsetsDirectional.all(10),
                  decoration: BoxDecoration(
                    color: AppTheme.severityBackgroundOf(
                      context,
                      AppSeverity.warning,
                    ),
                    borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                    border: Border.all(
                      color: AppTheme.severityForegroundOf(
                        context,
                        AppSeverity.warning,
                      ),
                    ),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.lock_outline,
                        size: 16,
                        color: AppTheme.severityForegroundOf(
                          context,
                          AppSeverity.warning,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          isArabic
                              ? 'تحويل القاعدة إلى مؤكدة يتطلب موافقة المالك والمرجع الرسمي.'
                              : 'Confirming a rule requires owner approval and official source.',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppTheme.severityForegroundOf(
                              context,
                              AppSeverity.warning,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 12),
              CustomTextField(
                controller: _sourceCtrl,
                label: isArabic ? 'المرجع / المصدر' : 'Source Reference',
              ),
              const SizedBox(height: 12),
              CustomTextField(
                controller: _notesCtrl,
                label: isArabic ? 'ملاحظات' : 'Notes',
                maxLines: 2,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
