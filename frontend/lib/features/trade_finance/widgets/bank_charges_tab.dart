import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/trade_finance_model.dart';

class BankChargesTab extends StatelessWidget {
  final List<BankCharge> charges;

  const BankChargesTab({super.key, required this.charges});

  @override
  Widget build(BuildContext context) {
    final hasScope =
        context.getElementForInheritedWidgetOfExactType<UncontrolledProviderScope>() != null;
    if (!hasScope) return _buildContent(context, DisplayDensityMode.comfortable);
    return Consumer(
      builder: (context, ref, _) => _buildContent(context, ref.watch(displayDensityProvider)),
    );
  }

  Widget _buildContent(BuildContext context, DisplayDensityMode density) {
    final totalEgp = charges.fold<double>(0.0, (sum, item) => sum + item.amountEgp);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final cellFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);
    final cellPadding = EdgeInsets.symmetric(
      horizontal: density.byDensity(12.0, 10.0, 8.0),
      vertical: density.byDensity(10.0, 8.0, 6.0),
    );

    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(8.0),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 12,
            runSpacing: 8,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.receipt_long_outlined, color: AppTheme.cobalt, size: 22),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      'بيان العمولات والمصروفات البنكية ومصاريف السويفت',
                      style: TextStyle(
                        fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 3),
                        fontWeight: FontWeight.bold,
                        color: AppTheme.charcoal,
                      ),
                    ),
                  ),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: Colors.amber.shade50,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: Colors.amber.shade300),
                ),
                child: Text(
                  'إجمالي المصروفات: ${totalEgp.toStringAsFixed(2)} جنيه مصري',
                  style: TextStyle(
                    fontSize: cellFontSize,
                    fontWeight: FontWeight.bold,
                    color: Colors.amber.shade900,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          if (charges.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 32.0),
              child: Center(
                child: Text(
                  'لا توجد مصروفات أو عمولات بنكية مسجلة لهذا الاعتماد حتى الآن',
                  style: TextStyle(color: Colors.grey, fontSize: cellFontSize),
                ),
              ),
            )
          else
            LayoutBuilder(
              builder: (context, constraints) => SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: ConstrainedBox(
                  constraints: BoxConstraints(minWidth: constraints.maxWidth),
                  child: DataTable(
                    headingRowHeight: density.tableHeadingHeight,
                    dataRowMinHeight: density.tableRowHeight,
                    dataRowMaxHeight: density.tableRowHeight + 12,
                    columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                    horizontalMargin: density.byDensity(14.0, 10.0, 8.0),
                    headingRowColor: WidgetStateProperty.all(Colors.grey.shade100),
                    border: TableBorder.all(color: Colors.grey.shade200),
                    columns: [
                      DataColumn(label: _TableHeaderCell('نوع المصروف البنكي', headerFontSize)),
                      DataColumn(label: _TableHeaderCell('المبلغ الأصلي', headerFontSize)),
                      DataColumn(label: _TableHeaderCell('المعادل بالجنيه', headerFontSize)),
                      DataColumn(label: _TableHeaderCell('تاريخ الخصم', headerFontSize)),
                      DataColumn(label: _TableHeaderCell('رقم مرجع السويفت', headerFontSize)),
                    ],
                    rows: charges
                        .map(
                          (c) => DataRow(
                            cells: [
                              DataCell(Padding(
                                padding: cellPadding,
                                child: Text(
                                  c.localizedChargeType,
                                  style: TextStyle(
                                      fontWeight: FontWeight.w500, fontSize: cellFontSize),
                                ),
                              )),
                              DataCell(Padding(
                                padding: cellPadding,
                                child: Text(
                                  '${c.amount.toStringAsFixed(2)} ${c.currency}',
                                  style: TextStyle(fontSize: cellFontSize),
                                ),
                              )),
                              DataCell(Padding(
                                padding: cellPadding,
                                child: Text(
                                  '${c.amountEgp.toStringAsFixed(2)} ج.م',
                                  style: TextStyle(
                                      fontWeight: FontWeight.bold, fontSize: cellFontSize),
                                ),
                              )),
                              DataCell(Padding(
                                padding: cellPadding,
                                child: Text(
                                  c.debitDate,
                                  style: TextStyle(fontSize: cellFontSize),
                                ),
                              )),
                              DataCell(Padding(
                                padding: cellPadding,
                                child: c.swiftReference != null && c.swiftReference!.isNotEmpty
                                    ? InkWell(
                                        onTap: () => CopyHelper.copy(
                                          context,
                                          c.swiftReference!,
                                          customMessage: 'تم نسخ مرجع السويفت',
                                        ),
                                        child: Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            const Icon(Icons.copy_outlined,
                                                size: 12, color: AppTheme.cobalt),
                                            const SizedBox(width: 4),
                                            Text(
                                              c.swiftReference!,
                                              style: TextStyle(
                                                  color: AppTheme.cobalt,
                                                  fontSize: secondaryFontSize),
                                            ),
                                          ],
                                        ),
                                      )
                                    : Text('-', style: TextStyle(fontSize: cellFontSize)),
                              )),
                            ],
                          ),
                        )
                        .toList(),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _TableHeaderCell extends StatelessWidget {
  final String text;
  final double fontSize;
  const _TableHeaderCell(this.text, this.fontSize);

  @override
  Widget build(BuildContext context) {
    return Text(
      text,
      style: TextStyle(
        fontWeight: FontWeight.bold,
        fontSize: fontSize,
        color: AppTheme.charcoal,
      ),
    );
  }
}
