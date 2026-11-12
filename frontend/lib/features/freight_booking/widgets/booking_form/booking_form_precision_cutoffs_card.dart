import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_date_picker_field.dart';
import '../../../../core/widgets/custom_text_field.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';
import '../freight_booking_ui.dart';

/// Precision Cut-offs, Deadlines, and Terminal/Ramp Suite.
class BookingFormPrecisionCutoffsCard extends StatelessWidget {
  final DateTime? docCutoffDate;
  final ValueChanged<DateTime?> onDocCutoffDateChanged;
  final TextEditingController docCutoffTimeController;

  final DateTime? vgmCutoffDate;
  final ValueChanged<DateTime?> onVgmCutoffDateChanged;
  final TextEditingController vgmCutoffTimeController;

  final DateTime? fclCutoffDate;
  final ValueChanged<DateTime?> onFclCutoffDateChanged;
  final TextEditingController fclCutoffTimeController;

  final DateTime? dgCutoffDate;
  final ValueChanged<DateTime?> onDgCutoffDateChanged;
  final TextEditingController dgCutoffTimeController;

  final DateTime? earliestGateInDate;
  final ValueChanged<DateTime?> onEarliestGateInDateChanged;

  final TextEditingController polTerminalController;
  final TextEditingController podTerminalController;

  const BookingFormPrecisionCutoffsCard({
    super.key,
    required this.docCutoffDate,
    required this.onDocCutoffDateChanged,
    required this.docCutoffTimeController,
    required this.vgmCutoffDate,
    required this.onVgmCutoffDateChanged,
    required this.vgmCutoffTimeController,
    required this.fclCutoffDate,
    required this.onFclCutoffDateChanged,
    required this.fclCutoffTimeController,
    required this.dgCutoffDate,
    required this.onDgCutoffDateChanged,
    required this.dgCutoffTimeController,
    required this.earliestGateInDate,
    required this.onEarliestGateInDateChanged,
    required this.polTerminalController,
    required this.podTerminalController,
  });

  Widget _buildCutoffRow({
    required BuildContext context,
    required bool isAr,
    required String label,
    required DateTime? date,
    required ValueChanged<DateTime?> onDateChanged,
    required TextEditingController timeController,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: AppDatePickerField(
            label: label,
            value: date,
            onChanged: onDateChanged,
          ),
        ),
        const SizedBox(width: 8),
        SizedBox(
          width: 95,
          child: CustomTextField(
            controller: timeController,
            label: isAr ? 'الوقت' : 'Time',
            hint: '18:00',
            icon: Icons.access_time,
            textDirection: TextDirection.ltr,
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final isAr = l.isArabic;

    return SelectionArea(
      child: CcFormSection(
        title: isAr ? 'المواعيد النهائية الدقيقة للشحن والمحطات' : 'Precision Cut-offs & Terminal Milestones',
        icon: Icons.timer_outlined,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            CcFieldRow(
              children: [
                _buildCutoffRow(
                  context: context,
                  isAr: isAr,
                  label: isAr ? 'إغلاق مستندات الشحن (SI Cut-off)' : 'Document Cut-off (SI Closure)',
                  date: docCutoffDate,
                  onDateChanged: onDocCutoffDateChanged,
                  timeController: docCutoffTimeController,
                ),
                _buildCutoffRow(
                  context: context,
                  isAr: isAr,
                  label: isAr ? 'الموعد النهائي للوزن المعتمد (VGM)' : 'Verified Gross Mass (VGM Cut-off)',
                  date: vgmCutoffDate,
                  onDateChanged: onVgmCutoffDateChanged,
                  timeController: vgmCutoffTimeController,
                ),
              ],
            ),
            const SizedBox(height: 12),
            CcFieldRow(
              children: [
                _buildCutoffRow(
                  context: context,
                  isAr: isAr,
                  label: isAr ? 'إغلاق شحن الحاويات (FCL Cargo Cut-off)' : 'FCL Cargo Cut-off',
                  date: fclCutoffDate,
                  onDateChanged: onFclCutoffDateChanged,
                  timeController: fclCutoffTimeController,
                ),
                _buildCutoffRow(
                  context: context,
                  isAr: isAr,
                  label: isAr ? 'موعد الترانزيت / بضائع خطرة (DG Cut-off)' : 'DG / Transshipment Cut-off',
                  date: dgCutoffDate,
                  onDateChanged: onDgCutoffDateChanged,
                  timeController: dgCutoffTimeController,
                ),
              ],
            ),
            const SizedBox(height: 12),
            CcFieldRow(
              children: [
                CcField(
                  label: isAr ? 'أول تاريخ مسموح لدخول الحاويات (Earliest Gate-in)' : 'Earliest Gate-in Date',
                  child: AppDatePickerField(
                    label: isAr ? 'أول تاريخ مسموح لدخول الحاويات' : 'Earliest Gate-in Date',
                    value: earliestGateInDate,
                    onChanged: onEarliestGateInDateChanged,
                  ),
                ),
                CcField(
                  label: isAr ? 'محطة / رصيف ميناء الشحن (POL Terminal / Ramp)' : 'POL Terminal / Ramp Name',
                  child: CustomTextField(
                    controller: polTerminalController,
                    label: isAr ? 'محطة ميناء الشحن' : 'POL Terminal Name',
                    hint: 'e.g. Mpet K1742 Deurganck Terminal',
                    icon: Icons.location_on_outlined,
                  ),
                ),
                CcField(
                  label: isAr ? 'محطة / رصيف ميناء الوصول (POD Terminal / Ramp)' : 'POD Terminal / Ramp Name',
                  child: CustomTextField(
                    controller: podTerminalController,
                    label: isAr ? 'محطة ميناء الوصول' : 'POD Terminal Name',
                    hint: 'e.g. Dekheila Container Terminal',
                    icon: Icons.pin_drop_outlined,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            FbkNotice(
              message: isAr
                  ? 'تاريخ بدء قبول الحاويات لتجنب غرامات الأرضيات المبكرة (Early Storage)'
                  : 'Earliest container gate-in date to prevent early storage penalty fees',
              severity: AppSeverity.warning,
              icon: Icons.info_outline,
            ),
          ],
        ),
      ),
    );
  }
}
