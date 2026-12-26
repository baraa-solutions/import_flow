import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../import_files/models/import_file_model.dart';

/// Resolves the historical FX lookup date from the selected import file.
/// Prefers [ImportFileModel.customsReleasedAt], then [ImportFileModel.form46Date].
/// Returns `null` when neither date is available (never fabricates `DateTime.now()`).
DateTime? resolveSettlementFxAsOfDate(ImportFileModel? file) {
  if (file == null) return null;
  for (final raw in [file.customsReleasedAt, file.form46Date]) {
    final text = raw?.trim();
    if (text == null || text.isEmpty) continue;
    final parsed = DateTime.tryParse(text);
    if (parsed != null) return DateTime(parsed.year, parsed.month, parsed.day);
  }
  return null;
}

/// Reusable text field wrapper for the settlement dialog using [CustomTextField]
/// with copy-to-clipboard action and optional helper notice underneath.
class SettlementFormTextField extends StatelessWidget {
  final Key? fieldKey;
  final String label;
  final TextEditingController controller;
  final String? Function(String?)? validator;
  final bool numeric;
  final String? helperText;

  const SettlementFormTextField({
    super.key,
    this.fieldKey,
    required this.label,
    required this.controller,
    this.validator,
    this.numeric = false,
    this.helperText,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final field = CustomTextField(
      key: fieldKey,
      controller: controller,
      label: label,
      validator: validator,
      keyboardType: numeric
          ? const TextInputType.numberWithOptions(decimal: true)
          : TextInputType.text,
      textDirection: numeric ? TextDirection.ltr : null,
      suffixIcon: IconButton(
        icon: const Icon(Icons.copy_rounded, size: 16, color: AppTheme.cobalt),
        tooltip: l10n.financialSettlementCopyFieldTooltip,
        onPressed: () => CopyHelper.copy(
          context,
          controller.text,
          customMessage: l10n.financialSettlementCopyFieldTooltip,
        ),
      ),
    );
    if (helperText == null || helperText!.trim().isEmpty) return field;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        field,
        const SizedBox(height: 4),
        Text(
          helperText!,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(
            fontSize: 11,
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
      ],
    );
  }
}

/// Responsive row/column layout helper for settlement dialog fields.
class SettlementFormFieldRow extends StatelessWidget {
  final bool compact;
  final List<Widget> children;
  final List<int>? flex;

  const SettlementFormFieldRow({
    super.key,
    required this.compact,
    required this.children,
    this.flex,
  });

  @override
  Widget build(BuildContext context) {
    if (compact) {
      return Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            if (i > 0) const SizedBox(height: 8),
            children[i],
          ],
        ],
      );
    }
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var i = 0; i < children.length; i++) ...[
          if (i > 0) const SizedBox(width: 8),
          Expanded(flex: flex != null ? flex![i] : 1, child: children[i]),
        ],
      ],
    );
  }
}
