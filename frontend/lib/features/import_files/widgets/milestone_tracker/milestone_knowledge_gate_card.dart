import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';

/// Operational Knowledge Gate Alert Card for Shipment Milestone Tracker
class MilestoneKnowledgeGateCard extends StatelessWidget {
  final bool isAcknowledged;
  final bool isAlertCollapsed;
  final VoidCallback onToggleCollapsed;
  final VoidCallback onAcknowledge;
  final bool isArabic;
  final bool isDark;

  const MilestoneKnowledgeGateCard({
    super.key,
    required this.isAcknowledged,
    required this.isAlertCollapsed,
    required this.onToggleCollapsed,
    required this.onAcknowledge,
    required this.isArabic,
    required this.isDark,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: isAcknowledged
            ? (isDark ? AppTheme.darkElevatedSurface : AppTheme.emeraldLight)
            : (isDark ? const Color(0xFF261805) : AppTheme.warningBackground),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: isAcknowledged ? AppTheme.emerald : AppTheme.orange,
          width: 1.2,
        ),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                isAcknowledged ? Icons.verified_rounded : Icons.warning_amber_rounded,
                color: isAcknowledged ? AppTheme.emerald : AppTheme.orange,
                size: 18,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    Text(
                      isArabic
                          ? 'بوابة المعرفة والإنذار التشغيلي'
                          : 'Operational Knowledge Gate',
                      style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.bold,
                        color: isAcknowledged
                            ? (isDark ? AppTheme.wcagEmerald : AppTheme.emerald)
                            : (isDark ? AppTheme.wcagOrange : AppTheme.warningForeground),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: (isAcknowledged ? AppTheme.emerald : AppTheme.orange).withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(4),
                      ),
                      child: Text(
                        isArabic
                            ? 'مرتبط بمرحلة 4 (حجز الشحنة) ومرحلة 7 (التخليص)'
                            : 'Linked to Phase 4 (Booking) & Phase 7 (Clearance)',
                        style: TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.bold,
                          color: isAcknowledged ? AppTheme.emerald : AppTheme.orange,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              InkWell(
                onTap: onToggleCollapsed,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  child: Icon(
                    isAlertCollapsed ? Icons.expand_more_rounded : Icons.expand_less_rounded,
                    size: 18,
                    color: isDark ? AppTheme.darkTextMuted : AppTheme.textMuted,
                  ),
                ),
              ),
            ],
          ),
          if (!isAlertCollapsed) ...[
            const SizedBox(height: 8),
            Text(
              isArabic
                  ? 'تنبيه صنف الأكوستيك: ميناء الوصول يجب أن يكون الإسكندرية حصراً لتوفر معامل الفحص النوعية المتخصصة. يلزم إرفاق أصل شهادة المنشأ المعتمدة قبل الشحن لتفادي التعليق الجمركي أو غرامات الأرضيات.'
                  : 'Acoustic Goods Alert: Port of arrival must be Alexandria only due to specialised testing laboratories. A certified original Certificate of Origin must be attached prior to sailing to prevent customs hold or demurrage penalties.',
              style: TextStyle(
                fontSize: 11.5,
                height: 1.45,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
              ),
            ),
            const SizedBox(height: 8),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                if (!isAcknowledged)
                  AppButton(
                    label: isArabic ? 'إقرار واطلاع قبل المتابعة' : 'Acknowledge Gate',
                    icon: Icons.check_circle_outline_rounded,
                    size: AppButtonSize.small,
                    variant: AppButtonVariant.warning,
                    onPressed: onAcknowledge,
                  )
                else
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppTheme.emerald.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: AppTheme.emerald.withValues(alpha: 0.4)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.check_circle_rounded, size: 13, color: AppTheme.emerald),
                        const SizedBox(width: 5),
                        Text(
                          isArabic
                              ? 'تم الإقرار والالتزام باشتراطات ميناء الإسكندرية وشهادة المنشأ'
                              : 'Alexandria port & COO requirements acknowledged',
                          style: const TextStyle(
                            fontSize: 10.5,
                            fontWeight: FontWeight.bold,
                            color: AppTheme.emerald,
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
