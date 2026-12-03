import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../trade_agreements_provider.dart';

class CertificateAuthenticityChecklist extends ConsumerWidget {
  final TradeAgreementItem item;
  final VoidCallback onVerifyOriginal;

  const CertificateAuthenticityChecklist({
    super.key,
    required this.item,
    required this.onVerifyOriginal,
  });

  String _formatAgreement(String name, AppLocalizations l10n) {
    final isArabic = l10n.isArabic;
    switch (name.toUpperCase()) {
      case 'EUR1':
        return l10n.tradeAgreementEur1;
      case 'GAFTA':
        return l10n.tradeAgreementGafta;
      case 'AGADIR':
        return l10n.tradeAgreementAgadir;
      case 'COMESA':
        return l10n.tradeAgreementComesa;
      case 'EFTA':
        // TODO(E-L10N): tradeAgreementEfta
        return isArabic ? 'اتفاقية التجارة الحرة مع دول إفتا' : 'EFTA Free Trade Agreement';
      case 'TURKEY':
        return l10n.tradeAgreementTurkey;
      case 'MERCOSUR':
        return l10n.tradeAgreementMercosur;
      default:
        // TODO(E-L10N): tradeAgreementOther
        return isArabic ? 'اتفاقية تفضيلية أخرى' : 'Preferential Trade Agreement';
    }
  }

  String _formatCriterion(String? criterion, AppLocalizations l10n) {
    final isArabic = l10n.isArabic;
    switch (criterion) {
      case 'WHOLLY_OBTAINED':
        return l10n.tradeOriginWhollyObtained;
      case 'VALUE_ADDED':
        // TODO(E-L10N): tradeOriginValueAdded
        return isArabic ? 'نسبة قيمة مضافة محلية مطابقة' : 'Value-Added Criterion Met';
      case 'SUFFICIENT_PROCESSING':
        return l10n.tradeOriginSufficientWorking;
      default:
        // TODO(E-L10N): tradeOriginNotSpecified
        return isArabic ? 'غير محدد' : 'Not Specified';
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final isArabic = l10n.isArabic;

    return Card(
      elevation: 0,
      margin: EdgeInsetsDirectional.all(density.byDensity(12.0, 8.0, 6.0)),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: BorderSide(color: AppTheme.borderOf(context)),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.verified_user_outlined, color: AppTheme.cobalt, size: 22),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    // TODO(E-L10N): tradeAgreementsChecklistTitle
                    isArabic
                        ? 'التحقق من صحة واشتراطات شهادة المنشأ: ${item.certificateNumber}'
                        : 'Verify Certificate Authenticity: ${item.certificateNumber}',
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: DisplayDensityMode.clampFontSize(15),
                      color: AppTheme.charcoal,
                    ),
                  ),
                ),
                AppStatusBadge.fromStatus(
                  status: item.submissionStatus,
                  label: item.hasOriginalReceived
                      ? l10n.tradeAgreementsOriginalReceived
                      : l10n.tradeAgreementsProvisionalCopy,
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              _formatAgreement(item.agreementName, l10n),
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(13),
                color: AppTheme.cobalt,
                fontWeight: FontWeight.w600,
              ),
            ),
            const Divider(height: 24),
            _buildCheckItem(
              // TODO(E-L10N): tradeAgreementsCheckOriginalTitle
              title: isArabic ? 'تقديم أصل الشهادة الجمركية' : 'Customs Original Certificate Submission',
              subtitle: item.hasOriginalReceived
                  // TODO(E-L10N): tradeAgreementsCheckOriginalVerifiedSub
                  ? (isArabic ? 'تم استلام وفحص أصل الشهادة وتوثيقه' : 'Original certificate verified and documented')
                  // TODO(E-L10N): tradeAgreementsCheckOriginalCopySub
                  : (isArabic ? 'مقدم صورة ضوئية فقط لحين إحضار الأصل' : 'Provisional copy submitted pending original'),
              isChecked: item.hasOriginalReceived,
              trailing: !item.hasOriginalReceived
                  ? AppButton(
                      // TODO(E-L10N): tradeAgreementsVerifyOriginalBtn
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
              // TODO(E-L10N): tradeAgreementsCheckDirectTransportTitle
              title: isArabic ? 'استيفاء شرط الشحن المباشر' : 'Direct Transport Rule Compliance',
              subtitle: item.directTransportCompliant
                  // TODO(E-L10N): tradeAgreementsCheckDirectTransportOkSub
                  ? (isArabic ? 'تم الشحن مباشرة من بلد المنشأ دون عبور وسيط مخل' : 'Direct transport compliant')
                  // TODO(E-L10N): tradeAgreementsCheckDirectTransportFailSub
                  : (isArabic ? 'مخالف لشرط الشحن المباشر أو يستلزم إثبات عدم التلاعب' : 'Non-compliant or requires non-manipulation certificate'),
              isChecked: item.directTransportCompliant,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              // TODO(E-L10N): tradeAgreementsCheckOriginRuleTitle
              title: isArabic ? 'معيار قواعد المنشأ التفضيلية' : 'Preferential Origin Rule Criterion',
              subtitle: _formatCriterion(item.rulesOfOriginCriterion, l10n),
              isChecked: item.rulesOfOriginCriterion != null,
            ),
            const SizedBox(height: 8),
            _buildCheckItem(
              // TODO(E-L10N): tradeAgreementsCheckValidityTitle
              title: isArabic ? 'سريان الصلاحية الزمنية للشهادة' : 'Certificate Temporal Validity',
              subtitle: item.expiryDate != null
                  // TODO(E-L10N): tradeAgreementsCheckValidityExpirySub
                  ? (isArabic
                      ? 'تاريخ الانتهاء المحدد: ${item.expiryDate!.toIso8601String().substring(0, 10)} (متبقي ${item.daysUntilExpiry ?? 0} يوم)'
                      : 'Expiry date: ${item.expiryDate!.toIso8601String().substring(0, 10)} (${item.daysUntilExpiry ?? 0} days remaining)')
                  // TODO(E-L10N): tradeAgreementsCheckValidityUnspecifiedSub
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
                Text(
                  title,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    color: AppTheme.charcoal,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  subtitle,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11),
                    color: AppTheme.textMuted,
                  ),
                ),
              ],
            ),
          ),
          if (trailing != null) trailing,
        ],
      ),
    );
  }
}
