import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';

/// Milestone status type for container track & trace movements.
enum ContainerMilestoneType {
  completed(AppTheme.emerald, Icons.check_circle_rounded),
  current(AppTheme.cobalt, Icons.radio_button_checked),
  transshipment(AppTheme.orange, Icons.swap_horiz_rounded),
  planned(null, Icons.schedule_rounded);

  final Color? _baseColor;
  final IconData icon;
  const ContainerMilestoneType(this._baseColor, this.icon);

  Color colorOf(BuildContext context) =>
      _baseColor ?? AppTheme.textSecondaryOf(context);
}

/// Data class representing an individual track & trace movement milestone.
class ContainerTrackMilestone {
  final String date, location, description;
  final String? vesselVoyage, facilityTerminal;
  final ContainerMilestoneType type;
  final bool isLatest, isDestination;

  const ContainerTrackMilestone({
    required this.date,
    required this.location,
    required this.description,
    this.vesselVoyage,
    this.facilityTerminal,
    this.type = ContainerMilestoneType.completed,
    this.isLatest = false,
    this.isDestination = false,
  });

  factory ContainerTrackMilestone.fromJson(Map<String, dynamic> json) => ContainerTrackMilestone(
    date: json['date'] as String? ?? '',
    location: json['location'] as String? ?? '',
    description: json['description'] as String? ?? '',
    vesselVoyage: json['vessel_voyage'] as String?,
    facilityTerminal: json['facility_terminal'] as String?,
    type: switch ((json['type'] ?? json['status'] ?? '').toString().toLowerCase()) {
      'current' => ContainerMilestoneType.current,
      'transshipment' => ContainerMilestoneType.transshipment,
      'planned' => ContainerMilestoneType.planned,
      _ => ContainerMilestoneType.completed,
    },
    isLatest: json['is_latest'] as bool? ?? false,
    isDestination: json['is_destination'] as bool? ?? false,
  );

  /// Default specimen milestones matching logistics tracking blueprint.
  static List<ContainerTrackMilestone> sampleMilestones() => const [
    ContainerTrackMilestone(date: '25/10/2026', location: 'Alexandria Dekheila, EG', description: 'Estimated Time of Arrival', facilityTerminal: 'Dekheila Container Terminal', vesselVoyage: 'MSC VITA NL638A', type: ContainerMilestoneType.planned, isDestination: true),
    ContainerTrackMilestone(date: '21/10/2026', location: 'Antwerp, BE', description: 'Full Transshipment Loaded', facilityTerminal: 'Mpet Deurganck Terminal', vesselVoyage: 'MSC VITA NL638A', type: ContainerMilestoneType.current, isLatest: true),
    ContainerTrackMilestone(date: '18/10/2026', location: 'Antwerp, BE', description: 'Full Transshipment Discharged', facilityTerminal: 'Mpet Deurganck Terminal', vesselVoyage: 'CONTSHIP TOP RG640R', type: ContainerMilestoneType.transshipment),
    ContainerTrackMilestone(date: '14/10/2026', location: 'Grangemouth, GB', description: 'Export Loaded on Vessel', facilityTerminal: 'Grangemouth Terminal', vesselVoyage: 'CONTSHIP TOP RG640R', type: ContainerMilestoneType.completed),
  ];

  /// Multi-leg specimen milestones matching 3-Leg Journey:
  static List<ContainerTrackMilestone> sampleMultiLegMilestones() => const [
    ContainerTrackMilestone(date: '15/12/2026', location: 'Alexandria (EGALY)', description: 'Estimated Time of Arrival', facilityTerminal: 'Alexandria Container Terminal', vesselVoyage: 'PAN GG', type: ContainerMilestoneType.planned, isDestination: true),
    ContainerTrackMilestone(date: '14/12/2026', location: 'Port Said (EGPSD)', description: 'Full Transshipment Loaded', facilityTerminal: 'SCCT Port Said Terminal', vesselVoyage: 'PAN GG', type: ContainerMilestoneType.current, isLatest: true),
    ContainerTrackMilestone(date: '10/12/2026', location: 'Port Said (EGPSD)', description: 'Full Transshipment Discharged', facilityTerminal: 'SCCT Port Said Terminal', vesselVoyage: 'MAERSK WAKAYAMA EM1', type: ContainerMilestoneType.transshipment),
    ContainerTrackMilestone(date: '09/12/2026', location: 'Piraeus (GRPIR)', description: 'Full Transshipment Loaded', facilityTerminal: 'Piraeus Container Terminal', vesselVoyage: 'MAERSK WAKAYAMA EM1', type: ContainerMilestoneType.transshipment),
    ContainerTrackMilestone(date: '28/11/2026', location: 'Piraeus (GRPIR)', description: 'Full Transshipment Discharged', facilityTerminal: 'Piraeus Container Terminal', vesselVoyage: 'TRAIGUEN EMX', type: ContainerMilestoneType.transshipment),
    ContainerTrackMilestone(date: '21/11/2026', location: 'Antwerp (BEANR)', description: 'Export Loaded on Vessel', facilityTerminal: 'Antwerp Gateway', vesselVoyage: 'TRAIGUEN EMX', type: ContainerMilestoneType.completed),
  ];
}

