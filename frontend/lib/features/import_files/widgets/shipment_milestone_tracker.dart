import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/app_localizations_ar.dart';
import '../../../core/services/display_name_resolver.dart';
import '../../../core/theme/app_theme.dart';
import '../models/import_file_model.dart';
import 'milestone_tracker/milestone_knowledge_gate_card.dart';
import 'milestone_tracker/milestone_quick_facts_bar.dart';
import 'milestone_tracker/milestone_stepper_line.dart';
import 'milestone_tracker/smart_stage_skip_indicator.dart';

class ShipmentMilestoneTracker extends StatefulWidget {
  final ImportFileModel importFile;
  final double? totalCbm;
  final double? grossWeightKg;
  final String? shippingLine;
  final bool? hasAcousticAlert;
  final VoidCallback? onKnowledgeGateAcknowledged;

  const ShipmentMilestoneTracker({
    super.key,
    required this.importFile,
    this.totalCbm,
    this.grossWeightKg,
    this.shippingLine,
    this.hasAcousticAlert,
    this.onKnowledgeGateAcknowledged,
  });

  @override
  State<ShipmentMilestoneTracker> createState() => _ShipmentMilestoneTrackerState();
}

class _ShipmentMilestoneTrackerState extends State<ShipmentMilestoneTracker> {
  bool _isAcknowledged = false;
  bool _isAlertCollapsed = false;

  static const List<Map<String, dynamic>> _allPhases = [
    {'code': 'Phase 1', 'num': 1, 'name_ar': 'الجدوى والنولون', 'name_en': 'Feasibility & Freight', 'icon': Icons.architecture},
    {'code': 'Phase 2', 'num': 2, 'name_ar': 'الموافقة المالية', 'name_en': 'Financial Approval', 'icon': Icons.attach_money},
    {'code': 'Phase 3', 'num': 3, 'name_ar': 'المستندات و ACID', 'name_en': 'Docs & ACID', 'icon': Icons.description},
    {'code': 'Phase 4', 'num': 4, 'name_ar': 'حجز الشحنة', 'name_en': 'Shipment Booking', 'icon': Icons.directions_boat},
    {'code': 'Phase 5', 'num': 5, 'name_ar': 'الشحن و CargoX', 'name_en': 'CargoX & Shipping', 'icon': Icons.local_shipping},
    {'code': 'Phase 6', 'num': 6, 'name_ar': 'إقرار 46 جمرك', 'name_en': 'Customs Form 46', 'icon': Icons.assignment},
    {'code': 'Phase 7', 'num': 7, 'name_ar': 'التخليص والسداد', 'name_en': 'Clearance & Duties', 'icon': Icons.gavel},
    {'code': 'Phase 8', 'num': 8, 'name_ar': 'استلام المخازن', 'name_en': 'Warehouse GRN', 'icon': Icons.store},
    {'code': 'Phase 9', 'num': 9, 'name_ar': 'التسوية الشاملة', 'name_en': 'Landed Cost', 'icon': Icons.account_balance_wallet},
    {'code': 'Phase 10', 'num': 10, 'name_ar': 'إغلاق والأرشفة', 'name_en': 'Archive & Close', 'icon': Icons.archive},
  ];

