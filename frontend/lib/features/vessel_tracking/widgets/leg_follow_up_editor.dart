import 'package:flutter/material.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/app_date_picker_field.dart';
import '../../../core/widgets/custom_text_field.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../models/transshipment_leg_model.dart';
import 'leg_delay_badge.dart';

/// 🚢 محرر وتأكيد مواعيد الترانزيت الفعلية وحالة الحاوية لكل مرحلة
class LegFollowUpEditor extends StatefulWidget {
  final List<TransshipmentLegModel> initialLegs;
  final ValueChanged<List<TransshipmentLegModel>> onLegsChanged;

  const LegFollowUpEditor({
    super.key,
    required this.initialLegs,
    required this.onLegsChanged,
  });

  @override
  State<LegFollowUpEditor> createState() => _LegFollowUpEditorState();
}

class _LegFollowUpEditorState extends State<LegFollowUpEditor> {
  late List<TransshipmentLegModel> _legs;
  final Map<int, TextEditingController> _reasonControllers = {};

  @override
  void initState() {
    super.initState();
    _legs = List.of(widget.initialLegs);
    for (int i = 0; i < _legs.length; i++) {
      _reasonControllers[i] =
          TextEditingController(text: _legs[i].delayReason ?? '');
    }
  }

  @override
  void dispose() {
    for (final ctrl in _reasonControllers.values) {
      ctrl.dispose();
    }
    super.dispose();
  }

  static String _formatDate(DateTime dt) =>
      '${dt.year}-${dt.month.toString().padLeft(2, '0')}-${dt.day.toString().padLeft(2, '0')}';

  void _updateLeg(int index, TransshipmentLegModel updated) {
    setState(() {
      _legs[index] = updated;
    });
    widget.onLegsChanged(_legs);
  }

  @override
  Widget build(BuildContext context) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final isDark = AppTheme.isDark(context);

    if (_legs.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Icon(Icons.alt_route, size: 18, color: AppTheme.cobalt),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                isArabic
                    ? 'تدقيق وتأكيد مراحل الترانزيت الميدانية'
                    : 'Multi-Leg Field Transit Verification',
                style: const TextStyle(
                    fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        for (int i = 0; i < _legs.length; i++) ...[
          _buildLegCard(i, _legs[i], isArabic, isDark),
          const SizedBox(height: 10),
        ],
      ],
    );
  }

  Widget _buildLegCard(int index, TransshipmentLegModel leg, bool isArabic, bool isDark) {
    if (!_reasonControllers.containsKey(index)) {
      _reasonControllers[index] =
          TextEditingController(text: leg.delayReason ?? '');
    }
    final reasonCtrl = _reasonControllers[index]!;

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.charcoalSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  leg.legName,
                  style: const TextStyle(
                      fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '${leg.fromPortCode} ➔ ${leg.toPortCode} (${leg.vesselName})',
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              LegDelayBadge(
                  delayDays: leg.delayDays,
                  delayReason: leg.delayReason,
                  isCompact: true),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            isArabic
                ? 'المخطط الأساسي: ${_formatDate(leg.plannedEtd)} ➔ ${_formatDate(leg.plannedEta)} (${leg.plannedTransitDays} أيام)'
                : 'Planned Baseline: ${_formatDate(leg.plannedEtd)} ➔ ${_formatDate(leg.plannedEta)} (${leg.plannedTransitDays}d)',
            style: TextStyle(fontSize: 11, color: AppTheme.textSecondaryOf(context)),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: AppDatePickerField(
                  label: isArabic
                      ? 'تاريخ المغادرة الفعلي (ATD)'
                      : 'Actual Departure (ATD)',
                  value: leg.actualAtd,
                  onChanged: (date) {
                    _updateLeg(index, leg.copyWith(actualAtd: date));
                  },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: AppDatePickerField(
                  label: isArabic
                      ? 'تاريخ الوصول الفعلي (ATA)'
                      : 'Actual Arrival (ATA)',
                  value: leg.actualAta,
                  onChanged: (date) {
                    _updateLeg(index, leg.copyWith(actualAta: date));
                  },
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          SearchableDropdownField<TransshipmentContainerState>(
            value: leg.containerState,
            labelText: isArabic
                ? 'حالة الحاوية في هذه المحطة'
                : 'Container State at Touchpoint',
            items: TransshipmentContainerState.values
                .map((state) =>
                    SearchableDropdownItem<TransshipmentContainerState>(
                      value: state,
                      label: state.label(isArabic),
                      icon: state ==
                              TransshipmentContainerState.transshipmentDischarged
                          ? Icons.archive_outlined
                          : (state ==
                                  TransshipmentContainerState.transshipmentLoaded
                              ? Icons.unarchive_outlined
                              : Icons.directions_boat),
                    ))
                .toList(),
            onChanged: (val) {
              if (val != null) {
                _updateLeg(index, leg.copyWith(containerState: val));
              }
            },
          ),
          if (leg.delayDays > 0) ...[
            const SizedBox(height: 10),
            Focus(
              onFocusChange: (hasFocus) {
                if (!hasFocus) {
                  _updateLeg(index, leg.copyWith(delayReason: reasonCtrl.text.trim()));
                }
              },
              child: CustomTextField(
                controller: reasonCtrl,
                label: isArabic ? 'سبب التأخير / ترحيل الشحن' : 'Delay / Rollover Reason',
                hint: isArabic
                    ? 'مثال: ازدحام بميناء الترانزيت، تأخر ربط الفيدر...'
                    : 'e.g. port congestion, missed feeder',
                icon: Icons.error_outline,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