/// 🚢 Interactive Vertical Connected Node Timeline Widget for Container Track & Trace.
///
/// Complies with strict ERP guidelines:
/// - < 400 lines ceiling (strictly 220-300 lines)
/// - Zero ad-hoc colors, pure [AppTheme] design tokens
/// - [SelectionArea] enabled for desktop mouse selection
/// - Directional layout with [EdgeInsetsDirectional]
/// - Pure single-locale view without bilingual stacking
class ContainerTrackTraceTimelineWidget extends StatefulWidget {
  final List<ContainerTrackMilestone> milestones;
  final String? containerNumber, blNumber;
  final VoidCallback? onAddMilestone;
  final bool initiallyExpanded;

  const ContainerTrackTraceTimelineWidget({
    super.key,
    required this.milestones,
    this.containerNumber,
    this.blNumber,
    this.onAddMilestone,
    this.initiallyExpanded = false,
  });

  /// Factory creating widget populated with logistics specimen demo data.
  factory ContainerTrackTraceTimelineWidget.sample({
    Key? key,
    String? containerNumber,
    String? blNumber,
    VoidCallback? onAddMilestone,
    bool initiallyExpanded = false,
  }) => ContainerTrackTraceTimelineWidget(
    key: key,
    milestones: ContainerTrackMilestone.sampleMilestones(),
    containerNumber: containerNumber ?? 'MSCU9876543',
    blNumber: blNumber ?? 'MEDUST123456',
    onAddMilestone: onAddMilestone,
    initiallyExpanded: initiallyExpanded,
  );

  @override
  State<ContainerTrackTraceTimelineWidget> createState() =>
      _ContainerTrackTraceTimelineWidgetState();
}