  int _getCurrentPhaseIndex() {
    final importFile = widget.importFile;
    if (importFile.status == 'Closed' || importFile.progressPercent >= 100.0) {
      return 9; // Phase 10: Archive & Close
    }

    final fullText = '${importFile.currentModule} ${importFile.currentStage} ${importFile.nextAction}';

    // 1. Precise STEP code matching (STEP_01 to STEP_21)
    final stepMatch = RegExp(r'STEP_(\d{2})', caseSensitive: false).firstMatch(fullText);
    if (stepMatch != null) {
      final stepNum = int.tryParse(stepMatch.group(1) ?? '1') ?? 1;
      if (stepNum <= 3) return 0; // Phase 1: Feasibility & Freight
      if (stepNum == 4) return 1; // Phase 2: Financial Approval
      if (stepNum == 5) {
        if (SmartStageSkipIndicator.isStepSkipped(importFile.skippedStages, 'STEP_05') ||
            importFile.acidRequirement == 'EXEMPT_POSTAL' ||
            (importFile.acidNumber != null && importFile.acidNumber!.trim().isNotEmpty)) {
          return 3; // Phase 4: Shipment Booking
        }
        return 2; // Phase 3: Docs & ACID
      }
      if (stepNum == 6) return 3; // Phase 4: Shipment Booking
      if (stepNum >= 7 && stepNum <= 12) return 4; // Phase 5: CargoX & Shipping
      if (stepNum == 13) return 5; // Phase 6: Customs Form 46
      if (stepNum <= 18) return 6; // Phase 7: Clearance & Duties
      if (stepNum == 19) return 7; // Phase 8: Warehouse GRN
      if (stepNum == 20) return 8; // Phase 9: Landed Cost
      if (stepNum >= 21) return 9; // Phase 10: Archive & Close
    }

    // 2. Exact 10-phase code matching
    for (int i = _allPhases.length - 1; i >= 0; i--) {
      final code = _allPhases[i]['code'] as String;
      final pattern = RegExp(RegExp.escape(code) + r'(?!\d)');
      if (pattern.hasMatch(fullText)) {
        if ((i == 1 || i == 2) && importFile.acidNumber != null && importFile.acidNumber!.trim().isNotEmpty) {
          return 3;
        }
        return i;
      }
    }

    // 3. Canonical 9-Phase Lifecycle Board titles matching
    bool hasAny(List<String> terms) => terms.any(fullText.contains);
    if (hasAny(['Phase 9', 'Inbound Logistics', 'File Closure', 'Inbound & Final Closure', 'الاستلام المخزني والتسوية'])) {
      return 7;
    } else if (hasAny(['Phase 8', 'Port Operations', 'Customs Clearance', 'عمليات الميناء والتخليص', 'الميناء والتخليص'])) {
      return 6;
    } else if (hasAny(['Phase 7', 'Digital & Banking', 'التوثيق الرقمي والاعتماد البنكي'])) {
      return 4;
    } else if (hasAny(['Phase 6', 'Document Review Hub', 'مراجعة وتدقيق المستندات'])) {
      return 4;
    } else if (hasAny(['Phase 5', 'Active Tracking', 'Field Operations', 'التتبع الميداني والعمليات الحية'])) {
      return 4;
    } else if (hasAny(['Phase 4', 'Freight Booking', 'Booking & Doc Prep', 'حجز الشحن والتدقيق', 'حجز الشحن وتأكيد الخط'])) {
      return 3;
    } else if (hasAny(['Phase 3', 'Pre-Shipment Registration', 'التسجيل المسبق والتصاريح'])) {
      final hasAcid = importFile.acidNumber != null && importFile.acidNumber!.trim().isNotEmpty;
      return hasAcid ? 3 : 2;
    } else if (hasAny(['Phase 2', 'Budget & Financial Lock', 'Commercial & Budget Lock', 'Shipment Initiation', 'Approvals & ACID', 'الحجز المالي والتعاقد', 'المرحلة الثانية'])) {
      final hasAcid = importFile.acidNumber != null && importFile.acidNumber!.trim().isNotEmpty;
      return hasAcid ? 3 : 1;
    } else if (hasAny(['Phase 1', 'Planning & Studies', 'Pre-Shipment Planning', 'التخطيط ودراسة الشحن'])) {
      return 0;
    }

    // 4. Milestone Business Field Fallback Inference
    if (importFile.isCustomsReleased) return 7;
    if (importFile.form46No != null && importFile.form46No!.trim().isNotEmpty) return 6;
    if (importFile.form4No != null && importFile.form4No!.trim().isNotEmpty) return 5;
    if (importFile.acidNumber != null && importFile.acidNumber!.trim().isNotEmpty) return 3;
    if (importFile.swiftNo != null && importFile.swiftNo!.trim().isNotEmpty) return 2;

    return 0;
  }

  bool _isAcousticShipment() {
    if (widget.hasAcousticAlert != null) return widget.hasAcousticAlert!;
    final f = widget.importFile;
    final cat = (f.productCategory ?? '').toLowerCase();
    final name = (f.displayName).toLowerCase();
    return cat.contains('acoustic') ||
        cat.contains('أكوستيك') ||
        name.contains('acoustic') ||
        name.contains('أكوستيك');
  }

