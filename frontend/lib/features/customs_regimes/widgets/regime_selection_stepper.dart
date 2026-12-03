import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../../core/widgets/buttons/app_button.dart';

class RegimeSelectionStepper extends ConsumerWidget {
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
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final marginH = density.contentPadding.left;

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
      margin: EdgeInsets.all(marginH),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppTheme.border),
      ),
      child: Padding(
        padding: density.cardPadding,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final cardWidth = constraints.maxWidth < 220 ? constraints.maxWidth : 220.0;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(Icons.account_balance_outlined, color: AppTheme.cobalt, size: density.headerIconSize),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        l10n.customsRegimesStepperTitle,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(density.headerTitleFontSize - 2),
                          fontWeight: FontWeight.bold,
                          color: AppTheme.charcoal,
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    AppButton(
                      label: l10n.customsRegimesAddNewBtn,
                      icon: Icons.add,
                      size: density.isUltraCompact ? AppButtonSize.small : AppButtonSize.medium,
                      variant: AppButtonVariant.primary,
                      onPressed: onAddNew,
                    ),
                  ],
                ),
                SizedBox(height: density.byDensity(12.0, 8.0, 6.0)),
                Wrap(
                  spacing: density.byDensity(8.0, 6.0, 4.0),
                  runSpacing: density.byDensity(8.0, 6.0, 4.0),
                  children: regimes.map((regime) {
                    final isSelected = regime['type'] == selectedType;
                    return InkWell(
                      onTap: () => onTypeChanged(regime['type'] as String),
                      borderRadius: BorderRadius.circular(8),
                      child: ConstrainedBox(
                        constraints: BoxConstraints(maxWidth: cardWidth),
                        child: Container(
                          width: cardWidth,
                          padding: density.cardPadding,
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
                                    size: density.headerIconSize,
                                    color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                                  ),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      regime['title'] as String,
                                      style: TextStyle(
                                        fontWeight: FontWeight.bold,
                                        fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
                                        color: isSelected ? AppTheme.cobalt : AppTheme.charcoal,
                                      ),
                                    ),
                                  ),
                                  if (isSelected)
                                    const Icon(Icons.check_circle, size: 16, color: AppTheme.cobalt),
                                ],
                              ),
                              SizedBox(height: density.byDensity(6.0, 4.0, 3.0)),
                              Text(
                                regime['desc'] as String,
                                style: TextStyle(
                                  fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
                                  color: AppTheme.textMuted,
                                ),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ],
                          ),
                        ),
                      ),
                    );
                  }).toList(),
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}
