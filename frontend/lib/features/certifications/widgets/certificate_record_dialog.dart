import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/unified_certificate_model.dart';
import '../providers/certificates_center_provider.dart';

/// Lazy modal dialog for registering or renewing/updating a [CertificateRecord].
class CertificateRecordDialog extends ConsumerStatefulWidget {
  final UnifiedCertificateItemModel? existing;

  const CertificateRecordDialog({super.key, this.existing});

  static Future<bool?> show(
    BuildContext context, {
    UnifiedCertificateItemModel? existing,
  }) {
    return showDialog<bool>(
      context: context,
      builder: (_) => CertificateRecordDialog(existing: existing),
    );
  }

  @override
  ConsumerState<CertificateRecordDialog> createState() =>
      _CertificateRecordDialogState();
}

class _CertificateRecordDialogState
    extends ConsumerState<CertificateRecordDialog> {
  final _formKey = GlobalKey<FormState>();
  late String _certType;
  late String _holderType;
  late TextEditingController _numberCtrl;
  late TextEditingController _titleCtrl;
  late TextEditingController _issuingBodyCtrl;
  late TextEditingController _notesCtrl;
  DateTime? _issueDate;
  DateTime? _expiryDate;
  bool _isSaving = false;

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _certType = e?.certificateType ?? 'ILAC';
    _holderType = e?.holderType ?? 'COMPANY';
    _numberCtrl = TextEditingController(text: e?.certificateNumber ?? '');
    _titleCtrl = TextEditingController(text: e?.title ?? '');
    _issuingBodyCtrl = TextEditingController(text: e?.issuingBody ?? '');
    _notesCtrl = TextEditingController(text: e?.notes ?? '');
    _issueDate = e?.parsedIssueDate;
    _expiryDate = e?.parsedExpiryDate;
  }

  @override
  void dispose() {
    _numberCtrl.dispose();
    _titleCtrl.dispose();
    _issuingBodyCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final l10n = context.l10n;
    setState(() => _isSaving = true);
    try {
      final payload = <String, dynamic>{
        'certificate_type': _certType,
        'certificate_number': _numberCtrl.text.trim(),
        'title': _titleCtrl.text.trim().isNotEmpty ? _titleCtrl.text.trim() : null,
        'issuing_body': _issuingBodyCtrl.text.trim().isNotEmpty
            ? _issuingBodyCtrl.text.trim()
            : null,
        'holder_type': _holderType,
        'issue_date': _issueDate != null ? AppDatePickerField.format(_issueDate!) : null,
        'expiry_date': _expiryDate != null ? AppDatePickerField.format(_expiryDate!) : null,
        'notes': _notesCtrl.text.trim().isNotEmpty ? _notesCtrl.text.trim() : null,
      };

      final notifier = ref.read(certificatesCenterProvider.notifier);
      if (widget.existing?.recordId != null) {
        await notifier.updateRecord(widget.existing!.recordId!, payload);
      } else {
        await notifier.createRecord(payload);
      }
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          ApiErrorText.of(l10n, e),
          severity: AppSeverity.danger,
        );
      }
    } finally {
      if (mounted) setState(() => _isSaving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final isEdit = widget.existing?.recordId != null;

    const certTypes = [
      SearchableDropdownItem(value: 'ILAC', label: 'ILAC'),
      SearchableDropdownItem(value: 'COO', label: 'COO'),
      SearchableDropdownItem(value: 'EUR1', label: 'EUR.1'),
      SearchableDropdownItem(value: 'ISO', label: 'ISO 9001'),
      SearchableDropdownItem(value: 'GOEIC_DECREE_43', label: 'GOEIC Decree 43'),
      SearchableDropdownItem(value: 'WHITE_LIST', label: 'White List 770'),
      SearchableDropdownItem(value: 'WIPO', label: 'WIPO'),
      SearchableDropdownItem(value: 'EUIPO', label: 'EUIPO'),
      SearchableDropdownItem(value: 'GLOBAL_BRAND', label: 'Global Brand'),
    ];

    const holderTypes = [
      SearchableDropdownItem(value: 'COMPANY', label: 'COMPANY'),
      SearchableDropdownItem(value: 'SUPPLIER', label: 'SUPPLIER'),
      SearchableDropdownItem(value: 'SHIPMENT', label: 'SHIPMENT'),
    ];

    return AppDialogLayout(
      title: isEdit ? l10n.certsDialogEditTitle : l10n.certsDialogAddTitle,
      icon: Icons.verified_outlined,
      iconColor: AppTheme.cobalt,
      maxWidth: 560,
      actions: [
        AppButton(
          label: l10n.cancel,
          variant: AppButtonVariant.ghost,
          onPressed: _isSaving ? null : () => Navigator.of(context).pop(false),
        ),
        AppButton(
          label: l10n.save,
          variant: AppButtonVariant.primary,
          isLoading: _isSaving,
          onPressed: _isSaving ? null : _submit,
        ),
      ],
      child: SelectionArea(
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: SearchableDropdownField<String>(
                        value: _certType,
                        labelText: l10n.certsColType,
                        items: certTypes,
                        isRequired: true,
                        onChanged: (v) {
                          if (v != null) setState(() => _certType = v);
                        },
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: SearchableDropdownField<String>(
                        value: _holderType,
                        labelText: l10n.certsHolderTypeLabel,
                        items: holderTypes,
                        isRequired: true,
                        onChanged: (v) {
                          if (v != null) setState(() => _holderType = v);
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                CustomTextField(
                  controller: _numberCtrl,
                  label: l10n.certsColNumber,
                  isRequired: true,
                ),
                const SizedBox(height: 12),
                CustomTextField(
                  controller: _titleCtrl,
                  label: l10n.certsColTitle,
                ),
                const SizedBox(height: 12),
                CustomTextField(
                  controller: _issuingBodyCtrl,
                  label: l10n.certsColIssuingBody,
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: AppDatePickerField(
                        label: l10n.certsIssueDateLabel,
                        value: _issueDate,
                        onChanged: (d) => setState(() => _issueDate = d),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: AppDatePickerField(
                        label: l10n.certsExpiryDateLabel,
                        value: _expiryDate,
                        onChanged: (d) => setState(() => _expiryDate = d),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                CustomTextField(
                  controller: _notesCtrl,
                  label: l10n.notes,
                  maxLines: 2,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
