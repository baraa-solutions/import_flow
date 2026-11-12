import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/custom_text_field.dart';

/// Temporal validity section for customs tariff records.
/// Exposes effective_from, effective_to, and decree_reference fields
/// with interactive date selection and a live validity status badge.
class TariffValiditySection extends StatelessWidget {
  final TextEditingController effectiveFromCtrl;
  final TextEditingController effectiveToCtrl;
  final TextEditingController decreeRefCtrl;

  const TariffValiditySection({
    super.key,
    required this.effectiveFromCtrl,
    required this.effectiveToCtrl,
    required this.decreeRefCtrl,
  });

  Future<void> _selectDate(BuildContext context, TextEditingController ctrl, {required bool isStart}) async {
    final now = DateTime.now();
    DateTime initial = now;
    if (ctrl.text.isNotEmpty) {
      final parsed = DateTime.tryParse(ctrl.text.trim());
      if (parsed != null) initial = parsed;
    }

    final picked = await showDatePicker(
      context: context,
      initialDate: initial,
      firstDate: DateTime(2000),
      lastDate: DateTime(2050),
      builder: (context, child) {
        return Theme(
          data: Theme.of(context).copyWith(
            colorScheme: ColorScheme.light(
              primary: AppTheme.cobalt,
              onPrimary: Colors.white,
              surface: Colors.white,
              onSurface: AppTheme.textPrimaryOf(context),
            ),
          ),
          child: child ?? const SizedBox.shrink(),
        );
      },
    );

    if (picked != null) {
      final y = picked.year.toString().padLeft(4, '0');
      final m = picked.month.toString().padLeft(2, '0');
      final d = picked.day.toString().padLeft(2, '0');
      ctrl.text = '$y-$m-$d';
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    // Determine current status
    final toText = effectiveToCtrl.text.trim();
    bool isExpired = false;
    if (toText.isNotEmpty) {
      final toDate = DateTime.tryParse(toText);
      if (toDate != null) {
        final today = DateTime.now();
        final zeroToday = DateTime(today.year, today.month, today.day);
        isExpired = toDate.isBefore(zeroToday);
      }
    }

    return Container(
      margin: const EdgeInsetsDirectional.only(top: 10, bottom: 8),
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isExpired
              ? AppTheme.crimson.withValues(alpha: 0.3)
              : AppTheme.borderOf(context),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  Icon(
                    Icons.history_toggle_off_rounded,
                    size: 18,
                    color: isExpired ? AppTheme.crimson : AppTheme.cobalt,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    isArabic ? 'فترة سريان التعريفة والمرجعية' : 'Tariff Validity & Decree',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                  ),
                ],
              ),
              // Status Badge
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: isExpired
                      ? AppTheme.crimson.withValues(alpha: 0.12)
                      : AppTheme.emerald.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: isExpired
                        ? AppTheme.crimson.withValues(alpha: 0.4)
                        : AppTheme.emerald.withValues(alpha: 0.4),
                  ),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: isExpired ? AppTheme.crimson : AppTheme.emerald,
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      isExpired
                          ? (isArabic ? 'منتهية الصلاحية' : 'Expired')
                          : (isArabic ? 'سارية حالياً' : 'Currently Active'),
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.bold,
                        color: isExpired ? AppTheme.crimson : AppTheme.emerald,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: CustomTextField(
                  controller: effectiveFromCtrl,
                  label: isArabic ? 'تاريخ بداية السريان' : 'Effective From',
                  hint: 'YYYY-MM-DD',
                  textDirection: TextDirection.ltr,
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.calendar_today_rounded, size: 18, color: AppTheme.cobalt),
                    onPressed: () => _selectDate(context, effectiveFromCtrl, isStart: true),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: CustomTextField(
                  controller: effectiveToCtrl,
                  label: isArabic ? 'تاريخ انتهاء السريان (اختياري)' : 'Effective To (Optional)',
                  hint: isArabic ? 'فارغ = ساري حتى الآن' : 'Empty = Indefinite',
                  textDirection: TextDirection.ltr,
                  suffixIcon: IconButton(
                    icon: const Icon(Icons.event_busy_rounded, size: 18, color: AppTheme.cobalt),
                    onPressed: () => _selectDate(context, effectiveToCtrl, isStart: false),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          CustomTextField(
            controller: decreeRefCtrl,
            label: isArabic ? 'رقم وتاريخ القرار الوزاري المرجعي' : 'Decree Reference & Gazette Number',
            hint: isArabic
                ? 'مثال: قرار وزير المالية رقم 218 لسنة 2022'
                : 'e.g. Ministerial Decree No. 218 of 2022',
            icon: Icons.gavel_rounded,
          ),
        ],
      ),
    );
  }
}
