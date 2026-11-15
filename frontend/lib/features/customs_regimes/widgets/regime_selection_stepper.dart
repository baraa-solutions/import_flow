import 'package:flutter/material.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';

class RegimeSelectionStepper extends StatelessWidget {
  final String selectedType;
  final ValueChanged<String> onTypeChanged;
  final VoidCallback onAddNew;

  const RegimeSelectionStepper({
    super.key,
    required this.selectedType,
    required this.onTypeChanged,
    required this.onAddNew,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    final regimes = [
      {
        'type': 'TEMPORARY_ADMISSION',
        'title': l10n.customsRegimesTypeTempAdmission,
        'icon': Icons.factory_outlined,
        'desc': l10n.customsRegimesTypeTempAdmissionDesc,
      },
      {
        'type': 'DRAWBACK',
        'title': l10n.customsRegimesTypeDrawback,
        'icon': Icons.assignment_return_outlined,
        'desc': l10n.customsRegimesTypeDrawbackDesc,
      },
      {
        'type': 'FREE_ZONE',
        'title': l10n.customsRegimesTypeFreeZone,
        'icon': Icons.domain_outlined,
        'desc': l10n.customsRegimesTypeFreeZoneDesc,
      },
      {
        'type': 'CUSTOMS_WAREHOUSE',
        'title': l10n.customsRegimesTypeWarehouse,
        'icon': Icons.warehouse_outlined,
        'desc': l10n.customsRegimesTypeWarehouseDesc,
      },
      {
        'type': 'TRANSIT',
        'title': l10n.customsRegimesTypeTransit,
        'icon': Icons.alt_route_outlined,
        'desc': l10n.customsRegimesTypeTransitDesc,
      },
    ];

    return Card(
      elevation: 0,
      margin: const EdgeInsets.all(12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppTheme.border),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.account_balance_outlined, color: AppTheme.cobalt, size: 22),
                const SizedBox(width: 8),
                Text(
                  l10n.customsRegimesStepperTitle,
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: AppTheme.charcoal),
                ),
                const Spacer(),
                AppButton(
                  label: l10n.customsRegimesAddNewBtn,
                  icon: Icons.add,
                  variant: AppButtonVariant.primary,
                  onPressed: onAddNew,
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: regimes.map((regime) {
                final isSelected = regime['type'] == selectedType;
                return InkWell(
                  onTap: () => onTypeChanged(regime['type'] as String),
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    width: 220,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: isSelected ? AppTheme.cobalt.withValues(alpha: 0.08) : Colors.white,
                      border: Border.all(
                        color: isSelected ? AppTheme.cobalt : AppTheme.border,
                        width: isSelected ? 2 : 1,
                      ),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(
                              regime['icon'] as IconData,
                              size: 20,
                              color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                            ),
                            const SizedBox(width: 6),
                            Expanded(
                              child: Text(
                                regime['title'] as String,
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: 14,
                                  color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                                ),
                              ),
                            ),
                            if (isSelected)
                              const Icon(Icons.check_circle, size: 16, color: AppTheme.cobalt),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          regime['desc'] as String,
                          style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
          ],
        ),
      ),
    );
  }
}