class _ContainerTrackTraceTimelineWidgetState
    extends State<ContainerTrackTraceTimelineWidget> {
  late bool _isExpanded;

  @override
  void initState() {
    super.initState();
    _isExpanded = widget.initiallyExpanded;
  }

  List<ContainerTrackMilestone> get _visibleMilestones {
    if (_isExpanded || widget.milestones.length <= 2) return widget.milestones;
    final latest = widget.milestones.firstWhere(
      (m) => m.isLatest || m.type == ContainerMilestoneType.current,
      orElse: () => widget.milestones.first,
    );
    final destination = widget.milestones.lastWhere(
      (m) => m.isDestination || m.type == ContainerMilestoneType.planned,
      orElse: () => widget.milestones.last,
    );
    if (identical(latest, destination)) return [latest];
    final idxLatest = widget.milestones.indexOf(latest);
    final idxDest = widget.milestones.indexOf(destination);
    return idxLatest <= idxDest ? [latest, destination] : [destination, latest];
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = context.l10n.isArabic;
    if (widget.milestones.isEmpty) return _buildEmptyState(context, isArabic);

    return SelectionArea(
      child: Container(
        decoration: AppTheme.cardDecorationOf(context),
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _buildHeader(context, isArabic),
            const SizedBox(height: 12),
            Divider(height: 1, thickness: 1, color: AppTheme.borderOf(context)),
            const SizedBox(height: 14),
            _buildTimeline(context, isArabic),
          ],
        ),
      ),
    );
  }

  Widget _buildEmptyState(BuildContext context, bool isArabic) => SelectionArea(
    child: Container(
      decoration: AppTheme.cardDecorationOf(context),
      padding: const EdgeInsetsDirectional.all(24),
      child: AppEmptyState(
        icon: Icons.alt_route_rounded,
        message: isArabic ? 'لا توجد حركات ميدانية مسجلة لهذه الحاوية' : 'No field movements recorded for this container',
        subtitle: isArabic ? 'سجل أول محطة تتبع لبدء التايم لاين الرأسي المترابط' : 'Record the first movement milestone to initialize vertical tracking',
        actionLabel: widget.onAddMilestone != null ? (isArabic ? 'تسجيل حركة جديدة' : 'Record Movement') : null,
        onAction: widget.onAddMilestone,
      ),
    ),
  );

  Widget _buildHeader(BuildContext context, bool isArabic) {
    final title = isArabic ? 'سجل الحركات الميدانية والتايم لاين الرأسي' : 'Field Movements & Vertical Timeline';
    final textSec = AppTheme.textSecondaryOf(context);
    final textPri = AppTheme.textPrimaryOf(context);

    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.all(8),
          decoration: BoxDecoration(color: AppTheme.cobalt.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(8)),
          child: const Icon(Icons.timeline_rounded, color: AppTheme.cobalt, size: 20),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: textPri)),
              if (widget.containerNumber != null || widget.blNumber != null)
                Padding(
                  padding: const EdgeInsetsDirectional.only(top: 2),
                  child: Row(
                    children: [
                      if (widget.containerNumber != null) ...[
                        Text(isArabic ? 'الحاوية: ' : 'Container: ', style: TextStyle(fontSize: 11, color: textSec)),
                        LtrText(widget.containerNumber!, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
                      ],
                      if (widget.containerNumber != null && widget.blNumber != null)
                        Text(' • ', style: TextStyle(fontSize: 11, color: AppTheme.borderOf(context))),
                      if (widget.blNumber != null) ...[
                        Text(isArabic ? 'بوليصة: ' : 'B/L: ', style: TextStyle(fontSize: 11, color: textSec)),
                        LtrText(widget.blNumber!, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: textPri)),
                      ],
                    ],
                  ),
                ),
            ],
          ),
        ),
        if (widget.milestones.length > 2)
          AppButton(
            label: _isExpanded ? (isArabic ? '- أحدث حركة فقط' : '- Latest Only') : (isArabic ? '+ عرض كافة المحطات' : '+ Show All'),
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: () => setState(() => _isExpanded = !_isExpanded),
          ),
      ],
    );
  }

  Widget _buildTimeline(BuildContext context, bool isArabic) {
    final visible = _visibleMilestones;
    final showBridge = !_isExpanded && widget.milestones.length > 2 && visible.length == 2;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (int i = 0; i < visible.length; i++) ...[
          _buildTimelineNode(
            context,
            milestone: visible[i],
            isLast: i == visible.length - 1 && !showBridge,
            isArabic: isArabic,
          ),
          if (showBridge && i == 0) _buildIntermediateSkippedBridge(context, isArabic),
        ],
      ],
    );
  }

  Widget _timelineRow({required Widget date, required Widget connector, required Widget content, double bottomPadding = 18}) {
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(width: 90, child: Padding(padding: const EdgeInsetsDirectional.only(top: 2, end: 12), child: date)),
          SizedBox(width: 24, child: connector),
          const SizedBox(width: 14),
          Expanded(child: Padding(padding: EdgeInsetsDirectional.only(bottom: bottomPadding), child: content)),
        ],
      ),
    );
  }

  Widget _buildTimelineNode(
    BuildContext context, {
    required ContainerTrackMilestone milestone,
    required bool isLast,
    required bool isArabic,
  }) {
    final color = milestone.type.colorOf(context);
    final textSec = AppTheme.textSecondaryOf(context);
    final textPri = AppTheme.textPrimaryOf(context);

    return _timelineRow(
      date: LtrText(milestone.date, style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: textPri)),
      bottomPadding: isLast ? 0 : 18,
      connector: Column(
        children: [
          Container(
            width: 24, height: 24,
            decoration: BoxDecoration(shape: BoxShape.circle, color: color.withValues(alpha: 0.12), border: Border.all(color: color, width: 2)),
            child: Icon(milestone.type.icon, size: 13, color: color),
          ),
          if (!isLast) Expanded(child: Container(width: 2, color: AppTheme.borderOf(context))),
        ],
      ),
      content: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(milestone.description, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: textPri))),
              if (milestone.isLatest || milestone.type == ContainerMilestoneType.current) ...[
                const SizedBox(width: 8),
                AppStatusBadge(label: isArabic ? 'أحدث حركة' : 'Latest Move', severity: AppSeverity.info, size: AppStatusBadgeSize.small),
              ],
            ],
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 12, runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (milestone.location.isNotEmpty)
                _metaItem(Icons.place_outlined, Text(milestone.location, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: textPri)), textSec),
              if (milestone.facilityTerminal != null && milestone.facilityTerminal!.isNotEmpty)
                _metaItem(Icons.warehouse_outlined, Text(milestone.facilityTerminal!, style: TextStyle(fontSize: 12, color: textSec)), textSec),
              if (milestone.vesselVoyage != null && milestone.vesselVoyage!.isNotEmpty)
                _metaItem(Icons.directions_boat_outlined, LtrText(milestone.vesselVoyage!, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cobalt)), AppTheme.cobalt),
            ],
          ),
        ],
      ),
    );
  }

  Widget _metaItem(IconData icon, Widget text, Color color) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [Icon(icon, size: 14, color: color), const SizedBox(width: 4), text],
  );

  Widget _buildIntermediateSkippedBridge(BuildContext context, bool isArabic) {
    final skippedCount = widget.milestones.length - 2;
    return _timelineRow(
      date: const SizedBox.shrink(),
      bottomPadding: 12,
      connector: Column(
        children: [
          Container(width: 2, height: 10, color: AppTheme.borderOf(context)),
          Container(
            width: 14, height: 14,
            decoration: BoxDecoration(shape: BoxShape.circle, color: AppTheme.surfaceAltOf(context), border: Border.all(color: AppTheme.borderOf(context), width: 1.5)),
            child: Icon(Icons.more_horiz_rounded, size: 10, color: AppTheme.textSecondaryOf(context)),
          ),
          Expanded(child: Container(width: 2, color: AppTheme.borderOf(context))),
        ],
      ),
      content: InkWell(
        onTap: () => setState(() => _isExpanded = true),
        borderRadius: BorderRadius.circular(6),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(color: AppTheme.surfaceAltOf(context), borderRadius: BorderRadius.circular(10), border: Border.all(color: AppTheme.borderOf(context))),
              child: Text(
                isArabic ? '+ $skippedCount محطات ترانزيت وسيطة' : '+ $skippedCount intermediate transit stops',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.cobalt),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
