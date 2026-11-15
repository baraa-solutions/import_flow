import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_status_badge.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../trade_agreements_provider.dart';

class CertificateAuthenticityChecklist extends StatelessWidget {
  final TradeAgreementItem item;
  final VoidCallback onVerifyOriginal;

  const CertificateAuthenticityChecklist({
    super.key,
    required this.item,
    required this.onVerifyOriginal,
  });

  String _formatAgreement(String name, bool isArabic) {
    switch (name.toUpperCase()) {
      case 'EUR1':
        return isArabic ? 'اتفاقية الشراكة المصرية الأوروبية' : 'EU-Egypt Association Agreement';
      case 'GAFTA':
        return isArabic ? 'منطقة التجارة الحرة العربية الكبرى' : 'Greater Arab Free Trade Area';
      case 'AGADIR':
        return isArabic ? 'اتفاقية أغادير العربية المتوسطية' : 'Agadir Agreement';
      case 'COMESA':
        return isArabic ? 'اتفاقية الكوميسا' : 'COMESA Agreement';
      case 'EFTA':
        return isArabic ? 'اتفاقية التجارة الحرة مع دول إفتا' : 'EFTA Free Trade Agreement';
      case 'TURKEY':
        return isArabic ? 'اتفاقية التجارة الحرة المصرية التركية' : 'Egypt-Turkey Free Trade Agreement';
      case 'MERCOSUR':
        return isArabic ? 'اتفاقية التجارة الحرة مع الميركوسور' : 'Mercosur Free Trade Agreement';
      default:
        return isArabic ? 'اتفاقية تفضيلية أخرى' : 'Preferential Trade Agreement';
    }
  }

  String _formatCriterion(String? criterion, bool isArabic) {
    switch (criterion) {
      case 'WHOLLY_OBTAINED':
        return isArabic ? 'منتجات تم الحصول عليها بالكامل' : 'Wholly Obtained Products';
      case 'VALUE_ADDED':
        return isArabic ? 'نسبة قيمة مضافة محلية مطابقة' : 'Value-Added Criterion Met';
      case 'SUFFICIENT_PROCESSING':
        return isArabic ? 'عمليات تصنيع وتشغيل كافية ومحددة' : 'Sufficient Working or Processing';
      default:
        return isArabic ? 'غير محدد' : 'Not Specified';
    }
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return Card(
      elevation: 0,
      margin: const EdgeInsetsDirectional.all(12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.borderOf(context)),
      ),
      child: Padding(
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.verified_user_outlined, color: AppTheme.cobalt, size: 22),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isArabic
                        ? 'التحقق من صحة واشتراطات شهادة المنشأ: ${item.certificateNumber}'
                        : 'Verify Certificate Authenticity: ${item.certificateNumber}',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppTheme.charcoal),
                  ),
                ),
                AppStatusBadge.fromStatus(
                  status: item.submissionStatus,
                  label: item.hasOriginalReceived
                      ? (isArabic ? 'أصل مستلم' : 'Original Received')
                      : (isArabic ? 'صورة معلقة' : 'Provisional Copy'),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              _formatAgreement(item.agreementName, isArabic),
              style: const TextStyle(fontSize: 13, color: AppTheme.cobalt, fontWeight: FontWeight.w600),
            ),
            const Divider(height: 24),
            _buildCheckItem(
              title: isArabic ? 'تقديم أصل الشهادة الجمركية' : 'Customs Original Certificate Submission',
              subtitle: item.hasOriginalReceived
                  ? (isArabic ? 'تم استلام وفحص أصل الشهادة وتوثيقه' : 'Original certificate verified and documented')
                  : (isArabic ? 'مقدم صورة ضوئية فقط لحين إحضار الأصل' : 'Provisional copy submitted pending original'),
              isChecked: item.hasOriginalReceived,
              trailing: !item.hasOriginalReceived
                  ? AppButton(
                      label: isArabic ? 'إثبات استلام الأصل' : 'Verify Original',
                      icon: Icons.check,
                      variant: AppButtonVariant.primary,
                      size: AppButtonSize.small,
                      onPressed: onVerifyOriginal,
                    )
                  : null,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: isArabic ? 'استيفاء شرط الشحن المباشر' : 'Direct Transport Rule Compliance',
              subtitle: item.directTransportCompliant
                  ? (isArabic ? 'تم الشحن مباشرة من بلد المنشأ دون عبور وسيط مخل' : 'Direct transport compliant')
                  : (isArabic ? 'مخالف لشرط الشحن المباشر أو يستلزم إثبات عدم التلاعب' : 'Non-compliant or requires non-manipulation certificate'),
              isChecked: item.directTransportCompliant,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: isArabic ? 'معيار قواعد المنشأ التفضيلية' : 'Preferential Origin Rule Criterion',
              subtitle: _formatCriterion(item.rulesOfOriginCriterion, isArabic),
              isChecked: item.rulesOfOriginCriterion != null,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              title: isArabic ? 'سريان الصلاحية الزمنية للشهادة' : 'Certificate Temporal Validity',
              subtitle: item.expiryDate != null
                  ? (isArabic
                      ? 'تاريخ الانتهاء المحدد: ${item.expiryDate!.toIso8601String().substring(0, 10)} (متبقي ${item.daysUntilExpiry ?? 0} يوم)'
                      : 'Expiry date: ${item.expiryDate!.toIso8601String().substring(0, 10)} (${item.daysUntilExpiry ?? 0} days remaining)')
                  : (isArabic ? 'صلاحية الشهادة غير محددة' : 'Validity period unspecified'),
              isChecked: !item.isCertExpired,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCheckItem({
    required String title,
    required String subtitle,
    required bool isChecked,
    Widget? trailing,
  }) {
    return Container(
      padding: const EdgeInsetsDirectional.all(10),
      decoration: BoxDecoration(
        color: isChecked ? AppTheme.emerald.withValues(alpha: 0.05) : AppTheme.orange.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isChecked ? AppTheme.emerald.withValues(alpha: 0.3) : AppTheme.orange.withValues(alpha: 0.3),
        ),
      ),
      child: Row(
        children: [
          Icon(
            isChecked ? Icons.check_circle : Icons.warning_amber_rounded,
            color: isChecked ? AppTheme.emerald : AppTheme.orange,
            size: 20,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.charcoal)),
                const SizedBox(height: 2),
                Text(subtitle, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
              ],
            ),
          ),
          if (trailing != null) trailing,
        ],
      ),
    );
  }
}
