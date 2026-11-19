import 'package:flutter/material.dart';

class InspectionContactFields extends StatelessWidget {
  final TextEditingController factoryNameCtrl;
  final TextEditingController factoryCountryCtrl;
  final TextEditingController locationCtrl;
  final TextEditingController contactNameCtrl;
  final TextEditingController contactPhoneCtrl;
  final TextEditingController contactEmailCtrl;

  const InspectionContactFields({
    super.key,
    required this.factoryNameCtrl,
    required this.factoryCountryCtrl,
    required this.locationCtrl,
    required this.contactNameCtrl,
    required this.contactPhoneCtrl,
    required this.contactEmailCtrl,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: factoryNameCtrl,
                decoration: const InputDecoration(
                  labelText: 'اسم المصنع المصنّع',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: factoryCountryCtrl,
                decoration: const InputDecoration(
                  labelText: 'دولة المنشأ / المصنع',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: locationCtrl,
          decoration: const InputDecoration(
            labelText: 'موقع وعنوان إجراء الفحص بالمصنع / المستودع',
            border: OutlineInputBorder(),
            isDense: true,
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: contactNameCtrl,
                decoration: const InputDecoration(
                  labelText: 'مسؤول التواصل بالمصنع',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: contactPhoneCtrl,
                decoration: const InputDecoration(
                  labelText: 'هاتف المسؤول',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: contactEmailCtrl,
                decoration: const InputDecoration(
                  labelText: 'البريد الإلكتروني',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}
