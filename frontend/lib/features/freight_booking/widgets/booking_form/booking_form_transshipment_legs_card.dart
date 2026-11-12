import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../../models/transshipment_leg_model.dart';
import 'booking_form_transshipment_leg_tile.dart';

/// Dynamic Multi-Leg Sailing Schedule Table and Summary Pill Bar.
class BookingFormTransshipmentLegsCard extends StatefulWidget {
  final List<TransshipmentLegModel> legs;
  final ValueChanged<List<TransshipmentLegModel>> onLegsChanged;
  final String polName;
  final String podName;

  const BookingFormTransshipmentLegsCard({
    super.key,
    required this.legs,
    required this.onLegsChanged,
    this.polName = '',
    this.podName = '',
  });

  @override
  State<BookingFormTransshipmentLegsCard> createState() => _BookingFormTransshipmentLegsCardState();
}

class _BookingFormTransshipmentLegsCardState extends State<BookingFormTransshipmentLegsCard> {
  int? _expandedIndex = 0;

  void _addLeg() {
    final nextSeq = widget.legs.length + 1;
    final legType = nextSeq == 1 ? 'mother_vessel' : (nextSeq == 2 ? 'connecting_vessel' : 'feeder_vessel');
    final fromPort = widget.legs.isNotEmpty ? widget.legs.last.toPort : widget.polName;
    final toPort = nextSeq == 1 ? '' : widget.podName;
    final newLeg = TransshipmentLegModel(
      legSequence: nextSeq,
      legType: legType,
      fromPort: fromPort,
      toPort: toPort,
      transitDays: 7,
      dwellWindowDays: nextSeq > 1 ? 2 : 0,
    );
    final updated = [...widget.legs, newLeg];
    widget.onLegsChanged(updated);
    setState(() => _expandedIndex = updated.length - 1);
  }

  void _deleteLeg(int index) {
    final updated = List<TransshipmentLegModel>.from(widget.legs)..removeAt(index);
    final reindexed = [
      for (int i = 0; i < updated.length; i++)
        updated[i].copyWith(
          legSequence: i + 1,
          legType: i == 0 ? 'mother_vessel' : (i == 1 ? 'connecting_vessel' : 'feeder_vessel'),
        ),
    ];
    widget.onLegsChanged(reindexed);
    if (_expandedIndex != null && _expandedIndex! >= reindexed.length) {
      setState(() => _expandedIndex = reindexed.isEmpty ? null : reindexed.length - 1);
    }
  }

  void _reorderLeg(int index, int delta) {
    final newIndex = index + delta;
    if (newIndex < 0 || newIndex >= widget.legs.length) return;
    final updated = List<TransshipmentLegModel>.from(widget.legs);
    final item = updated.removeAt(index);
    updated.insert(newIndex, item);
    final reindexed = [
      for (int i = 0; i < updated.length; i++)
        updated[i].copyWith(
          legSequence: i + 1,
          legType: i == 0 ? 'mother_vessel' : (i == 1 ? 'connecting_vessel' : 'feeder_vessel'),
        ),
    ];
    widget.onLegsChanged(reindexed);
    setState(() => _expandedIndex = newIndex);
  }

  void _updateLeg(int index, TransshipmentLegModel leg) {
    final updated = List<TransshipmentLegModel>.from(widget.legs);
    updated[index] = leg;
    widget.onLegsChanged(updated);
  }

  String _legTypeLabel(bool isAr, String type, int seq) {
    if (seq == 1 || type == 'mother_vessel') return isAr ? 'السفينة الرئيسية' : 'Mother Vessel';
    if (seq == 2 || type == 'connecting_vessel') return isAr ? 'السفينة الوسيطة' : 'Connecting Vessel';
    return isAr ? 'سفينة التغذية' : 'Feeder Vessel';
  }

  int get _totalTransitDays =>
      widget.legs.fold(0, (sum, l) => sum + l.transitDays + l.dwellWindowDays);

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final isAr = l.isArabic;

