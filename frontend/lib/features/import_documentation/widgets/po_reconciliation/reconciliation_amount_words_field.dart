import 'package:flutter/material.dart';
import 'package:frontend/core/theme/app_theme.dart';

/// ReconciliationAmountWordsField
/// UI field displaying and editing the extracted Commercial Invoice Amount in Words
class ReconciliationAmountWordsField extends StatefulWidget {
  final String? initialAmountInWords;
  final double numericTotal;
  final String currency;
  final ValueChanged<String?>? onChanged;
  final bool readOnly;

  const ReconciliationAmountWordsField({
    super.key,
    this.initialAmountInWords,
    required this.numericTotal,
    this.currency = 'USD',
    this.onChanged,
    this.readOnly = false,
  });

  @override
  State<ReconciliationAmountWordsField> createState() =>
      _ReconciliationAmountWordsFieldState();
}

class _ReconciliationAmountWordsFieldState
    extends State<ReconciliationAmountWordsField> {
  late TextEditingController _controller;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialAmountInWords ?? '');
  }

  @override
  void didUpdateWidget(covariant ReconciliationAmountWordsField oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialAmountInWords != widget.initialAmountInWords &&
        _controller.text != (widget.initialAmountInWords ?? '')) {
      _controller.text = widget.initialAmountInWords ?? '';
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
                  Icons.format_quote_rounded,
                  size: 18,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 8),
                Text(
                  isAr ? 'المبلغ بالحروف — الفاتورة التجارية' : 'Amount in Words — Commercial Invoice',
                  style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                ),
                const Spacer(),
                Text(
                  '${widget.currency} ${widget.numericTotal}',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textPrimaryOf(context).withAlpha(160),
                  ),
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
                hintText: isAr
                    ? 'مثال: SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY'
                    : 'e.g. SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY',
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
