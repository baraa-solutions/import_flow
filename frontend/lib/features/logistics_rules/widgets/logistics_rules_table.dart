import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/logistics_rule.dart';
import 'logistics_rule_form_dialog.dart';
import 'logistics_rule_verify_dialog.dart';

/// Data table component for rendering operational logistics rules.
/// Pure presentation widget supporting parallel UI composition.
class LogisticsRulesTable extends ConsumerWidget {
  final List<LogisticsRule> rules;

  const LogisticsRulesTable({super.key, required this.rules});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final primaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    return Padding(
      padding: density.contentPadding,
      child: Card(
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: const BorderSide(color: AppTheme.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.vertical,
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: ConstrainedBox(
                constraints: BoxConstraints(minWidth: constraints.maxWidth),
                child: DataTable(
                  headingRowColor:
                      WidgetStateProperty.all(AppTheme.sorourSurfaceTint),
                  headingRowHeight: density.tableHeadingHeight,
                  dataRowMinHeight: density.tableRowHeight,
                  dataRowMaxHeight: density.tableRowHeight + 12,
                  columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                  horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                  headingTextStyle: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: headerFontSize,
                    color: AppTheme.charcoal,
                  ),
                  columns: const [
                    DataColumn(label: Text('القاعدة التشغيلية')),
                    DataColumn(label: Text('الوحدة')),
                    DataColumn(label: Text('القيمة الاحترازية')),
                    DataColumn(label: Text('القيمة الموثقة')),
                    DataColumn(label: Text('مستوى الإلزام / الحماية')),
                    DataColumn(label: Text('المرجع اللائحي')),
                    DataColumn(label: Text('الإجراءات')),
                  ],
                  rows: rules
                      .map((r) => _buildDataRow(
                            context,
                            r,
                            primaryFontSize: primaryFontSize,
                            secondaryFontSize: secondaryFontSize,
                          ))
                      .toList(),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  DataRow _buildDataRow(
    BuildContext context,
    LogisticsRule r, {
    required double primaryFontSize,
    required double secondaryFontSize,
  }) {
    Color verifiedColor;
    String verifiedText;

    if (r.verifiedValue == null || r.verifiedValue!.isEmpty) {
      verifiedColor = AppTheme.crimson;
      verifiedText = 'غير محدد (NULL)';
    } else if (r.verificationStatus == 'VERIFIED') {
      verifiedColor = AppTheme.emerald;
      verifiedText = r.verifiedValue!;
    } else {
      verifiedColor = AppTheme.orange;
      verifiedText = '${r.verifiedValue!} (غير معتمد)';
    }

    return DataRow(
      cells: [
        DataCell(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                r.ruleNameAr,
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: primaryFontSize),
              ),
              Text(
                '${r.ruleKey} (v${r.versionId})',
                style: TextStyle(
                    fontSize: secondaryFontSize, color: AppTheme.textSecondary),
              ),
            ],
          ),
        ),
        DataCell(Text(r.valueUnit, style: TextStyle(fontSize: secondaryFontSize))),
        DataCell(
          Text(
            r.conservativeDefault ?? '—',
            style: TextStyle(color: AppTheme.textSecondary, fontSize: secondaryFontSize),
          ),
        ),
        DataCell(
          Text(
            verifiedText,
            style: TextStyle(
              color: verifiedColor,
              fontWeight: FontWeight.bold,
              fontSize: secondaryFontSize,
            ),
          ),
        ),
        DataCell(
          r.safetyGuardTriggered
              ? Tooltip(
                  message: r.guardReason ?? 'حارس الأمان خفض الإلزام إلى تنبيه',
                  child: Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppTheme.warningBackground,
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(color: AppTheme.warningForeground),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.warning_amber_rounded,
                            size: 14, color: AppTheme.warningForeground),
                        const SizedBox(width: 4),
                        Text(
                          'تحذير (حارس أمان)',
                          style: TextStyle(
                            fontSize: secondaryFontSize,
                            fontWeight: FontWeight.bold,
                            color: AppTheme.warningForeground,
                          ),
                        ),
                      ],
                    ),
                  ),
                )
              : Chip(
                  label: Text(
                    r.enforcementLevel,
                    style: TextStyle(fontSize: secondaryFontSize),
                  ),
                  backgroundColor: r.enforcementLevel == 'BLOCKING'
                      ? AppTheme.dangerBackground
                      : AppTheme.cloudWhite,
                ),
        ),
        DataCell(
          SizedBox(
            width: 180,
            child: Text(
              r.sourceRef ?? '—',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: secondaryFontSize),
            ),
          ),
        ),
        DataCell(
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                tooltip: 'توثيق واعتماد رسمي',
                icon: const Icon(Icons.verified_outlined,
                    color: AppTheme.emerald, size: 20),
                onPressed: () {
                  showDialog(
                    context: context,
                    builder: (_) => LogisticsRuleVerifyDialog(rule: r),
                  );
                },
              ),
              IconButton(
                tooltip: 'تعديل وإنشاء نسخة',
                icon: const Icon(Icons.edit_outlined,
                    color: AppTheme.cobalt, size: 20),
                onPressed: () {
                  showDialog(
                    context: context,
                    builder: (_) => LogisticsRuleFormDialog(rule: r),
                  );
                },
              ),
            ],
          ),
        ),
      ],
    );
  }
}
