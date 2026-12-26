import 'package:flutter/material.dart';

import '../localization/app_localizations.dart';
import '../theme/app_theme.dart';
import 'buttons/app_button.dart';
import 'custom_text_field.dart';
import 'searchable_dropdown_field.dart';

/// Opens a modal dialog for manually adding a preset or custom extracted field.
Future<MapEntry<String, String>?> showAddCustomFieldModal(BuildContext context) {
  return showDialog<MapEntry<String, String>>(
    context: context,
    builder: (ctx) => const _AddCustomFieldDialog(),
  );
}

/// Opens a modal dialog for editing an existing extracted field value.
Future<String?> showEditFieldModal(
  BuildContext context, {
  required String fieldLabel,
  required dynamic initialValue,
}) {
  return showDialog<String>(
    context: context,
    builder: (ctx) => _EditFieldDialog(
      fieldLabel: fieldLabel,
      initialValue: initialValue?.toString() ?? '',
    ),
  );
}

class _AddCustomFieldDialog extends StatefulWidget {
  const _AddCustomFieldDialog();

  @override
  State<_AddCustomFieldDialog> createState() => _AddCustomFieldDialogState();
}

class _AddCustomFieldDialogState extends State<_AddCustomFieldDialog> {
  final _formKey = GlobalKey<FormState>();
  final _keyCtrl = TextEditingController();
  final _valCtrl = TextEditingController();
  String _selectedPreset = 'custom';

  @override
  void dispose() {
    _keyCtrl.dispose();
    _valCtrl.dispose();
    super.dispose();
  }

  Map<String, String> _presets(AppLocalizations l) => {
        'hs_code': l.smartUploadPresetHsCode,
        'acid_number': l.smartUploadPresetAcidNumber,
        'bl_number': l.smartUploadPresetBlNumber,
        'container_number': l.smartUploadPresetContainerNumber,
        'loading_port': l.smartUploadPresetLoadingPort,
        'discharge_port': l.smartUploadPresetDischargePort,
        'carrier_name': l.smartUploadPresetCarrierName,
        'lc_number': l.smartUploadPresetLcNumber,
        'payment_terms': l.smartUploadPresetPaymentTerms,
        'notes': l.smartUploadPresetNotes,
        'custom': l.smartUploadPresetCustom,
      };

  void _submit() {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final key = _selectedPreset == 'custom' ? _keyCtrl.text.trim() : _selectedPreset;
    final value = _valCtrl.text.trim();
    if (key.isEmpty || value.isEmpty) return;
    Navigator.of(context).pop(MapEntry(key, value));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final presets = _presets(l);

    return Dialog(
      backgroundColor: AppTheme.surfaceOf(context),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
      ),
      child: SelectionArea(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: Padding(
            padding: const EdgeInsetsDirectional.all(20),
            child: Form(
              key: _formKey,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Icon(
                        Icons.add_box_rounded,
                        color: AppTheme.cobaltTextOf(context),
                        size: 22,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          l.smartUploadAddCustomFieldTitle,
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                fontWeight: FontWeight.bold,
                              ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  Text(
                    l.smartUploadAddCustomFieldSubtitle,
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppTheme.textSecondaryOf(context),
                    ),
                  ),
                  const SizedBox(height: 8),
                  SearchableDropdownField<String>(
                    value: _selectedPreset,
                    labelText: l.smartUploadFieldTypeLabel,
                    items: presets.entries
                        .map((e) => SearchableDropdownItem<String>(
                              value: e.key,
                              label: e.value,
                            ))
                        .toList(),
                    onChanged: (v) {
                      if (v == null) return;
                      setState(() {
                        _selectedPreset = v;
                        if (v != 'custom') {
                          _keyCtrl.text = v;
                        } else {
                          _keyCtrl.clear();
                        }
                      });
                    },
                  ),
                  if (_selectedPreset == 'custom') ...[
                    const SizedBox(height: 12),
                    CustomTextField(
                      controller: _keyCtrl,
                      label: l.smartUploadNewFieldNameLabel,
                      hint: l.smartUploadNewFieldNameHint,
                      isRequired: true,
                    ),
                  ],
                  const SizedBox(height: 12),
                  CustomTextField(
                    controller: _valCtrl,
                    label: l.smartUploadFieldValueLabel,
                    hint: l.smartUploadFieldValueHint,
                    isRequired: true,
                    maxLines: 2,
                  ),
                  const SizedBox(height: 20),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      AppButton(
                        label: l.cancel,
                        variant: AppButtonVariant.ghost,
                        onPressed: () => Navigator.of(context).pop(),
                      ),
                      const SizedBox(width: 10),
                      AppButton(
                        label: l.smartUploadAddToFieldsBtn,
                        variant: AppButtonVariant.success,
                        icon: Icons.check_rounded,
                        onPressed: _submit,
                      ),
                    ],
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

class _EditFieldDialog extends StatefulWidget {
  final String fieldLabel;
  final String initialValue;

  const _EditFieldDialog({
    required this.fieldLabel,
    required this.initialValue,
  });

  @override
  State<_EditFieldDialog> createState() => _EditFieldDialogState();
}

class _EditFieldDialogState extends State<_EditFieldDialog> {
  late final TextEditingController _valCtrl;

  @override
  void initState() {
    super.initState();
    _valCtrl = TextEditingController(text: widget.initialValue);
  }

  @override
  void dispose() {
    _valCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Dialog(
      backgroundColor: AppTheme.surfaceOf(context),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
      ),
      child: SelectionArea(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 440),
          child: Padding(
            padding: const EdgeInsetsDirectional.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.edit_note_rounded,
                      color: AppTheme.cobaltTextOf(context),
                      size: 22,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        l.smartUploadEditValueTitle(widget.fieldLabel),
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.bold,
                            ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                CustomTextField(
                  controller: _valCtrl,
                  label: l.updatedValueLabel,
                  hint: l.enterCorrectValueHint,
                  maxLines: 3,
                ),
                const SizedBox(height: 20),
                Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    AppButton(
                      label: l.cancel,
                      variant: AppButtonVariant.ghost,
                      onPressed: () => Navigator.of(context).pop(),
                    ),
                    const SizedBox(width: 10),
                    AppButton(
                      label: l.saveEditBtn,
                      variant: AppButtonVariant.primary,
                      icon: Icons.save_outlined,
                      onPressed: () => Navigator.of(context).pop(_valCtrl.text.trim()),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
