import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../../core/widgets/states/app_loading_state.dart';
import '../../customs_tariff/models/customs_tariff_model.dart';
import '../../customs_tariff/providers/customs_tariff_provider.dart';

/// Searchable Customs Tariff (HS Code) selector with live preview badge
class MasterItemCustomsTariffSelector extends ConsumerWidget {
  final int? selectedTariffId;
  final bool isArabic;
  final ValueChanged<int?> onTariffChanged;

  const MasterItemCustomsTariffSelector({
    super.key,
    required this.selectedTariffId,
    required this.isArabic,
    required this.onTariffChanged,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tariffsAsync = ref.watch(customsTariffProvider);

    return tariffsAsync.when(
      loading: () => const AppLoadingState.section(),
      error: (e, _) => Text(
        'تعذر تحميل قائمة التعريفة الجمركية: $e',
        style: const TextStyle(color: AppTheme.crimson, fontSize: 12),
      ),
      data: (tariffs) {
        final tariffItems = tariffs.map((t) {
          return SearchableDropdownItem<int>(
            value: t.tariffId,
            label: '${t.hsCode} — ${t.hsDescription}',
            subtitle: 'ضريبة جمركية: ${t.customsDutyRate}% | ق.م: ${t.vatRate}% | ض.جدول: ${t.scheduleTaxRate}%',
          );
        }).toList();

        CustomsTariffModel? selectedTariff;
        if (selectedTariffId != null) {
          try {
            selectedTariff = tariffs.firstWhere((t) => t.tariffId == selectedTariffId);
          } catch (_) {}
        }

        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SearchableDropdownField<int>(
              value: selectedTariffId,
              labelText: isArabic ? 'بند التعريفة الجمركية' : 'Customs Tariff (HS Code)',
              hintText: isArabic ? 'ابحث برقم البند أو الوصف الجمركي...' : 'Search by HS code or description...',
              searchHintText: isArabic ? 'ابحث برقم البند الجمركي أو الاسم...' : 'Search by HS code or name...',
              items: tariffItems,
              onChanged: onTariffChanged,
            ),
            if (selectedTariff != null) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: AppTheme.cobalt.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: AppTheme.cobaltBorder),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.verified_outlined, size: 16, color: AppTheme.cobalt),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'البند المختار: ${selectedTariff.hsCode} | جمارك: ${selectedTariff.customsDutyRate}% | ق.م: ${selectedTariff.vatRate}% | رسوم تنمية: ${selectedTariff.developmentFeeRate}%',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        );
      },
    );
  }
}
