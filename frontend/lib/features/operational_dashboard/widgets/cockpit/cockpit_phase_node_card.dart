import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../providers/operational_dashboard_provider.dart';
import 'cockpit_scope_selector_bar.dart';

/// Phase descriptor for the canonical 9-phase operational lifecycle flowchart.
class CockpitPhaseItem {
  final int id;
  final String code;
  final String titleAr;
  final String titleEn;
  final int stepCount;
  final IconData icon;

  const CockpitPhaseItem({
    required this.id,
    required this.code,
    required this.titleAr,
    required this.titleEn,
    required this.stepCount,
    required this.icon,
  });

  String localizedTitle(bool isArabic) => isArabic ? titleAr : titleEn;
}

/// Canonical 9 operational phases matching the 37 Egyptian import lifecycle steps.
const List<CockpitPhaseItem> kCanonical9Phases = [
  CockpitPhaseItem(
    id: 1,
    code: 'P1',
    titleAr: 'التخطيط ودراسة الشحن',
    titleEn: 'Planning & Freight',
    stepCount: 4,
    icon: Icons.analytics_outlined,
  ),
  CockpitPhaseItem(
    id: 2,
    code: 'P2',
    titleAr: 'الاعتماد والتعاقد المالي',
    titleEn: 'Finance & Contracts',
    stepCount: 4,
    icon: Icons.account_balance_wallet_outlined,
  ),
  CockpitPhaseItem(
    id: 3,
    code: 'P3',
    titleAr: 'التسجيل المسبق والتصاريح',
    titleEn: 'Pre-Registration & CargoX',
    stepCount: 4,
    icon: Icons.description_outlined,
  ),
  CockpitPhaseItem(
    id: 4,
    code: 'P4',
    titleAr: 'حجز الشحن والخط الملاحي',
    titleEn: 'Carrier Booking & Freight',
    stepCount: 4,
    icon: Icons.directions_boat_outlined,
  ),
  CockpitPhaseItem(
    id: 5,
    code: 'P5',
    titleAr: 'التتبع والإبحار المباشر',
    titleEn: 'Ocean Tracking & Telemetry',
    stepCount: 4,
    icon: Icons.sailing_outlined,
  ),
  CockpitPhaseItem(
    id: 6,
    code: 'P6',
    titleAr: 'مراجعة وتدقيق المستندات',
    titleEn: 'Incoming Document Audit',
    stepCount: 4,
    icon: Icons.assignment_outlined,
  ),
  CockpitPhaseItem(
    id: 7,
    code: 'P7',
    titleAr: 'التوثيق والاعتماد البنكي',
    titleEn: 'Bank Endorsement & Form 4',
    stepCount: 4,
    icon: Icons.verified_user_outlined,
  ),
  CockpitPhaseItem(
    id: 8,
    code: 'P8',
    titleAr: 'العمليات والتخليص الجمركي',
    titleEn: 'Port Operations & Customs 46',
    stepCount: 5,
    icon: Icons.security_outlined,
  ),
  CockpitPhaseItem(
    id: 9,
    code: 'P9',
    titleAr: 'النقل الداخلي وإغلاق الملف',
    titleEn: 'Inland Logistics & Closure',
    stepCount: 4,
    icon: Icons.warehouse_outlined,
  ),
];

/// Dedicated modular component rendering a single phase node in the GPS ribbon.
class CockpitPhaseNodeCard extends StatelessWidget {
  final CockpitPhaseItem phase;
  final CockpitScope scope;
  final ImportFileModel? focusedShipment;
  final int? selectedProjectId;
  final List<ImportFileModel> allShipments;
  final String? selectedPhase;
  final OperationalDashboardNotifier notifier;
  final bool isDark;
  final bool isArabic;

  const CockpitPhaseNodeCard({
    super.key,
    required this.phase,
    required this.scope,
    required this.focusedShipment,
    required this.selectedProjectId,
    required this.allShipments,
    required this.selectedPhase,
    required this.notifier,
    required this.isDark,
    required this.isArabic,
  });

  @override
  Widget build(BuildContext context) {
    if (scope == CockpitScope.focusedShipment && focusedShipment != null) {
      return _buildFocusedShipmentNode();
    }
    return _buildGlobalFleetNode();
  }

