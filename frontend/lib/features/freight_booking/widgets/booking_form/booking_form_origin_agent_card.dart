import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/app_date_picker_field.dart';
import '../../../../core/widgets/custom_text_field.dart';
import '../../../customs_clearance/widgets/cc_dialog_shell.dart';

/// Origin Agent Details Suite Card for freight booking.
class BookingFormOriginAgentCard extends StatelessWidget {
  final TextEditingController agentNameController;
  final TextEditingController agentContactController;
  final TextEditingController agentEmailController;
  final TextEditingController agentPhoneController;
  final TextEditingController emptyPickupDepotController;
  final DateTime? agentDataSentDate;
  final ValueChanged<DateTime?> onAgentDataSentDateChanged;

  const BookingFormOriginAgentCard({
    super.key,
    required this.agentNameController,
    required this.agentContactController,
    required this.agentEmailController,
    required this.agentPhoneController,
    required this.emptyPickupDepotController,
    required this.agentDataSentDate,
    required this.onAgentDataSentDateChanged,
  });

  String? _validateEmail(String? v, AppLocalizations l) {
    if (v == null || v.trim().isEmpty) return null;
    final trimmed = v.trim();
    final emailRegex = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
    if (!emailRegex.hasMatch(trimmed)) {
      return l.isArabic ? 'البريد الإلكتروني غير صحيح' : 'Invalid email format';
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final isAr = l.isArabic;

    return SelectionArea(
      child: CcFormSection(
        title: isAr ? 'بيانات وكيل الشحن في دولة المصدر' : 'Origin Agent Details Suite',
        icon: Icons.support_agent_outlined,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            CcFieldRow(
              children: [
                CcField(
                  label: isAr ? 'اسم شركة وكيل الشحن' : 'Agent Company Name',
                  child: CustomTextField(
                    controller: agentNameController,
                    label: isAr ? 'اسم شركة وكيل الشحن' : 'Agent Company Name',
                    hint: isAr ? 'أدخل اسم شركة الوكيل بالخارج' : 'Enter origin agent company name',
                    icon: Icons.business_outlined,
                  ),
                ),
                CcField(
                  label: isAr ? 'مسؤول الاتصال / القسم' : 'Contact Person / Department',
                  child: CustomTextField(
                    controller: agentContactController,
                    label: isAr ? 'مسؤول الاتصال / القسم' : 'Contact Person / Department',
                    hint: isAr ? 'اسم المنسق أو القسم المختص' : 'Contact coordinator or department',
                    icon: Icons.person_outline,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            CcFieldRow(
              children: [
                CcField(
                  label: isAr ? 'البريد الإلكتروني للوكيل' : 'Agent Email Address',
                  child: CustomTextField(
                    controller: agentEmailController,
                    label: isAr ? 'البريد الإلكتروني للوكيل' : 'Agent Email Address',
                    hint: 'agent@freight-logistics.com',
                    icon: Icons.email_outlined,
                    keyboardType: TextInputType.emailAddress,
                    textDirection: TextDirection.ltr,
                    validator: (v) => _validateEmail(v, l),
                  ),
                ),
                CcField(
                  label: isAr ? 'رقم الهاتف / واتساب' : 'Phone / WhatsApp',
                  child: CustomTextField(
                    controller: agentPhoneController,
                    label: isAr ? 'رقم الهاتف / واتساب' : 'Phone / WhatsApp',
                    hint: '+86 138 0000 0000',
                    icon: Icons.phone_outlined,
                    keyboardType: TextInputType.phone,
                    textDirection: TextDirection.ltr,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            CcFieldRow(
              children: [
                CcField(
                  label: isAr ? 'مستودع وعنوان استلام الحاويات الفارغة' : 'Empty Pickup Depot & Address',
                  child: CustomTextField(
                    controller: emptyPickupDepotController,
                    label: isAr ? 'مستودع وعنوان استلام الحاويات الفارغة' : 'Empty Pickup Depot & Address',
                    hint: isAr ? 'عنوان ساحة أو مستودع الحاويات الفارغة' : 'Depot address for empty container pickup',
                    icon: Icons.warehouse_outlined,
                  ),
                ),
                CcField(
                  label: isAr ? 'تاريخ إرسال البيانات للمورد' : 'Agent Details Sent to Supplier Date',
                  child: AppDatePickerField(
                    label: isAr ? 'تاريخ إرسال البيانات للمورد' : 'Agent Details Sent to Supplier Date',
                    value: agentDataSentDate,
                    onChanged: onAgentDataSentDateChanged,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
