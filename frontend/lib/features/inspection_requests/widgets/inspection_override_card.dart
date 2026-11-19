import 'package:flutter/material.dart';
import '../../../core/theme/app_theme.dart';

class InspectionOverrideCard extends StatelessWidget {
  final bool isOverridden;
  final ValueChanged<bool> onOverrideChanged;
  final TextEditingController reasonController;

  const InspectionOverrideCard({
    super.key,
    required this.isOverridden,
    required this.onOverrideChanged,
    required this.reasonController,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: AppTheme.orange.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.orange),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.warning_amber_rounded, color: AppTheme.orange, size: 20),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'تنبيه دراسة المتطلبات: الفحص غير ملزم نظاماً لهذا البند. يمكنك المتابعة كطلب طوعي مع ذكر السبب.',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              Checkbox(
                value: isOverridden,
                onChanged: (v) => onOverrideChanged(v ?? false),
              ),
              const Text('تأكيد إصدار طلب فحص طوعي (Manual Override)'),
            ],
          ),
          if (isOverridden)
            TextFormField(
              controller: reasonController,
              decoration: const InputDecoration(
                labelText: 'سبب ومبرر طلب الفحص الطوعي',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              validator: (v) => isOverridden && (v == null || v.trim().isEmpty) ? 'المبرر مطلوب' : null,
            ),
        ],
      ),
    );
  }
}
