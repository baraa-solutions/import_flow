import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../import_files/models/import_file_model.dart';
import '../models/comprehensive_dossier_model.dart';
import 'report_basic_info_card.dart';
import 'report_card_container.dart';

/// Foreign exchange reconciliation and bank vs customs rate variance card.
class ReportFxReconciliationCard extends StatelessWidget {
  final ImportFileModel file;
  final ComprehensiveShipmentDossierModel? dossier;

  const ReportFxReconciliationCard({
    super.key,
    required this.file,
    this.dossier,
  });

  @override
  Widget build(BuildContext context) {
    final fx = dossier?.fxReconciliation;
    final customsRate = fx?['customs_exchange_rate'];
    final bankRate = fx?['commercial_bank_exchange_rate'];
    final mixedCurrencies = fx?['mixed_currencies'] == true;
    final hasVarianceKey = fx != null && fx.containsKey('has_variance');
    final hasVarianceRaw = fx?['has_variance'];
    final hasVariance = hasVarianceRaw == true;
    final isVarianceUnavailable =
        !mixedCurrencies && hasVarianceKey && hasVarianceRaw == null;
    final varianceRate = fx?['fx_variance_rate'];
    final varianceTotal = fx?['fx_variance_total_egp'];
    final byCurrency = _extractByCurrency(fx);

    return ReportCardContainer(
      title: 'مطابقة أسعار الصرف وفروق تدبير العملة (FX Variance)',
      icon: Icons.currency_exchange_outlined,
      iconColor: mixedCurrencies ? AppTheme.orange : AppTheme.emerald,
      trailing: mixedCurrencies
          ? Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              decoration: BoxDecoration(
                color: AppTheme.orange.withValues(alpha: 0.14),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                  color: AppTheme.orange.withValues(alpha: 0.4),
                ),
              ),
              child: const Text(
                'عملات متعددة',
                style: TextStyle(
                  fontSize: 10.5,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.wcagOrangeStrong,
                ),
              ),
            )
          : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ReportBasicInfoCard.buildInfoRow(
            context,
            'سعر الصرف الجمركي (جمارك/ضرائب):',
            customsRate != null ? '$customsRate ج.م' : '—',
          ),
          if (mixedCurrencies) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
              decoration: BoxDecoration(
                color: AppTheme.orange.withValues(alpha: 0.10),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(
                  color: AppTheme.orange.withValues(alpha: 0.35),
                ),
              ),
              child: const Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    Icons.warning_amber_rounded,
                    size: 14,
                    color: AppTheme.wcagOrangeStrong,
                  ),
                  SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      'توجد مدفوعات بعملات أجنبية متعددة؛ لا يتم تجميع فروق الصرف عبر العملات، ويعرض تفصيل كل عملة بشكل منفصل أدناه.',
                      style: TextStyle(
                        fontSize: 10.5,
                        color: AppTheme.wcagOrangeStrong,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            if (byCurrency.isNotEmpty) ...[
              const SizedBox(height: 8),
              ...byCurrency.map(
                (entry) => _buildCurrencyBreakdownCard(context, entry),
              ),
            ],
          ] else ...[
            ReportBasicInfoCard.buildInfoRow(
              context,
              'سعر صرف البنك التجاري (التحويل):',
              bankRate != null ? '$bankRate ج.م' : '—',
            ),
            ReportBasicInfoCard.buildInfoRow(
              context,
              'فرق سعر الصرف لكل وحدة عملة:',
              isVarianceUnavailable
                  ? '—'
                  : '${varianceRate ?? 0.0} ج.م',
            ),
            const Divider(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'إجمالي فروق العملة التقديرية:',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                ),
                Text(
                  isVarianceUnavailable
                      ? '—'
                      : '${_formatFixed(varianceTotal ?? 0.0)} ج.م',
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 14,
                    color: isVarianceUnavailable
                        ? AppTheme.wcagOrangeStrong
                        : (hasVariance ? AppTheme.crimson : AppTheme.emerald),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: isVarianceUnavailable
                    ? AppTheme.orange.withValues(alpha: 0.10)
                    : (hasVariance
                        ? AppTheme.crimson.withValues(alpha: 0.08)
                        : AppTheme.emerald.withValues(alpha: 0.08)),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Row(
                children: [
                  Icon(
                    (isVarianceUnavailable || hasVariance)
                        ? Icons.warning_amber_rounded
                        : Icons.check_circle_outline,
                    size: 14,
                    color: isVarianceUnavailable
                        ? AppTheme.wcagOrangeStrong
                        : (hasVariance ? AppTheme.crimson : AppTheme.emerald),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      isVarianceUnavailable
                          ? 'تعذر احتساب فروق أسعار الصرف لعدم توفر سعر الصرف الجمركي.'
                          : (hasVariance
                              ? 'يوجد فروق أسعار صرف بين تقييم الجمارك والتحويل البنكي الفعلي تؤثر على تكلفة الوصول.'
                              : 'أسعار الصرف مطابقة تماماً أو لم يتم تسجيل تسويات بنكية بالعملة الأجنبية بعد.'),
                      style: TextStyle(
                        fontSize: 10.5,
                        color: isVarianceUnavailable
                            ? AppTheme.wcagOrangeStrong
                            : (hasVariance ? AppTheme.crimson : AppTheme.emerald),
                      ),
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

  Widget _buildCurrencyBreakdownCard(
    BuildContext context,
    Map<String, dynamic> entry,
  ) {
    final code = entry['currency_code']?.toString() ?? '—';
    final bankRate = entry['commercial_bank_exchange_rate'];
    final varRate = entry['fx_variance_rate'];
    final varTotal = entry['fx_variance_total_egp'];
    final fxPaid = entry['total_foreign_currency_paid'];
    final hasVarRaw = entry['has_variance'];
    final Color statusColor;
    final IconData statusIcon;
    final String statusLabel;
    if (hasVarRaw == true) {
      statusColor = AppTheme.crimson;
      statusIcon = Icons.warning_amber_rounded;
      statusLabel = 'يوجد فرق صرف';
    } else if (hasVarRaw == false) {
      statusColor = AppTheme.emerald;
      statusIcon = Icons.check_circle_outline;
      statusLabel = 'مطابق';
    } else {
      statusColor = AppTheme.wcagOrangeStrong;
      statusIcon = Icons.help_outline;
      statusLabel = 'غير محدد';
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: Colors.grey.shade300),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                code,
                style: const TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 12.5,
                  color: AppTheme.charcoal,
                ),
              ),
              const Spacer(),
              Icon(statusIcon, size: 13, color: statusColor),
              const SizedBox(width: 4),
              Text(
                statusLabel,
                style: TextStyle(
                  fontSize: 10.5,
                  fontWeight: FontWeight.bold,
                  color: statusColor,
                ),
              ),
            ],
          ),
          const Divider(height: 12),
          ReportBasicInfoCard.buildInfoRow(
            context,
            'المدفوع بالعملة الأجنبية:',
            fxPaid is num ? '${_formatFixed(fxPaid)} $code' : '—',
          ),
          ReportBasicInfoCard.buildInfoRow(
            context,
            'سعر صرف البنك التجاري:',
            bankRate != null ? '$bankRate ج.م' : '—',
          ),
          ReportBasicInfoCard.buildInfoRow(
            context,
            'فرق سعر الصرف للوحدة:',
            varRate != null ? '$varRate ج.م' : '—',
          ),
          const SizedBox(height: 4),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'إجمالي فروق العملة:',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5),
              ),
              Text(
                varTotal is num ? '${_formatFixed(varTotal)} ج.م' : '—',
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 12.5,
                  color: statusColor,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  static List<Map<String, dynamic>> _extractByCurrency(
    Map<String, dynamic>? fx,
  ) {
    final raw = fx?['by_currency'];
    if (raw is! Map) return const [];
    final keys = raw.keys.map((k) => k.toString()).toList()..sort();
    final entries = <Map<String, dynamic>>[];
    for (final key in keys) {
      final value = raw[key];
      if (value is Map) {
        final map = Map<String, dynamic>.from(value);
        map.putIfAbsent('currency_code', () => key);
        entries.add(map);
      }
    }
    return entries;
  }

  static String _formatFixed(dynamic value) =>
      value is num ? value.toStringAsFixed(2) : '—';
}
