import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';
import 'split_pane_models.dart';

/// 📊 Urgent Actions Table (Right panel in Zone 4)
///
/// Displays a high-density, actionable queue of shipments requiring immediate attention,
/// sorted by urgency / impending demurrage penalties / ACID expiration.
class UrgentActionsTable extends StatelessWidget {
  final List<UrgentActionItem> items;
  final String? selectedFileNumber;
  final ValueChanged<UrgentActionItem> onSelectShipment;
  final ValueChanged<UrgentActionItem>? onExecuteAction;

  const UrgentActionsTable({
    super.key,
    required this.items,
    this.selectedFileNumber,
    required this.onSelectShipment,
    this.onExecuteAction,
  });

  @override
  Widget build(BuildContext context) {
    final border = AppTheme.borderOf(context);
    final headerBg = AppTheme.surfaceAltOf(context);
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';

    return SelectionArea(
      child: Container(
        decoration: AppTheme.cardDecorationOf(context),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Top Section Header
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(16, 14, 16, 12),
              child: Row(
                children: [
                  Text(
                    isArabic ? 'الإجراءات المطلوبة الآن' : 'Urgent Actions Required',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                  ),
                  const Spacer(),
                  Flexible(
                    child: Text(
                      isArabic
                          ? 'مرتبة حسب الأقرب لغرامة أو انتهاء صلاحية • الفلتر: الكل'
                          : 'Sorted by Penalty Risk & Expiry • Filter: All',
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 12,
                        color: AppTheme.textSecondaryOf(context),
                      ),
                    ),
                  ),
                ],
              ),
            ),

            // Horizontal Scrollable Table Wrapper
            LayoutBuilder(
              builder: (context, constraints) {
                final tableWidth = (constraints.maxWidth.isFinite && constraints.maxWidth > 650)
                    ? constraints.maxWidth
                    : 650.0;
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: SizedBox(
                    width: tableWidth,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // Column Headers Row
                        Container(
                          height: 38,
                          decoration: BoxDecoration(
                            color: headerBg,
                            border: Border(
                              top: BorderSide(color: border),
                              bottom: BorderSide(color: border),
                            ),
                          ),
                          child: Row(
                            children: [
                              _buildHeaderCell(isArabic ? 'الملف' : 'File / B/L', flex: 20),
                              _buildHeaderCell(isArabic ? 'المورد' : 'Supplier', flex: 16),
                              _buildHeaderCell(isArabic ? 'المرحلة والخطوة' : 'Phase & Step', flex: 22),
                              _buildHeaderCell(isArabic ? 'العداد الحرج' : 'Critical Countdown', flex: 22),
                              _buildHeaderCell(isArabic ? 'الإجراء المطلوب' : 'Action Required', flex: 20),
                            ],
                          ),
                        ),

                        // Table Body Rows
                        ...items.map((item) {
                          final isSelected = item.fileNumber == selectedFileNumber;
                          return _buildTableRow(context, item, isSelected);
                        }),
                      ],
                    ),
                  ),
                );
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderCell(String label, {required int flex}) {
    return Expanded(
      flex: flex,
      child: Padding(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 12),
        child: Text(
          label,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            color: AppTheme.textSecondary,
          ),
        ),
      ),
    );
  }

  Widget _buildTableRow(
    BuildContext context,
    UrgentActionItem item,
    bool isSelected,
  ) {
    final border = AppTheme.borderOf(context);
    final isDark = AppTheme.isDark(context);

    // Selected state background tint using canonical AppTheme tokens
    final bgColor = isSelected
        ? (isDark ? AppTheme.cobalt.withValues(alpha: 0.16) : AppTheme.cobaltLight)
        : (isDark ? AppTheme.darkCardBackground : AppTheme.surface);

    return InkWell(
      onTap: () => onSelectShipment(item),
      hoverColor: AppTheme.cobaltLight,
      child: Container(
        height: 54,
        decoration: BoxDecoration(
          color: bgColor,
          border: Border(bottom: BorderSide(color: border)),
        ),
        child: Row(
          children: [
            // Active selection vertical indicator bar
            Container(
              width: 3.5,
              height: double.infinity,
              color: isSelected ? AppTheme.cobalt : AppTheme.surfaceAltOf(context),
            ),

            // 1. File Number with BiDi protection
            Expanded(
              flex: 20,
              child: Padding(
                padding: const EdgeInsetsDirectional.only(start: 8.5, end: 12),
                child: LtrText(
                  '\u200E${item.fileNumber}\u200E',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
            ),

            // 2. Vendor Name
            Expanded(
              flex: 16,
              child: Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 12),
                child: Text(
                  item.vendorName,
                  style: TextStyle(
                    fontSize: 13,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ),

            // 3. Phase • Step
            Expanded(
              flex: 22,
              child: Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 12),
                child: Text(
                  item.phaseStep,
                  style: TextStyle(
                    fontSize: 12.5,
                    color: AppTheme.textSecondaryOf(context),
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ),

            // 4. Critical Counter Badge / Text
            Expanded(
              flex: 22,
              child: Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 12),
                child: _buildCounterText(context, item),
              ),
            ),

            // 5. Action Required Button
            Expanded(
              flex: 20,
              child: Padding(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 10),
                child: AppButton(
                  label: item.actionRequired,
                  variant: item.actionVariant,
                  size: AppButtonSize.small,
                  fit: true,
                  onPressed: () {
                    onSelectShipment(item);
                    onExecuteAction?.call(item);
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCounterText(BuildContext context, UrgentActionItem item) {
    Color counterColor;
    if (item.isOverdue) {
      counterColor = AppTheme.crimson;
    } else if (item.criticalCounter.contains('باقي') ||
        item.criticalCounter.contains('SLA') ||
        item.criticalCounter.contains('ETA')) {
      counterColor = AppTheme.wcagOrange;
    } else if (item.criticalCounter.contains('ينتهي')) {
      counterColor = AppTheme.crimson;
    } else {
      counterColor = AppTheme.textPrimaryOf(context);
    }

    return Text(
      '\u200E${item.criticalCounter}\u200E',
      style: TextStyle(
        fontSize: 12.5,
        fontWeight: FontWeight.bold,
        color: counterColor,
      ),
    );
  }
}
