import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';

/// Deal Cost Component Breakdown Card
/// Decomposed component extracted from DealBreakdownDrawer.
class DealCostBreakdownCard extends StatelessWidget {
  final double totalAddedCost;
  final double customsDutyEgp;
  final double freightEgp;
  final double demurrageStorageEgp;
  final double clearanceEgp;
  final double transportEgp;
  final double otherFeesEgp;
  final DisplayDensityMode density;

  const DealCostBreakdownCard({
    super.key,
    required this.totalAddedCost,
    required this.customsDutyEgp,
    required this.freightEgp,
    required this.demurrageStorageEgp,
    required this.clearanceEgp,
    required this.transportEgp,
    required this.otherFeesEgp,
    required this.density,
  });

  @override
  Widget build(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          isArabic
              ? 'تفكيك عناصر التكلفة الإضافية (${totalAddedCost.toStringAsFixed(2)} ج.م):'
              : 'Added Cost Breakdown (${totalAddedCost.toStringAsFixed(2)} EGP):',
          style: TextStyle(
            fontSize: density.tableHeaderFontSize,
            fontWeight: FontWeight.bold,
            color: AppTheme.textPrimaryOf(context),
          ),
        ),
        const SizedBox(height: 10),

        // 1. Customs & Duties
        _buildCostRow(
          context: context,
          title: isArabic ? 'الرسوم والضرائب الجمركية' : 'Customs Duties & Taxes',
          amount: customsDutyEgp,
          total: totalAddedCost,
          color: AppTheme.emerald,
          icon: Icons.account_balance_outlined,
        ),

        // 2. Freight
        _buildCostRow(
          context: context,
          title: isArabic ? 'النولون والشحن الدولي' : 'Ocean & Air Freight',
          amount: freightEgp,
          total: totalAddedCost,
          color: AppTheme.cobalt,
          icon: Icons.directions_boat_outlined,
        ),

        // 3. Port Demurrage & Storage
        _buildCostRow(
          context: context,
          title: isArabic ? 'أرضيات الموانئ وغرامات التأخير' : 'Demurrage & Port Storage',
          amount: demurrageStorageEgp,
          total: totalAddedCost,
          color: AppTheme.orange,
          icon: Icons.timer_outlined,
        ),

        // 4. Customs Clearance & Brokerage
        _buildCostRow(
          context: context,
          title: isArabic ? 'أتعاب التخليص ومصاريف النافذة' : 'Customs Brokerage & Nafeza Fees',
          amount: clearanceEgp,
          total: totalAddedCost,
          color: AppTheme.sorourNavy,
          icon: Icons.assignment_outlined,
        ),

        // 5. Inland Transport
        _buildCostRow(
          context: context,
          title: isArabic ? 'النقل الداخلي والتعتيق' : 'Inland Trucking & Handling',
          amount: transportEgp,
          total: totalAddedCost,
          color: AppTheme.cobalt,
          icon: Icons.local_shipping_outlined,
        ),

        // 6. Other fees
        _buildCostRow(
          context: context,
          title: isArabic ? 'مصاريف وبنود بنكية أخرى' : 'Bank & Surcharges',
          amount: otherFeesEgp,
          total: totalAddedCost,
          color: AppTheme.charcoal,
          icon: Icons.more_horiz_rounded,
        ),
      ],
    );
  }

  Widget _buildCostRow({
    required BuildContext context,
    required String title,
    required double amount,
    required double total,
    required Color color,
    required IconData icon,
  }) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final pct = total > 0 ? (amount / total).clamp(0.0, 1.0) : 0.0;
    final pctDisplay = (pct * 100.0).toStringAsFixed(1);

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 10),
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: AppTheme.borderOf(context),
          width: 0.8,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(icon, size: 16, color: color),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
              Text(
                '${amount.toStringAsFixed(2)} ${isArabic ? 'ج.م' : 'EGP'}',
                style: const TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 5, vertical: 1.5),
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  '$pctDisplay%',
                  style: TextStyle(
                    fontSize: 10.5,
                    fontWeight: FontWeight.bold,
                    color: color,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: pct,
              minHeight: 5,
              backgroundColor: AppTheme.borderOf(context),
              valueColor: AlwaysStoppedAnimation<Color>(color),
            ),
          ),
        ],
      ),
    );
  }
}
