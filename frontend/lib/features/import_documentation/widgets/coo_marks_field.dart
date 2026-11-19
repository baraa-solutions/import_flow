import 'package:flutter/material.dart';
import 'package:frontend/core/theme/app_theme.dart';

/// CooMarksField
/// UI component for viewing and editing Certificate of Origin Box 6 Shipping Marks
class CooMarksField extends StatefulWidget {
  final String? initialMarks;
  final ValueChanged<String?>? onChanged;
  final bool readOnly;

  const CooMarksField({
    super.key,
    this.initialMarks,
    this.onChanged,
    this.readOnly = false,
  });

  @override
  State<CooMarksField> createState() => _CooMarksFieldState();
}

class _CooMarksFieldState extends State<CooMarksField> {
  late TextEditingController _controller;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialMarks ?? 'N/M');
  }

  @override
  void didUpdateWidget(covariant CooMarksField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialMarks != widget.initialMarks &&
        _controller.text != (widget.initialMarks ?? '')) {
      _controller.text = widget.initialMarks ?? '';
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';

    return SelectionArea(
      child: Container(
        margin: const EdgeInsetsDirectional.only(top: 8, bottom: 8),
        padding: const EdgeInsetsDirectional.all(12),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: AppTheme.charcoal.withAlpha(40),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                const Icon(
                  Icons.local_shipping_outlined,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Text(
                  isAr
                      ? 'علامات وأرقام الشحن — خانة 6'
                      : 'Marks & Numbers — Box 6',
                  style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                ),
              ],
            ),
            const SizedBox(height: 8),
            TextFormField(
              controller: _controller,
              readOnly: widget.readOnly,
              textDirection: TextDirection.ltr,
              decoration: InputDecoration(
                isDense: true,
                hintText: isAr ? 'مثال: N/M أو علامات الشحن الفعلية' : 'e.g. N/M or real shipping marks',
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(6),
                  borderSide: BorderSide(color: AppTheme.borderOf(context)),
                ),
              ),
              onChanged: (val) {
                widget.onChanged?.call(val.trim().isEmpty ? null : val.trim());
              },
            ),
          ],
        ),
      ),
    );
  }
}