  String _formatNumberWithCommas(num val) {
    final parts = val.toString().split('.');
    final intPart = parts[0].replaceAllMapped(
      RegExp(r'(\d{1,3})(?=(\d{3})+(?!\d))'),
      (Match m) => '${m[1]},',
    );
    return parts.length > 1 ? '$intPart.${parts[1]}' : intPart;
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = (AppLocalizations.of(context) is AppLocalizationsAr) ||
        (Localizations.maybeLocaleOf(context)?.languageCode == 'ar');
    final activeIndex = _getCurrentPhaseIndex();
    final isClosed = widget.importFile.status == 'Closed';
    final shipmentTitle = DisplayNameResolver.resolveShipmentTitle(widget.importFile, isArabic: isArabic);
    final isDark = AppTheme.isDark(context);

    // Quick Facts Data Resolution
    double effectiveCbm = widget.totalCbm ?? 0.0;
    if (effectiveCbm <= 0 && widget.importFile.packingListsData.isNotEmpty) {
      effectiveCbm = widget.importFile.packingListsData.fold<double>(0.0, (s, p) => s + p.cbm);
    }
    final displayCbm = effectiveCbm > 0 ? '${effectiveCbm.toStringAsFixed(2)} m³' : '—';

    double effectiveWeight = widget.grossWeightKg ?? 0.0;
    if (effectiveWeight <= 0 && widget.importFile.packingListsData.isNotEmpty) {
      effectiveWeight = widget.importFile.packingListsData.fold<double>(0.0, (s, p) => s + p.grossWeightKg);
    }
    final weightText = _formatNumberWithCommas(effectiveWeight.toInt());
    final displayWeight = effectiveWeight > 0 ? (isArabic ? '$weightText كجم' : '$weightText kg') : '—';

    String displayLine = widget.shippingLine ?? '';
    if (displayLine.trim().isEmpty) {
      displayLine = widget.importFile.selectedScenario ?? '';
    }
    if (displayLine.trim().isEmpty) {
      displayLine = '—';
    }

    return SelectionArea(
      child: Card(
        elevation: 2,
        color: isDark ? AppTheme.darkCardBackground : AppTheme.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Header Row
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: AppTheme.cobalt.withValues(alpha: isDark ? 0.25 : 0.1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: const Icon(Icons.timeline, color: AppTheme.cobalt, size: 20),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isArabic
                              ? 'مخطط تتبع التقدم التشغيلي للشحنة: $shipmentTitle'
                              : 'Operational Progress Milestone: $shipmentTitle',
                          style: TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: 13.5,
                            color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Text(
                          isArabic
                              ? 'الشركة المستوردة: ${widget.importFile.companyName} | المورد: ${widget.importFile.supplierName}'
                              : 'Importing Company: ${widget.importFile.companyName} | Supplier: ${widget.importFile.supplierName}',
                          style: TextStyle(
                            fontSize: 11,
                            color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: BoxDecoration(
                      color: isClosed
                          ? (isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt)
                          : AppTheme.emerald.withValues(alpha: isDark ? 0.2 : 0.1),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(
                        color: isClosed
                            ? (isDark ? AppTheme.darkBorder : AppTheme.border)
                            : (isDark ? AppTheme.wcagEmerald : AppTheme.emerald),
                      ),
                    ),
                    child: Text(
                      isClosed
                          ? (isArabic ? 'مغلقة ومؤرشفة' : 'Closed & Archived')
                          : (isArabic ? 'نسبة الإنجاز: ${widget.importFile.progressPercent.toInt()}%' : 'Progress: ${widget.importFile.progressPercent.toInt()}%'),
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                        color: isClosed
                            ? (isDark ? AppTheme.darkTextMuted : AppTheme.textMuted)
                            : (isDark ? AppTheme.wcagEmerald : AppTheme.emerald),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // Mini Quick-Facts Bar (Capsule)
              MilestoneQuickFactsBar(
                displayCbm: displayCbm,
                displayWeight: displayWeight,
                displayLine: displayLine,
                isArabic: isArabic,
                isDark: isDark,
              ),

              // Skipped Stages Banner
              SmartStageSkipIndicator.banner(
                skippedStages: widget.importFile.skippedStages,
                isArabic: isArabic,
                isDark: isDark,
              ),

              // Stepper / Horizontal Progress Line
              MilestoneStepperLine(
                allPhases: _allPhases,
                activeIndex: activeIndex,
                isClosed: isClosed,
                skippedStages: widget.importFile.skippedStages,
                isArabic: isArabic,
                isDark: isDark,
              ),

              // Knowledge Gate Alert Card (Operational Alert)
              if (_isAcousticShipment()) ...[
                const SizedBox(height: 14),
                MilestoneKnowledgeGateCard(
                  isAcknowledged: _isAcknowledged,
                  isAlertCollapsed: _isAlertCollapsed,
                  onToggleCollapsed: () => setState(() => _isAlertCollapsed = !_isAlertCollapsed),
                  onAcknowledge: () {
                    setState(() => _isAcknowledged = true);
                    widget.onKnowledgeGateAcknowledged?.call();
                  },
                  isArabic: isArabic,
                  isDark: isDark,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
