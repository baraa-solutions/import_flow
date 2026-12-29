// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../comprehensive_report/models/comprehensive_dossier_model.dart';

/// 💱 Foreign Exchange Reconciliation & Currency Variances Card
class FinancialFxReconciliationCard extends StatelessWidget {
  final ComprehensiveShipmentDossierModel? dossier;
  final bool isDark;
  final bool isAr;

  const FinancialFxReconciliationCard({
    super.key,
    this.dossier,
    required this.isDark,
    required this.isAr,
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
    final warningColor = isDark ? AppTheme.darkOrangeText : AppTheme.wcagOrangeStrong;
    final crimsonColor = isDark ? Colors.red.shade300 : AppTheme.crimson;
    final emeraldColor = isDark ? Colors.green.shade300 : AppTheme.emerald;
    final unit = isAr ? 'ج.م' : 'EGP';

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: isDark ? AppTheme.darkBorder : Colors.blueGrey.shade200),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                Icons.currency_exchange_outlined,
                color: mixedCurrencies ? warningColor : AppTheme.emerald,
                size: 20,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isAr
                      ? 'مطابقة أسعار الصرف وفروق تدبير العملة'
                      : 'Foreign Exchange Reconciliation & Currency Variances',
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 13,
                    color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                  ),
                ),
              ),
              if (mixedCurrencies)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                    color: AppTheme.orange.withValues(alpha: isDark ? 0.22 : 0.12),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: AppTheme.orange.withValues(alpha: 0.4),
                    ),
                  ),
                  child: Text(
                    isAr ? 'عملات متعددة' : 'Mixed Currencies',
                    style: TextStyle(
                      fontSize: 10.5,
                      fontWeight: FontWeight.bold,
                      color: warningColor,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 10),
          if (mixedCurrencies) ...[
            Text(
              isAr
                  ? 'سعر الصرف الجمركي: ${customsRate != null ? "$customsRate $unit" : "—"}'
                  : 'Customs Rate: ${customsRate != null ? "$customsRate $unit" : "—"}',
              style: TextStyle(
                fontSize: 11.5,
                color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal,
              ),
            ),
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
              decoration: BoxDecoration(
                color: AppTheme.orange.withValues(alpha: isDark ? 0.22 : 0.10),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(
                  color: AppTheme.orange.withValues(alpha: 0.35),
                ),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.warning_amber_rounded, size: 14, color: warningColor),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      isAr
                          ? 'توجد مدفوعات بعملات أجنبية متعددة؛ لا يتم تجميع فروق الصرف عبر العملات، ويعرض تفصيل كل عملة بشكل منفصل.'
                          : 'Multiple foreign currencies detected; FX variances are not summed across currencies and are shown per currency below.',
                      style: TextStyle(fontSize: 10.5, color: warningColor),
                    ),
                  ),
                ],
              ),
            ),
            if (byCurrency.isNotEmpty) ...[
              const SizedBox(height: 8),
              ...byCurrency.map(
                (entry) => _buildCurrencyBreakdownRow(
                  entry,
                  unit: unit,
                  crimsonColor: crimsonColor,
                  emeraldColor: emeraldColor,
                  warningColor: warningColor,
                ),
              ),
            ],
          ] else ...[
            Row(
              children: [
                Expanded(
                  child: Text(
                    isAr
                        ? 'سعر الصرف الجمركي: ${customsRate != null ? "$customsRate $unit" : "—"}'
                        : 'Customs Rate: ${customsRate != null ? "$customsRate $unit" : "—"}',
                    style: TextStyle(fontSize: 11.5, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
                  ),
                ),
                Expanded(
                  child: Text(
                    isAr
                        ? 'سعر صرف البنك: ${bankRate != null ? "$bankRate $unit" : "—"}'
                        : 'Bank Rate: ${bankRate != null ? "$bankRate $unit" : "—"}',
                    style: TextStyle(fontSize: 11.5, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Row(
              children: [
                Expanded(
                  child: Text(
                    isAr
                        ? 'فرق السعر لكل وحدة عملة: ${isVarianceUnavailable ? "—" : "${varianceRate ?? 0.0} $unit"}'
                        : 'Variance per Currency Unit: ${isVarianceUnavailable ? "—" : "${varianceRate ?? 0.0} $unit"}',
                    style: TextStyle(fontSize: 11.5, color: isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
                  ),
                ),
                Expanded(
                  child: Row(
                    children: [
                      Text(
                        isAr ? 'إجمالي الفروق: ' : 'Total FX Variance: ',
                        style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.bold,
                          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                        ),
                      ),
                      Flexible(
                        child: Text(
                          isVarianceUnavailable
                              ? '—'
                              : '${_formatFixed(varianceTotal ?? 0.0)} $unit',
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: 12,
                            color: isVarianceUnavailable
                                ? warningColor
                                : (hasVariance ? AppTheme.crimson : AppTheme.emerald),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: isVarianceUnavailable
                    ? AppTheme.orange.withValues(alpha: isDark ? 0.22 : 0.10)
                    : (hasVariance
                        ? (isDark ? AppTheme.crimson.withValues(alpha: 0.3) : AppTheme.crimson.withValues(alpha: 0.08))
                        : (isDark ? AppTheme.emerald.withValues(alpha: 0.3) : AppTheme.emerald.withValues(alpha: 0.08))),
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
                        ? warningColor
                        : (hasVariance ? crimsonColor : emeraldColor),
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      isVarianceUnavailable
                          ? (isAr
                              ? 'تعذر احتساب فروق أسعار الصرف لعدم توفر سعر الصرف الجمركي.'
                              : 'FX variance is unavailable because the customs exchange rate is missing.')
                          : (hasVariance
                              ? (isAr
                                  ? 'يوجد فروق أسعار صرف بين تقييم الجمارك والتحويل البنكي الفعلي تؤثر على تكلفة الوصول.'
                                  : 'FX rate differences detected between customs valuation and bank transfer.')
                              : (isAr
                                  ? 'أسعار الصرف مطابقة تماماً أو لم يتم تسجيل تسويات بنكية بالعملة الأجنبية بعد.'
                                  : 'Exchange rates are fully matched or pending foreign settlement.')),
                      style: TextStyle(
                        fontSize: 10.5,
                        color: isVarianceUnavailable
                            ? warningColor
                            : (hasVariance ? crimsonColor : emeraldColor),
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

  Widget _buildCurrencyBreakdownRow(
    Map<String, dynamic> entry, {
    required String unit,
    required Color crimsonColor,
    required Color emeraldColor,
    required Color warningColor,
  }) {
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
      statusColor = crimsonColor;
      statusIcon = Icons.warning_amber_rounded;
      statusLabel = isAr ? 'يوجد فرق صرف' : 'Variance';
    } else if (hasVarRaw == false) {
      statusColor = emeraldColor;
      statusIcon = Icons.check_circle_outline;
      statusLabel = isAr ? 'مطابق' : 'Matched';
    } else {
      statusColor = warningColor;
      statusIcon = Icons.help_outline;
      statusLabel = isAr ? 'غير محدد' : 'Unavailable';
    }

    final secondaryColor = isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal;
    final primaryColor = isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal;

    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isDark ? AppTheme.darkBorder : Colors.blueGrey.shade100,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                code,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 12,
                  color: primaryColor,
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
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                child: Text(
                  isAr
                      ? 'المدفوع: ${fxPaid is num ? "${_formatFixed(fxPaid)} $code" : "—"}'
                      : 'Paid: ${fxPaid is num ? "${_formatFixed(fxPaid)} $code" : "—"}',
                  style: TextStyle(fontSize: 11, color: secondaryColor),
                ),
              ),
              Expanded(
                child: Text(
                  isAr
                      ? 'سعر البنك: ${bankRate != null ? "$bankRate $unit" : "—"}'
                      : 'Bank Rate: ${bankRate != null ? "$bankRate $unit" : "—"}',
                  style: TextStyle(fontSize: 11, color: secondaryColor),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              Expanded(
                child: Text(
                  isAr
                      ? 'فرق الوحدة: ${varRate != null ? "$varRate $unit" : "—"}'
                      : 'Unit Variance: ${varRate != null ? "$varRate $unit" : "—"}',
                  style: TextStyle(fontSize: 11, color: secondaryColor),
                ),
              ),
              Expanded(
                child: Text(
                  isAr
                      ? 'إجمالي الفروق: ${varTotal is num ? "${_formatFixed(varTotal)} $unit" : "—"}'
                      : 'Total Variance: ${varTotal is num ? "${_formatFixed(varTotal)} $unit" : "—"}',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                    color: statusColor,
                  ),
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
