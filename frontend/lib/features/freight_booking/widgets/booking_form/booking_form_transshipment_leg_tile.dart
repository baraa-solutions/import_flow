import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_date_picker_field.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../../models/transshipment_leg_model.dart';

/// Single expandable leg card tile for the transshipment legs form.
class BookingFormTransshipmentLegTile extends StatelessWidget {
  final int index;
  final TransshipmentLegModel leg;
  final bool isAr;
  final bool isExpanded;
  final int legsCount;
  final String label;
  final VoidCallback onToggleExpanded;
  final void Function(int delta) onReorder;
  final VoidCallback onDelete;
  final void Function(TransshipmentLegModel updatedLeg) onUpdate;

  const BookingFormTransshipmentLegTile({
    super.key,
    required this.index,
    required this.leg,
    required this.isAr,
    required this.isExpanded,
    required this.legsCount,
    required this.label,
    required this.onToggleExpanded,
    required this.onReorder,
    required this.onDelete,
    required this.onUpdate,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: AppTheme.surfaceOf(context),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isExpanded ? AppTheme.sorourCobalt : AppTheme.borderOf(context),
        ),
      ),
      child: Column(
        children: [
          InkWell(
            onTap: onToggleExpanded,
            borderRadius: BorderRadius.circular(8),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 12, vertical: 8),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 12,
                    backgroundColor: AppTheme.sorourDeepBlue,
                    child: Text(
                      '${leg.legSequence}',
                      style: const TextStyle(fontSize: 11, color: AppTheme.white, fontWeight: FontWeight.bold),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(label, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5, color: AppTheme.sorourNavy)),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      '${leg.fromPort.isEmpty ? 'POL' : leg.fromPort} ➔ ${leg.toPort.isEmpty ? 'POD' : leg.toPort}'
                      '${leg.vesselName.isNotEmpty ? ' • ${leg.vesselName}' : ''}',
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, color: AppTheme.textSecondaryOf(context)),
                    ),
                  ),
                  if (leg.transitDays > 0)
                    Text('${leg.transitDays}d', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.sorourSky)),
                  const SizedBox(width: 4),
                  if (index > 0)
                    IconButton(
                      icon: const Icon(Icons.arrow_upward, size: 16),
                      visualDensity: VisualDensity.compact,
                      tooltip: isAr ? 'تحريك للأعلى' : 'Move up',
                      onPressed: () => onReorder(-1),
                    ),
                  if (index < legsCount - 1)
                    IconButton(
                      icon: const Icon(Icons.arrow_downward, size: 16),
                      visualDensity: VisualDensity.compact,
                      tooltip: isAr ? 'تحريك للأسفل' : 'Move down',
                      onPressed: () => onReorder(1),
                    ),
                  IconButton(
                    icon: const Icon(Icons.delete_outline, size: 18, color: AppTheme.crimson),
                    visualDensity: VisualDensity.compact,
                    tooltip: isAr ? 'حذف المرحلة' : 'Delete leg',
                    onPressed: onDelete,
                  ),
                  Icon(isExpanded ? Icons.expand_less : Icons.expand_more, size: 20, color: AppTheme.textSecondaryOf(context)),
                ],
              ),
            ),
          ),
          if (isExpanded)
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(12, 0, 12, 12),
              child: Column(
                children: [
                  const Divider(height: 1),
                  const SizedBox(height: 10),
                  CcFieldRow(
                    children: [
                      CcField(
                        label: isAr ? 'ميناء الانطلاق' : 'From Port',
                        child: TextFormField(
                          initialValue: leg.fromPort,
                          decoration: ccInputDecoration(hint: isAr ? 'أدخل ميناء الانطلاق' : 'Enter departure port'),
                          onChanged: (v) => onUpdate(leg.copyWith(fromPort: v)),
                        ),
                      ),
                      CcField(
                        label: isAr ? 'ميناء الوصول' : 'To Port',
                        child: TextFormField(
                          initialValue: leg.toPort,
                          decoration: ccInputDecoration(hint: isAr ? 'أدخل ميناء الوصول' : 'Enter arrival port'),
                          onChanged: (v) => onUpdate(leg.copyWith(toPort: v)),
                        ),
                      ),
                      CcField(
                        label: isAr ? 'رمز الخط الملاحي' : 'Service Loop Code',
                        child: TextFormField(
                          initialValue: leg.serviceLoopCode,
                          textDirection: TextDirection.ltr,
                          decoration: ccInputDecoration(hint: 'EMX / EM1'),
                          onChanged: (v) => onUpdate(leg.copyWith(serviceLoopCode: v.toUpperCase())),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  CcFieldRow(
                    children: [
                      CcField(
                        label: isAr ? 'اسم السفينة' : 'Vessel Name',
                        child: TextFormField(
                          initialValue: leg.vesselName,
                          decoration: ccInputDecoration(prefix: Icons.directions_boat),
                          onChanged: (v) => onUpdate(leg.copyWith(vesselName: v)),
                        ),
                      ),
                      CcField(
                        label: isAr ? 'رقم الرحلة' : 'Voyage No',
                        child: TextFormField(
                          initialValue: leg.voyageNumber,
                          textDirection: TextDirection.ltr,
                          decoration: ccInputDecoration(prefix: Icons.tag),
                          onChanged: (v) => onUpdate(leg.copyWith(voyageNumber: v)),
                        ),
                      ),
                      CcField(
                        label: isAr ? 'أيام الإبحار' : 'Transit Days',
                        child: TextFormField(
                          initialValue: leg.transitDays.toString(),
                          keyboardType: TextInputType.number,
                          decoration: ccInputDecoration(prefix: Icons.timer_outlined),
                          onChanged: (v) => onUpdate(leg.copyWith(transitDays: int.tryParse(v) ?? 0)),
                        ),
                      ),
                      CcField(
                        label: isAr ? 'أيام الانتظار بمحطة الترانزيت' : 'Dwell Window Days',
                        child: TextFormField(
                          initialValue: leg.dwellWindowDays.toString(),
                          keyboardType: TextInputType.number,
                          decoration: ccInputDecoration(prefix: Icons.hourglass_bottom),
                          onChanged: (v) => onUpdate(leg.copyWith(dwellWindowDays: int.tryParse(v) ?? 0)),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  CcFieldRow(
                    children: [
                      AppDatePickerField(
                        label: isAr ? 'تاريخ الإبحار المخطط' : 'Planned ETD',
                        value: leg.plannedEtd,
                        onChanged: (d) => onUpdate(leg.copyWith(plannedEtd: d)),
                      ),
                      AppDatePickerField(
                        label: isAr ? 'تاريخ الوصول المخطط' : 'Planned ETA',
                        value: leg.plannedEta,
                        onChanged: (d) => onUpdate(leg.copyWith(plannedEta: d)),
                      ),
                    ],
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
