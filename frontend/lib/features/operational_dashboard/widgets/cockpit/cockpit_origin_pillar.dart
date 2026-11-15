import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../../import_files/models/import_file_model.dart';

/// 📍 Pillar 1: "من أين؟" (Origin & History)
///
/// Displays origin details, supplier name, port of loading, PO/BL codes,
/// and completed milestones progress.
class CockpitOriginPillar extends StatelessWidget {
  final ImportFileModel shipment;
  final bool isArabic;

  const CockpitOriginPillar({
    super.key,
    required this.shipment,
    this.isArabic = true,
  });

  int _calculateCompletedMilestones() {
    if (shipment.status == 'Closed' || shipment.progressPercent >= 100.0) {
      return 10;
    }
    final pct = shipment.progressPercent.clamp(0.0, 100.0);
    final count = (pct / 10.0).floor();
    return count.clamp(0, 9);
  }

  @override
  Widget build(BuildContext context) {
    final completedCount = _calculateCompletedMilestones();
    final poCode = shipment.poNumber?.trim().isNotEmpty == true
        ? shipment.poNumber!.trim()
        : (isArabic ? 'بدون أمر شراء' : 'No Purchase Order');
    final blCode = shipment.blNumber?.trim().isNotEmpty == true
        ? shipment.blNumber!.trim()
        : (isArabic ? 'بدون بوليصة شحن' : 'No Bill of Lading');
    final pol = shipment.portOfLoading?.trim().isNotEmpty == true
        ? shipment.portOfLoading!.trim()
        : (isArabic ? 'ميناء الشحن غير محدد' : 'POL Undefined');
    final openingDate = shipment.fileOpeningDate?.trim().isNotEmpty == true
        ? shipment.fileOpeningDate!.trim()
        : (isArabic ? 'تاريخ غير مسجل' : 'Date Not Recorded');
    final supplier = shipment.supplierName.trim().isNotEmpty
        ? shipment.supplierName.trim()
        : (isArabic ? 'مورد غير محدد' : 'Supplier Undefined');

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
                  Icons.explore_outlined,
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
                      isArabic ? 'من أين؟' : 'Where from?',
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                        color: AppTheme.cobalt,
                      ),
                    ),
                    Text(
                      isArabic ? 'المنشأ وتاريخ البداية' : 'Origin & History',
                      style: TextStyle(
                        fontSize: 11,
                        color: AppTheme.textSecondaryOf(context),
                      ),
                    ),
                  ],
                ),
              ),
              // Milestone Counter Badge
              Container(
                padding: const EdgeInsetsDirectional.symmetric(
                  horizontal: 8,
                  vertical: 3,
                ),
                decoration: BoxDecoration(
                  color: AppTheme.emeraldLight,
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  border: Border.all(color: AppTheme.emeraldBorder),
                ),
                child: Text(
                  isArabic
                      ? '$completedCount / 10 مكتملة'
                      : '$completedCount / 10 Done',
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.emerald,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // ── Supplier Row ───────────────────────────────────────────────────
          _buildInfoRow(
            context,
            icon: Icons.business_outlined,
            title: isArabic ? 'المورد المعتمد' : 'Supplier',
            value: supplier,
            isPrimary: true,
          ),
          const SizedBox(height: 6),

          // ── POL & Origin Row ───────────────────────────────────────────────
          _buildInfoRow(
            context,
            icon: Icons.sailing_outlined,
            title: isArabic ? 'ميناء الشحن' : 'Port of Loading',
            value: pol,
          ),
          const SizedBox(height: 6),

          // ── PO Code & Date Row ─────────────────────────────────────────────
          _buildInfoRow(
            context,
            icon: Icons.calendar_today_outlined,
            title: isArabic ? 'تاريخ فتح الملف' : 'Opening Date',
            value: openingDate,
          ),
          const SizedBox(height: 10),

          // ── Copyable Badges (PO & BL) ──────────────────────────────────────
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              _buildCopyBadge(
                context,
                label: isArabic ? 'أمر الشراء' : 'PO',
                value: poCode,
                copyToast: isArabic
                    ? 'تم نسخ رقم أمر الشراء'
                    : 'PO number copied',
              ),
              _buildCopyBadge(
                context,
                label: isArabic ? 'بوليصة الشحن' : 'B/L',
                value: blCode,
                copyToast: isArabic
                    ? 'تم نسخ رقم بوليصة الشحن'
                    : 'B/L number copied',
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildInfoRow(
    BuildContext context, {
    required IconData icon,
    required String title,
    required String value,
    bool isPrimary = false,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 14, color: AppTheme.textMutedOf(context)),
        const SizedBox(width: 6),
        Text(
          '$title: ',
          style: TextStyle(
            fontSize: 11.5,
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: isPrimary ? FontWeight.bold : FontWeight.w600,
              color: isPrimary
                  ? AppTheme.textPrimaryOf(context)
                  : AppTheme.textSecondaryOf(context),
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }

  Widget _buildCopyBadge(
    BuildContext context, {
    required String label,
    required String value,
    required String copyToast,
  }) {
    return InkWell(
      onTap: () => CopyHelper.copy(context, value, customMessage: copyToast),
      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          border: Border.all(color: AppTheme.borderOf(context)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              '$label: ',
              style: TextStyle(
                fontSize: 11,
                color: AppTheme.textSecondaryOf(context),
              ),
            ),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 110),
              child: Text(
                value,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.textPrimaryOf(context),
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            const SizedBox(width: 4),
            const Icon(
              Icons.copy_rounded,
              size: 11,
              color: AppTheme.cobalt,
            ),
          ],
        ),
      ),
    );
  }
}