    return SelectionArea(
      child: CcFormSection(
        title: isAr ? 'جدول الإبحار ومراحل الترانزيت' : 'Multi-Leg Sailing Schedule & Transshipment',
        icon: Icons.alt_route_rounded,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildHeaderSummaryPillBar(context, isAr),
            const SizedBox(height: 12),
            if (widget.legs.isEmpty)
              Container(
                padding: const EdgeInsetsDirectional.all(16),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceOf(context),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppTheme.borderOf(context)),
                ),
                child: Center(
                  child: Text(
                    isAr ? 'لم تتم إضافة مراحل ترانزيت بعد' : 'No transshipment legs added yet',
                    style: TextStyle(color: AppTheme.textSecondaryOf(context), fontSize: 13),
                  ),
                ),
              )
            else
              for (int i = 0; i < widget.legs.length; i++) ...[
                BookingFormTransshipmentLegTile(
                  index: i,
                  leg: widget.legs[i],
                  isAr: isAr,
                  isExpanded: _expandedIndex == i,
                  legsCount: widget.legs.length,
                  label: _legTypeLabel(isAr, widget.legs[i].legType, widget.legs[i].legSequence),
                  onToggleExpanded: () => setState(() => _expandedIndex = _expandedIndex == i ? null : i),
                  onReorder: (delta) => _reorderLeg(i, delta),
                  onDelete: () => _deleteLeg(i),
                  onUpdate: (leg) => _updateLeg(i, leg),
                ),
                const SizedBox(height: 8),
              ],
            const SizedBox(height: 8),
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton(
                label: isAr ? 'إضافة مرحلة ترانزيت' : 'Add Transshipment Leg',
                icon: Icons.add_circle_outline,
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: _addLeg,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderSummaryPillBar(BuildContext context, bool isAr) {
    final hubs = [
      for (int i = 0; i < widget.legs.length - 1; i++)
        if (widget.legs[i].toPort.trim().isNotEmpty) widget.legs[i].toPort.trim(),
    ];
    final originPort = widget.legs.isNotEmpty && widget.legs.first.fromPort.isNotEmpty
        ? widget.legs.first.fromPort
        : (widget.polName.isNotEmpty ? widget.polName : (isAr ? 'ميناء الشحن' : 'POL'));
    final destinationPort = widget.legs.isNotEmpty && widget.legs.last.toPort.isNotEmpty
        ? widget.legs.last.toPort
        : (widget.podName.isNotEmpty ? widget.podName : (isAr ? 'ميناء الوصول' : 'POD'));

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppTheme.sorourSurfaceTint,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppTheme.sorourIceBlue),
      ),
      child: Wrap(
        spacing: 10,
        runSpacing: 8,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 6,
            runSpacing: 4,
            children: [
              const Icon(Icons.anchor_outlined, size: 16, color: AppTheme.sorourDeepBlue),
              Text(originPort, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12, color: AppTheme.sorourNavy)),
              const Icon(Icons.arrow_forward, size: 14, color: AppTheme.sorourDeepBlue),
              if (hubs.isNotEmpty) ...[
                Text(
                  '${isAr ? 'عبر:' : 'via:'} ${hubs.join(' • ')}',
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppTheme.sorourCobalt),
                ),
                const Icon(Icons.arrow_forward, size: 14, color: AppTheme.sorourDeepBlue),
              ],
              Text(destinationPort, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12, color: AppTheme.sorourNavy)),
            ],
          ),
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppTheme.cobaltBorder),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.timer_outlined, size: 13, color: AppTheme.sorourDeepBlue),
                const SizedBox(width: 4),
                Text(
                  isAr ? '$_totalTransitDays يوم إجمالي' : '$_totalTransitDays Total Days',
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: AppTheme.sorourDeepBlue),
                ),
              ],
            ),
          ),
          for (final leg in widget.legs)
            if (leg.serviceLoopCode.isNotEmpty || leg.vesselName.isNotEmpty)
              _buildLoopBadge(leg),
        ],
      ),
    );
  }

  Widget _buildLoopBadge(TransshipmentLegModel leg) {
    final isOrange = leg.legSequence % 2 != 0;
    final loopColor = isOrange ? AppTheme.wcagOrange : AppTheme.sorourDeepBlue;
    final bgColor = isOrange ? AppTheme.orangeLight : AppTheme.sorourSurfaceTint;
    final borderColor = isOrange ? AppTheme.orange : AppTheme.sorourIceBlue;

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: borderColor),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (leg.serviceLoopCode.isNotEmpty) ...[
            Text(leg.serviceLoopCode, style: TextStyle(fontWeight: FontWeight.w800, fontSize: 11, color: loopColor)),
            const SizedBox(width: 4),
          ],
          const Icon(Icons.directions_boat, size: 12, color: AppTheme.sorourDeepBlue),
          const SizedBox(width: 3),
          Text(
            leg.vesselName.isNotEmpty
                ? '${leg.vesselName}${leg.voyageNumber.isNotEmpty ? ' (${leg.voyageNumber})' : ''}'
                : leg.voyageNumber,
            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppTheme.sorourNavy),
          ),
        ],
      ),
    );
  }
}
