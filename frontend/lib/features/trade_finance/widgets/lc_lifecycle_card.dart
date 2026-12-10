import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../models/trade_finance_model.dart';

class LcLifecycleCard extends StatelessWidget {
  final FinanceInstrument? instrument;

  const LcLifecycleCard({super.key, required this.instrument});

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
    final primaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize);
    final secondaryFontSize = DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize);

    if (instrument == null) {
      return Container(
        padding: density.contentPadding,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(8.0),
          border: Border.all(color: AppTheme.border),
        ),
        child: Center(
          child: Text(
            'لم يتم تحديد أو تسجيل اعتماد مستندي لهذه الشحنة حتى الآن',
            style: TextStyle(color: AppTheme.charcoal, fontSize: primaryFontSize),
          ),
        ),
      );
    }

    final inst = instrument!;

    return Container(
      padding: density.cardPadding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(8.0),
        border: Border.all(color: AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.account_balance, color: AppTheme.cobalt, size: 24),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      inst.localizedType,
                      style: TextStyle(
                        fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                        fontWeight: FontWeight.bold,
                        color: AppTheme.charcoal,
                      ),
                    ),
                  ),
                ],
              ),
              AppStatusBadge.fromStatus(
                status: inst.status,
                label: inst.localizedStatus,
              ),
            ],
          ),
          const Divider(height: 24),
          LayoutBuilder(
            builder: (context, constraints) {
              final cols = constraints.maxWidth >= 780 ? 4 : 2;
              final itemWidth = (constraints.maxWidth - (cols - 1) * 16) / cols;
              return Wrap(
                spacing: 16,
                runSpacing: 16,
                children: [
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'رقم المعاملة البنكية',
                      value: inst.instrumentNumber,
                      isCopyable: true,
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'القيمة المالية الإجمالية',
                      value: '${inst.amount.toStringAsFixed(2)} ${inst.currency}',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'البنك المصدر',
                      value: inst.issuingBank,
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'البنك المراسل أو المعزز',
                      value: inst.advisingBank ?? 'غير محدد',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'تاريخ الفتح والإصدار',
                      value: inst.issueDate ?? 'غير محدد',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'تاريخ انتهاء الصلاحية',
                      value: inst.expiryDate ?? 'غير محدد',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'آخر موعد للشحن',
                      value: inst.shipmentDeadline ?? 'غير محدد',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                  SizedBox(
                    width: itemWidth,
                    child: _buildDetailItem(
                      context,
                      label: 'مهلة تقديم المستندات',
                      value: '${inst.presentationPeriodDays} يوماً',
                      labelSize: secondaryFontSize,
                      valueSize: primaryFontSize,
                    ),
                  ),
                ],
              );
            },
          ),
          if (inst.paymentTerms != null && inst.paymentTerms!.isNotEmpty) ...[
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12.0),
              decoration: BoxDecoration(
                color: Colors.grey.shade50,
                borderRadius: BorderRadius.circular(6.0),
                border: Border.all(color: Colors.grey.shade200),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.info_outline, size: 18, color: AppTheme.cobalt),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'شروط الدفع والتعزيز: ${inst.paymentTerms!}',
                      style: TextStyle(fontSize: primaryFontSize, color: AppTheme.charcoal),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildDetailItem(
    BuildContext context, {
    required String label,
    required String value,
    required double labelSize,
    required double valueSize,
    bool isCopyable = false,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(fontSize: labelSize, color: Colors.grey.shade600),
        ),
        const SizedBox(height: 4),
        if (isCopyable)
          InkWell(
            onTap: () => CopyHelper.copy(
              context,
              value,
              customMessage: 'تم نسخ $label بنجاح',
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.copy_outlined, size: 14, color: AppTheme.cobalt),
                const SizedBox(width: 4),
                Flexible(
                  child: Text(
                    value,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: valueSize,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.cobalt,
                    ),
                  ),
                ),
              ],
            ),
          )
        else
          Text(
            value,
            style: TextStyle(
              fontSize: valueSize,
              fontWeight: FontWeight.w600,
              color: AppTheme.charcoal,
            ),
          ),
      ],
    );
  }
}
