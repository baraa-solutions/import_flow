import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/document_validity_models.dart';
import '../providers/document_validity_provider.dart';

class GaftaMemberEditDialog extends ConsumerStatefulWidget {
  final GaftaMemberCountryModel item;

  const GaftaMemberEditDialog({super.key, required this.item});

  static Future<bool?> show(
    BuildContext context,
    GaftaMemberCountryModel item,
  ) {
    return showDialog<bool>(
      context: context,
      builder: (_) => GaftaMemberEditDialog(item: item),
    );
  }

  @override
  ConsumerState<GaftaMemberEditDialog> createState() =>
      _GaftaMemberEditDialogState();
}

class _GaftaMemberEditDialogState extends ConsumerState<GaftaMemberEditDialog> {
  late String _status;
  late String _ruleStatus;
  DateTime? _effectiveDate;
  late final TextEditingController _sourceCtrl;
  late final TextEditingController _notesCtrl;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    _status = widget.item.applicationStatus;
    _ruleStatus = widget.item.ruleStatus;
    _effectiveDate = widget.item.parsedEffectiveDate;
    _sourceCtrl = TextEditingController(text: widget.item.source ?? '');
    _notesCtrl = TextEditingController(text: widget.item.notes ?? '');
  }

  @override
  void dispose() {
    _sourceCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _isSaving = true);
    try {
      await ref.read(gaftaMembersProvider.notifier).updateMember(
        widget.item.countryCode,
        {
          'application_status': _status,
          'rule_status': _ruleStatus,
          'effective_date': _effectiveDate != null
              ? AppDatePickerField.format(_effectiveDate!)
              : null,
          'source': _sourceCtrl.text.trim().isEmpty
              ? null
              : _sourceCtrl.text.trim(),
          'notes':
              _notesCtrl.text.trim().isEmpty ? null : _notesCtrl.text.trim(),
        },
      );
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
      title: isArabic ? 'تعديل حالة عضو جافتا' : 'Edit GAFTA Member',
      subtitle:
          '${widget.item.countryCode} — ${widget.item.displayName(isArabic)}',
      icon: Icons.public_outlined,
      maxWidth: 560,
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
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SearchableDropdownField<String>(
              value: _status,
              labelText: isArabic ? 'حالة التطبيق' : 'Application Status',
              items: const [
                SearchableDropdownItem(value: 'APPLIED', label: 'APPLIED'),
                SearchableDropdownItem(
                  value: 'SPECIAL_TREATMENT',
                  label: 'SPECIAL_TREATMENT',
                ),
                SearchableDropdownItem(
                  value: 'NOT_APPLIED',
                  label: 'NOT_APPLIED',
                ),
              ],
              onChanged: (v) {
                if (v != null) setState(() => _status = v);
              },
            ),
            const SizedBox(height: 12),
            SearchableDropdownField<String>(
              value: _ruleStatus,
              labelText: isArabic ? 'حالة القاعدة' : 'Rule Status',
              items: const [
                SearchableDropdownItem(value: 'TEMPORARY', label: 'TEMPORARY'),
                SearchableDropdownItem(value: 'CONFIRMED', label: 'CONFIRMED'),
              ],
              onChanged: (v) {
                if (v != null) setState(() => _ruleStatus = v);
              },
            ),
            const SizedBox(height: 12),
            AppDatePickerField(
              label: isArabic ? 'تاريخ السريان' : 'Effective Date',
              value: _effectiveDate,
              onChanged: (d) => setState(() => _effectiveDate = d),
            ),
            const SizedBox(height: 12),
            CustomTextField(
              controller: _sourceCtrl,
              label: isArabic ? 'المصدر' : 'Source',
            ),
            const SizedBox(height: 12),
            CustomTextField(
              controller: _notesCtrl,
              label: isArabic ? 'ملاحظات' : 'Notes',
              maxLines: 2,
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Icon(
                  Icons.lock_outline,
                  size: 15,
                  color: AppTheme.orangeTextOf(context),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    isArabic
                        ? 'تعديل الحالة النهائية يخضع لموافقة المالك.'
                        : 'Final status changes are locked pending owner approval.',
                    style: TextStyle(
                      fontSize: 12,
                      color: AppTheme.orangeTextOf(context),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
