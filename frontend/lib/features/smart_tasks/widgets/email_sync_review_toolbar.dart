import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';

/// Top Statistics and Bulk Routing Toolbar for Email Sync Review
class EmailSyncReviewToolbar extends StatelessWidget {
  final int totalFetched;
  final int matchedCount;
  final int itemsCount;
  final int selectedCount;
  final bool allSelected;
  final bool isDark;
  final Color bgCardColor;
  final Color borderColor;
  final Color textColor;
  final Color secTextColor;
  final bool isArabic;
  final List<Map<String, String>> assigneeOptions;
  final ValueChanged<bool?> onToggleSelectAll;
  final ValueChanged<String> onBulkAssign;

  const EmailSyncReviewToolbar({
    super.key,
    required this.totalFetched,
    required this.matchedCount,
    required this.itemsCount,
    required this.selectedCount,
    required this.allSelected,
    required this.isDark,
    required this.bgCardColor,
    required this.borderColor,
    required this.textColor,
    required this.secTextColor,
    required this.isArabic,
    required this.assigneeOptions,
    required this.onToggleSelectAll,
    required this.onBulkAssign,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        // Statistics Banner
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          decoration: BoxDecoration(
            color: bgCardColor,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: borderColor),
          ),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _buildStatPill('إجمالي الإيميلات الممسوحة', '$totalFetched', Icons.mark_email_read_outlined, AppTheme.cobalt),
                const SizedBox(width: 20),
                _buildStatPill('الشحنات المطابقة', '$matchedCount', Icons.inventory_2_outlined, AppTheme.emerald),
                const SizedBox(width: 20),
                _buildStatPill('المهام المقترحة للمراجعة', '$itemsCount', Icons.task_alt_outlined, AppTheme.orange),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Master Bulk Control Toolbar
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          decoration: BoxDecoration(
            color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: borderColor),
          ),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                Checkbox(
                  value: allSelected,
                  tristate: selectedCount > 0 && !allSelected,
                  onChanged: onToggleSelectAll,
                  activeColor: AppTheme.cobalt,
                ),
                Text(
                  'تحديد الكل ($selectedCount من $itemsCount)',
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.bold, color: textColor),
                ),
                const SizedBox(width: 24),
                Text('توجيه سريع لكافة المحددة إلى:', style: TextStyle(fontSize: 11.5, color: secTextColor)),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  height: 32,
                  decoration: BoxDecoration(
                    color: isDark ? AppTheme.darkInputBackground : AppTheme.surface,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: borderColor),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<String>(
                      value: 'Finance Team',
                      icon: const Icon(Icons.arrow_drop_down, size: 18),
                      style: TextStyle(fontSize: 12, color: textColor),
                      dropdownColor: isDark ? AppTheme.darkSurface : AppTheme.surface,
                      items: assigneeOptions.map((opt) {
                        return DropdownMenuItem<String>(
                          value: opt['value'],
                          child: Text(opt['label']!),
                        );
                      }).toList(),
                      onChanged: (val) {
                        if (val != null) onBulkAssign(val);
                      },
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildStatPill(String label, String value, IconData icon, Color color) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 16, color: color),
        const SizedBox(width: 6),
        Text('$label: ', style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
        Text(value, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: color)),
      ],
    );
  }
}
