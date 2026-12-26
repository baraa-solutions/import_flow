import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/ltr_text.dart';

/// Column header with icon, column badge, optional status badge, title and subtitle.
class Form46ColumnHeader extends StatelessWidget {
  const Form46ColumnHeader({
    super.key,
    required this.icon,
    required this.iconColor,
    required this.badgeColor,
    required this.badgeText,
    required this.title,
    required this.subtitle,
    this.extraBadge,
  });

  final IconData icon;
  final Color iconColor;
  final Color badgeColor;
  final String badgeText;
  final String title;
  final String subtitle;
  final Widget? extraBadge;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(icon, size: 18, color: iconColor),
            const SizedBox(width: 6),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
              decoration: BoxDecoration(
                color: badgeColor,
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(
                badgeText,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: iconColor,
                ),
              ),
            ),
            if (extraBadge != null) ...[
              const SizedBox(width: 6),
              extraBadge!,
            ],
          ],
        ),
        const SizedBox(height: 4),
        Text(
          title,
          style: const TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: 13.5,
          ),
        ),
        Text(
          subtitle,
          style: TextStyle(
            fontSize: 11,
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
      ],
    );
  }
}

/// Read-only label/value row with copy-to-clipboard action.
class Form46ReadOnlyRow extends StatelessWidget {
  const Form46ReadOnlyRow({
    super.key,
    required this.label,
    required this.value,
  });

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                fontSize: 12,
                color: AppTheme.textMutedOf(context),
              ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
          const SizedBox(width: 8),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              LtrText(
                value,
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w600,
                  color: AppTheme.textPrimaryOf(context),
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
              const SizedBox(width: 4),
              IconButton(
                icon: const Icon(Icons.copy, size: 13),
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(),
                tooltip: context.l10n.customsDeclCopyValueTooltip,
                onPressed: () => CopyHelper.copy(context, value),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Prominent total row with copy-to-clipboard action.
class Form46ReadOnlyTotalRow extends StatelessWidget {
  const Form46ReadOnlyTotalRow({
    super.key,
    required this.label,
    required this.value,
    required this.color,
  });

  final String label;
  final String value;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Expanded(
          child: Text(
            label,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.bold,
            ),
            overflow: TextOverflow.ellipsis,
          ),
        ),
        const SizedBox(width: 8),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            LtrText(
              value,
              style: TextStyle(
                fontSize: 14.5,
                fontWeight: FontWeight.w800,
                color: color,
                fontFeatures: const [FontFeature.tabularFigures()],
              ),
            ),
            const SizedBox(width: 4),
            IconButton(
              icon: const Icon(Icons.copy, size: 14),
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
              tooltip: context.l10n.customsDeclCopyValueTooltip,
              onPressed: () => CopyHelper.copy(context, value),
            ),
          ],
        ),
      ],
    );
  }
}

/// Editable field for Form 46 columns built on [CustomTextField] with copy action.
///
/// Tracks focus so [onChanged] fires only on user edits while focused, avoiding
/// feedback loops when controllers are populated programmatically.
class Form46ColumnInputField extends StatefulWidget {
  const Form46ColumnInputField({
    super.key,
    this.fieldKey,
    required this.label,
    required this.controller,
    this.onChanged,
    this.suffix,
    this.icon,
    this.isNumeric = true,
  });

  final Key? fieldKey;
  final String label;
  final TextEditingController controller;
  final ValueChanged<String>? onChanged;
  final String? suffix;
  final IconData? icon;
  final bool isNumeric;

  @override
  State<Form46ColumnInputField> createState() => _Form46ColumnInputFieldState();
}

class _Form46ColumnInputFieldState extends State<Form46ColumnInputField> {
  bool _hasFocus = false;
  late String _lastText;

  @override
  void initState() {
    super.initState();
    _lastText = widget.controller.text;
    widget.controller.addListener(_handleControllerChanged);
  }

  @override
  void didUpdateWidget(covariant Form46ColumnInputField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller.removeListener(_handleControllerChanged);
      _lastText = widget.controller.text;
      widget.controller.addListener(_handleControllerChanged);
    }
  }

  @override
  void dispose() {
    widget.controller.removeListener(_handleControllerChanged);
    super.dispose();
  }

  void _handleControllerChanged() {
    final current = widget.controller.text;
    if (current == _lastText) return;
    _lastText = current;
    if (_hasFocus && widget.onChanged != null) {
      widget.onChanged!(current);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final displayLabel = (widget.suffix != null && widget.suffix!.trim().isNotEmpty)
        ? '${widget.label} (${widget.suffix})'
        : widget.label;
    return Focus(
      onFocusChange: (focused) => _hasFocus = focused,
      child: CustomTextField(
        key: widget.fieldKey,
        controller: widget.controller,
        label: displayLabel,
        icon: widget.icon,
        keyboardType: widget.isNumeric
            ? const TextInputType.numberWithOptions(decimal: true)
            : TextInputType.text,
        textDirection: widget.isNumeric ? TextDirection.ltr : null,
        suffixIcon: IconButton(
          icon: const Icon(Icons.copy, size: 14),
          tooltip: l.customsDeclCopyValueTooltip,
          padding: EdgeInsets.zero,
          constraints: const BoxConstraints(),
          onPressed: () => CopyHelper.copy(context, widget.controller.text),
        ),
      ),
    );
  }
}