  Widget _buildFocusedShipmentNode() {
    final shipment = focusedShipment!;
    final currentPhase = shipment.currentPhaseId ?? 1;
    final isCompleted = phase.id < currentPhase;
    final isCurrent = phase.id == currentPhase;
    final warning = _getPhaseWarning(shipment, phase.id);

    final Color nodeColor = warning != null
        ? AppTheme.crimson
        : (isCompleted
            ? AppTheme.emerald
            : (isCurrent
                ? AppTheme.cobalt
                : (isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted)));

    final IconData statusIcon = warning != null
        ? Icons.warning_amber_rounded
        : (isCompleted
            ? Icons.check_circle_rounded
            : (isCurrent ? Icons.radio_button_checked_rounded : Icons.circle_outlined));

    final String statusLabel = warning ??
        (isCompleted
            ? (isArabic ? 'مكتملة' : 'Completed')
            : (isCurrent
                ? (isArabic ? 'نشطة حالياً' : 'Active Now')
                : (isArabic ? 'قادمة' : 'Upcoming')));

    final bgColor = isCurrent
        ? nodeColor.withValues(alpha: isDark ? 0.22 : 0.10)
        : (isCompleted
            ? AppTheme.emerald.withValues(alpha: isDark ? 0.12 : 0.06)
            : (isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt));

    final borderColor = isCurrent
        ? nodeColor
        : (isCompleted ? AppTheme.emerald : (isDark ? AppTheme.darkBorder : AppTheme.border));

    return Container(
      width: 142,
      constraints: const BoxConstraints(minHeight: 82),
      padding: const EdgeInsetsDirectional.fromSTEB(8, 6, 8, 6),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: borderColor, width: isCurrent ? 2 : 1),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                phase.code,
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: nodeColor),
              ),
              Icon(statusIcon, size: 14, color: nodeColor),
            ],
          ),
          const SizedBox(height: 3),
          Flexible(
            child: Text(
              phase.localizedTitle(isArabic),
              maxLines: 2,
              softWrap: true,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 11.0,
                height: 1.15,
                fontWeight: isCurrent ? FontWeight.bold : FontWeight.w600,
                color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
              ),
            ),
          ),
          const SizedBox(height: 3),
          Text(
            statusLabel,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontSize: 11.0,
              fontWeight: isCurrent || warning != null ? FontWeight.bold : FontWeight.normal,
              color: nodeColor,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildGlobalFleetNode() {
    final relevantShipments = scope == CockpitScope.projectScope && selectedProjectId != null
        ? allShipments.where((s) => s.projectIds.contains(selectedProjectId)).toList()
        : allShipments;
    final count = relevantShipments.where((s) => (s.currentPhaseId ?? 1) == phase.id).length;
    final isSelected = selectedPhase == 'Phase ${phase.id}' || selectedPhase == phase.code;

    return InkWell(
      onTap: () => notifier.togglePhase('Phase ${phase.id}'),
      borderRadius: BorderRadius.circular(8),
      child: Container(
        width: 142,
        constraints: const BoxConstraints(minHeight: 82),
        padding: const EdgeInsetsDirectional.fromSTEB(8, 6, 8, 6),
        decoration: BoxDecoration(
          color: isSelected
              ? AppTheme.cobalt.withValues(alpha: isDark ? 0.22 : 0.10)
              : (isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: isSelected ? AppTheme.cobalt : (isDark ? AppTheme.darkBorder : AppTheme.border),
            width: isSelected ? 2 : 1,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  phase.code,
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.bold,
                    color: isSelected
                        ? AppTheme.cobalt
                        : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                  ),
                ),
                Icon(
                  phase.icon,
                  size: 14,
                  color: isSelected
                      ? AppTheme.cobalt
                      : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                ),
              ],
            ),
            const SizedBox(height: 3),
            Flexible(
              child: Text(
                phase.localizedTitle(isArabic),
                maxLines: 2,
                softWrap: true,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11.0,
                  height: 1.15,
                  fontWeight: isSelected ? FontWeight.bold : FontWeight.w600,
                  color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
                ),
              ),
            ),
            const SizedBox(height: 3),
            Container(
              padding: const EdgeInsetsDirectional.fromSTEB(6, 1, 6, 1),
              decoration: BoxDecoration(
                color: count > 0
                    ? AppTheme.cobalt.withValues(alpha: 0.15)
                    : (isDark ? AppTheme.darkBorder : AppTheme.border),
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(
                '\u200E$count\u200F ${isArabic ? 'شحنة' : 'Shipments'}',
                style: TextStyle(
                  fontSize: 11.0,
                  fontWeight: count > 0 ? FontWeight.bold : FontWeight.normal,
                  color: count > 0
                      ? AppTheme.cobalt
                      : (isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  String? _getPhaseWarning(ImportFileModel shipment, int phaseId) {
    if (phaseId == 3) {
      if (shipment.acidExpiryDate != null) {
        final expiry = DateTime.tryParse(shipment.acidExpiryDate!);
        if (expiry != null && expiry.difference(DateTime.now()).inDays <= 14) {
          return isArabic ? 'تحذير صلاحية ACID' : 'ACID Expiry Warning';
        }
      }
      if (shipment.acidRequirement == 'Required' &&
          (shipment.acidNumber == null || shipment.acidNumber!.isEmpty)) {
        return isArabic ? 'مطلوب استخراج ACID' : 'ACID Required';
      }
    }
    if (phaseId == 5 || phaseId == 7 || phaseId == 8) {
      if (shipment.targetFreeDays != null && shipment.targetFreeDays! <= 3) {
        return isArabic ? 'تحذير فترة السماح' : 'Free Days Warning';
      }
      if (shipment.clearanceInvoicesStatus == 'Late') {
        return isArabic ? 'غرامات تأخير' : 'Demurrage Incurred';
      }
    }
    return null;
  }
}
