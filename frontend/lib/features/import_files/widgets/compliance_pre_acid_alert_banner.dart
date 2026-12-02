import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/widgets.dart';

enum PreAcidComplianceStatus {
  compliant,
  blocked,
  gracePeriod,
  whiteListBenefit,
}

class CompliancePreAcidAlertBanner extends StatelessWidget {
  final PreAcidComplianceStatus status;
  final String? decreeNumber;
  final String? whiteListNumber;
  final String? factoryName;
  final String? foreignExporterName;
  final String? hsCode;
  final int? daysRemaining;
  final String? customMessage;
  final VoidCallback? onAction;

  const CompliancePreAcidAlertBanner({
    super.key,
    required this.status,
    this.decreeNumber,
    this.whiteListNumber,
    this.factoryName,
    this.foreignExporterName,
    this.hsCode,
    this.daysRemaining,
    this.customMessage,
    this.onAction,
  });

  Color _themeColor() {
    switch (status) {
      case PreAcidComplianceStatus.compliant:
        return AppTheme.emerald;
      case PreAcidComplianceStatus.blocked:
        return AppTheme.crimson;
      case PreAcidComplianceStatus.gracePeriod:
        return AppTheme.orange;
      case PreAcidComplianceStatus.whiteListBenefit:
        return AppTheme.cobalt;
    }
  }

  IconData _icon() {
    switch (status) {
      case PreAcidComplianceStatus.compliant:
        return Icons.verified_rounded;
      case PreAcidComplianceStatus.blocked:
        return Icons.gpp_bad_rounded;
      case PreAcidComplianceStatus.gracePeriod:
        return Icons.warning_amber_rounded;
      case PreAcidComplianceStatus.whiteListBenefit:
        return Icons.shield_outlined;
    }
  }

