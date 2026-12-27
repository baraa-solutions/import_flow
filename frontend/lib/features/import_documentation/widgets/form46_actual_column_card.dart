import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/smart_upload_button.dart';
import 'form46_column_primitives.dart';

/// Column C: Nafeza Actual (Organised actual fields with Smart Nafeza extraction).
class Form46ActualColumnCard extends StatelessWidget {
  const Form46ActualColumnCard({
    super.key,
    required this.actualCifCtrl,
    required this.actualDutyCtrl,
    required this.actualVatCtrl,
    required this.actualOtherFeesCtrl,
    required this.actualTotalDutiesCtrl,
    required this.nafezaClaimNoCtrl,
    required this.nafezaClaimDateCtrl,
    required this.onActualComponentChanged,
    required this.onNafezaDataExtracted,
  });

  final TextEditingController actualCifCtrl;
  final TextEditingController actualDutyCtrl;
  final TextEditingController actualVatCtrl;
  final TextEditingController actualOtherFeesCtrl;
  final TextEditingController actualTotalDutiesCtrl;
  final TextEditingController nafezaClaimNoCtrl;
  final TextEditingController nafezaClaimDateCtrl;
  final VoidCallback onActualComponentChanged;
  final ValueChanged<Map<String, dynamic>> onNafezaDataExtracted;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = AppTheme.isDark(context);

    return Container(
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkInputBackground : AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: AppTheme.emerald.withValues(alpha: 0.35),
          width: 1.2,
        ),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Form46ColumnHeader(
                  icon: Icons.verified_outlined,
                  iconColor: AppTheme.emerald,
                  badgeColor: AppTheme.emerald.withValues(alpha: 0.12),
                  badgeText: l.form46ColumnCBadge,
                  title: l.form46ColNafezaActual,
                  subtitle: l.form46ColNafezaActualSub,
                ),
              ),
              const SizedBox(width: 8),
              SmartUploadButton(
                module: SmartUploadModule.nafezaDeclaration,
                compact: true,
                label: l.form46SmartExtractNafezaBtn,
                onDataExtracted: (res) => onNafezaDataExtracted(res.extractedFields),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: Form46ColumnInputField(
                  label: l.form46NafezaClaimNo,
                  controller: nafezaClaimNoCtrl,
                  icon: Icons.confirmation_number_outlined,
                  isNumeric: false,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Form46ColumnInputField(
                  label: l.form46NafezaClaimDate,
                  controller: nafezaClaimDateCtrl,
                  icon: Icons.calendar_today_outlined,
                  isNumeric: false,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46ActualCif,
            controller: actualCifCtrl,
            onChanged: (_) => onActualComponentChanged(),
            suffix: l.egpCurrency,
            icon: Icons.account_balance_wallet_outlined,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            fieldKey: const Key('form46ActualDutyField'),
            label: l.form46ActualDuty,
            controller: actualDutyCtrl,
            onChanged: (_) => onActualComponentChanged(),
            suffix: l.egpCurrency,
            icon: Icons.receipt_long_outlined,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46ActualVat,
            controller: actualVatCtrl,
            onChanged: (_) => onActualComponentChanged(),
            suffix: l.egpCurrency,
            icon: Icons.percent,
          ),
          const SizedBox(height: 8),
          Form46ColumnInputField(
            label: l.form46ActualOtherFees,
            controller: actualOtherFeesCtrl,
            onChanged: (_) => onActualComponentChanged(),
            suffix: l.egpCurrency,
            icon: Icons.payments_outlined,
          ),
          const Divider(height: 20),
          Form46ReadOnlyTotalRow(
            label: l.form46ActualTotalDuties,
            value: '${actualTotalDutiesCtrl.text} ${l.egpCurrency}',
            color: AppTheme.emerald,
          ),
        ],
      ),
    );
  }
}
