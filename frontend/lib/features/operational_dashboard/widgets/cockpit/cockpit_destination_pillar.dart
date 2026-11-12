import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../import_files/models/import_file_model.dart';
import '../operational_format_helper.dart';

/// 🎯 Pillar 3: "إلى أين؟" (Next Destination & Downstream Feeds)
///
/// Displays the next target phase & stage badge, destination port/warehouse,
/// essential gate checklist conditions, and downstream financial/ERP impact.
class CockpitDestinationPillar extends StatelessWidget {
  final ImportFileModel shipment;
  final bool isArabic;

  const CockpitDestinationPillar({
    super.key,
    required this.shipment,
    this.isArabic = true,
  });

  @override
  Widget build(BuildContext context) {
    final pod = shipment.portOfDischarge?.trim().isNotEmpty == true
        ? shipment.portOfDischarge!.trim()
        : (isArabic ? 'ميناء الوصول غير محدد' : 'POD Undefined');

    final stageName = OperationalFormatHelper.formatStageName(
      shipment.currentStage.isNotEmpty ? shipment.currentStage : shipment.currentModule,
      isArabic: isArabic,
    );

    final displayStage = stageName.isNotEmpty
        ? stageName
        : (isArabic ? 'المرحلة القادمة: استكمال الإجراءات' : 'Next Stage: Processing');

    final isPaid46 = shipment.form46Status == 'PAID' ||
        shipment.customsDutyPaymentStatus == 'Paid' ||
        shipment.customsDutyPaidAmount > 0;
    final hasDeliveryOrder = shipment.deliveryOrderNo != null &&
        shipment.deliveryOrderNo!.trim().isNotEmpty;
    final isCustomsCleared = shipment.isCustomsReleased;

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: AppTheme.borderOf(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          // ── Header: Pillar Title ───────────────────────────────────────────
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.all(6),
                decoration: BoxDecoration(
                  color: AppTheme.cobaltLight,
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                ),
                child: const Icon(
                  Icons.crisis_alert_outlined,
                  size: 16,
                  color: AppTheme.cobalt,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isArabic ? 'إلى أين؟' : 'Where to?',
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.cobalt,
                      ),
                    ),
                    Text(
                      isArabic ? 'المحطة القادمة والأثر' : 'Next Destination & Feed',
                      style: TextStyle(
                        fontSize: 11,
                        color: AppTheme.textSecondaryOf(context),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── Target Stage Badge ─────────────────────────────────────────────
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.cobaltBorder),
            ),
            child: Row(
              children: [
                const Icon(Icons.arrow_circle_left_outlined,
                    size: 14, color: AppTheme.cobalt),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    displayStage,
                    style: const TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.cobalt,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),

          // ── Destination Port & Warehouse Location ──────────────────────────
          Row(
            children: [
              Icon(Icons.location_on_outlined,
                  size: 14, color: AppTheme.textMutedOf(context)),
              const SizedBox(width: 6),
              Text(
                isArabic ? 'ميناء الوصول:' : 'POD:',
                style: TextStyle(
                  fontSize: 11.5,
                  color: AppTheme.textSecondaryOf(context),
                ),
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  pod,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── Gate Checklist (Conditions to unlock next stage) ───────────────
          Text(
            isArabic ? 'شروط فتح المرحلة القادمة:' : 'Gate Checklist:',
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: AppTheme.textSecondaryOf(context),
            ),
          ),
          const SizedBox(height: 5),
          _buildGateCheckItem(
            context,
            title: isArabic ? 'سداد الضرائب والرسوم (بيان 46)' : 'Form 46 Payment',
            isSatisfied: isPaid46,
          ),
          const SizedBox(height: 4),
          _buildGateCheckItem(
            context,
            title: isArabic ? 'صدور إذن التسليم الملاحي' : 'Delivery Order',
            isSatisfied: hasDeliveryOrder,
          ),
          const SizedBox(height: 4),
          _buildGateCheckItem(
            context,
            title: isArabic ? 'الإفراج الجمركي النهائي' : 'Customs Release',
            isSatisfied: isCustomsCleared,
          ),
          const SizedBox(height: 10),

          // ── Downstream Impact Feed ─────────────────────────────────────────
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 5),
            decoration: BoxDecoration(
              color: AppTheme.surfaceOf(context),
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(color: AppTheme.borderOf(context)),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.sync_alt_rounded,
                  size: 13,
                  color: AppTheme.cobalt,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    isArabic
                        ? 'الأثر اللاحق: تغذية محرك تكلفة الاستيراد بمصروفات البيان'
                        : 'Feed: Direct Landed Cost calculation feed',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w500,
                      color: AppTheme.textPrimaryOf(context),
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildGateCheckItem(
    BuildContext context, {
    required String title,
    required bool isSatisfied,
  }) {
    final statusColor = isSatisfied ? AppTheme.emerald : AppTheme.orange;
    final icon = isSatisfied
        ? Icons.check_circle_rounded
        : Icons.radio_button_unchecked_rounded;

    return Row(
      children: [
        Icon(icon, size: 13, color: statusColor),
        const SizedBox(width: 6),
        Expanded(
          child: Text(
            title,
            style: TextStyle(
              fontSize: 11,
              color: isSatisfied
                  ? AppTheme.textPrimaryOf(context)
                  : AppTheme.textSecondaryOf(context),
              decoration: isSatisfied ? TextDecoration.none : null,
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
        Text(
          isSatisfied
              ? (isArabic ? 'مكتمل' : 'Done')
              : (isArabic ? 'معلّق' : 'Pending'),
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.bold,
            color: statusColor,
          ),
        ),
      ],
    );
  }
}