  Widget _buildCompliantContent(BuildContext context, Color color) {
    final isArabic = context.l10n.isArabic;
    final notAvailable = isArabic ? 'غير متوفر' : 'Not Available';
    final cleanDec = decreeNumber?.trim();
    final cleanWl = whiteListNumber?.trim();
    final cleanFact = factoryName?.trim();
    final hasDec = cleanDec != null && cleanDec.isNotEmpty;
    final hasWl = cleanWl != null && cleanWl.isNotEmpty;
    final decNum = hasDec ? cleanDec : notAvailable;
    final wlNum = hasWl ? cleanWl : notAvailable;
    final factName = (cleanFact != null && cleanFact.isNotEmpty) ? cleanFact : notAvailable;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(_icon(), color: color, size: 24),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                isArabic
                    ? '✅ مستوفي لاشتراطات القرار 43 لسنة 2016 (مصرح باستخراج ACID)'
                    : 'Compliant with Decree 43/2016 (ACID Authorized)',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: color),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 12,
          runSpacing: 8,
          children: [
            _buildBadge(context, '${isArabic ? "رقم القرار:" : "Decree No:"} $decNum', copyText: hasDec ? decNum : null),
            _buildBadge(context, '${isArabic ? "القائمة البيضاء:" : "White List:"} $wlNum', copyText: hasWl ? wlNum : null),
            _buildBadge(context, '${isArabic ? "المصنع المعتمد:" : "Approved Factory:"} $factName'),
          ],
        ),
      ],
    );
  }

  Widget _buildBlockedContent(BuildContext context, Color color) {
    final isArabic = context.l10n.isArabic;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(_icon(), color: color, size: 24),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                isArabic
                    ? '⛔ محظور: بند مقيد والمورد غير مسجل أو المنشأ غير مطابق'
                    : 'Blocked: Restricted Tariff & Non-Registered Exporter',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: color),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: color.withValues(alpha: 0.4)),
          ),
          child: Row(
            children: [
              Icon(Icons.report_problem_rounded, color: color, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  customMessage ??
                      (isArabic
                          ? 'تحذير رقابي حرج: يُحظر تماماً استخراج رقم القيد الجمركي المبدئي (ACID) لتفادي رفض الشحنة بميناء الوصول أو إعادة التصدير الجبري على نفقة المستورد.'
                          : 'Critical Regulatory Alert: Issuing ACID is strictly prohibited to avoid cargo rejection at destination port or compulsory re-exportation.'),
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: color),
                ),
              ),
            ],
          ),
        ),
        if (hsCode != null || foreignExporterName != null) ...[
          const SizedBox(height: 8),
          Wrap(
            spacing: 10,
            children: [
              if (hsCode != null) _buildBadge(context, '${isArabic ? "البند الجمركي المقيد:" : "Restricted HS:"} $hsCode'),
              if (foreignExporterName != null) _buildBadge(context, '${isArabic ? "المورد:" : "Exporter:"} $foreignExporterName'),
            ],
          ),
        ],
        if (onAction != null) ...[
          const SizedBox(height: 10),
          AppButton(
            label: isArabic ? 'بدء إجراءات القيد والتوفيق' : 'Start Regularization Process',
            icon: Icons.app_registration_rounded,
            variant: AppButtonVariant.danger,
            onPressed: onAction,
          ),
        ],
      ],
    );
  }

  Widget _buildGracePeriodContent(BuildContext context, Color color) {
    final isArabic = context.l10n.isArabic;
    final notAvailable = isArabic ? 'غير متوفر' : 'Not Available';
    final remainingLabel = daysRemaining != null
        ? (isArabic ? 'متبقي $daysRemaining يوماً' : '$daysRemaining days remaining')
        : notAvailable;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(_icon(), color: color, size: 24),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                isArabic
                    ? '⚠️ مهلة سماح قانونية لتوفيق الأوضاع (Grace Period)'
                    : 'Legal Grace Period for Decree 43 Regularization',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: color),
              ),
            ),
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(6)),
              child: Text(
                remainingLabel,
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.white),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          customMessage ??
              (isArabic
                  ? 'المصنع مسجل بالقرار 43 ولكن توجد وثائق منتهية يلزم استيفاء تجديدها خلال مهلة السماح لتجنب إيقاف القيد آلياً.'
                  : 'Factory registered under Decree 43 but expired documents must be renewed within the grace period to avoid automated suspension.'),
          style: const TextStyle(fontSize: 12, color: AppTheme.charcoal),
        ),
      ],
    );
  }

  Widget _buildWhiteListBenefitContent(BuildContext context, Color color) {
    final isArabic = context.l10n.isArabic;
    final notAvailable = isArabic ? 'غير متوفر' : 'Not Available';
    final cleanWl = whiteListNumber?.trim();
    final wlNum = (cleanWl != null && cleanWl.isNotEmpty) ? cleanWl : notAvailable;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(_icon(), color: color, size: 24),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                isArabic
                    ? 'ℹ️ ميزة القائمة البيضاء بهيئة الرقابة (مسار أخضر رقابي)'
                    : 'GOEIC White List Benefit (Green Inspection Channel)',
                style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: color),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsetsDirectional.all(10),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: color.withValues(alpha: 0.3)),
          ),
          child: Row(
            children: [
              const Icon(Icons.check_circle_outline, color: AppTheme.cobalt, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isArabic
                      ? 'المورد مقيد بالقائمة البيضاء برقم ($wlNum) — يُمنح ميزة الإفراج بفحص ظاهري فقط دون سحب عينات معملية بميناء الوصول.'
                      : 'Exporter registered under White List ($wlNum) — eligible for visual inspection release without lab sampling at arrival port.',
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildBadge(BuildContext context, String text, {String? copyText}) {
    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: AppTheme.white,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(text, style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: AppTheme.charcoal)),
          if (copyText != null && copyText.isNotEmpty) ...[
            const SizedBox(width: 5),
            InkWell(
              onTap: () => CopyHelper.copy(context, copyText),
              child: const Icon(Icons.copy, size: 12, color: AppTheme.textSecondary),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final color = _themeColor();

    return SelectionArea(
      child: Container(
        width: double.infinity,
        margin: const EdgeInsetsDirectional.only(bottom: 12),
        padding: const EdgeInsetsDirectional.all(14),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.06),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: color.withValues(alpha: 0.45), width: 1.2),
        ),
        child: switch (status) {
          PreAcidComplianceStatus.compliant => _buildCompliantContent(context, color),
          PreAcidComplianceStatus.blocked => _buildBlockedContent(context, color),
          PreAcidComplianceStatus.gracePeriod => _buildGracePeriodContent(context, color),
          PreAcidComplianceStatus.whiteListBenefit => _buildWhiteListBenefitContent(context, color),
        },
      ),
    );
  }
}
