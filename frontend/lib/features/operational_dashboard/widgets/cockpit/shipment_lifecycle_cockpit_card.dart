import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/services/display_name_resolver.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/buttons/app_button.dart';
import '../../../import_files/models/import_file_model.dart';
import 'cockpit_action_pillar.dart';
import 'cockpit_destination_pillar.dart';
import 'cockpit_origin_pillar.dart';
import 'cockpit_timing_pillar.dart';

export 'cockpit_action_pillar.dart';
export 'cockpit_destination_pillar.dart';
export 'cockpit_origin_pillar.dart';
export 'cockpit_timing_pillar.dart';

/// 🎛️ Mission Control Cockpit: 4-Pillar Shipment Lifecycle Dashboard Card
///
/// Responsive 4-pillar command card assembling:
/// 1. 📍 Origin & History (من أين؟)
/// 2. ⏱️ Temporal Radar & Timers (متى؟)
/// 3. 🎯 Next Destination & Downstream Feeds (إلى أين؟)
/// 4. ⚡ Action Cockpit & Execution (كيف يتحرك؟)
///
/// Adapts dynamically: 4 horizontal columns on wide desktop (>= 1200px),
/// and a 2x2 grid on narrower views (< 1200px).
class ShipmentLifecycleCockpitCard extends ConsumerWidget {
  final ImportFileModel shipment;
  final bool isArabic;
  final bool isFocused;
  final VoidCallback? onChangeShipment;
  final VoidCallback? onClearFocus;
  final VoidCallback? onPrimaryAction;
  final VoidCallback? onSkipStep;
  final VoidCallback? onStopShipment;

  const ShipmentLifecycleCockpitCard({
    super.key,
    required this.shipment,
    this.isArabic = true,
    this.isFocused = false,
    this.onChangeShipment,
    this.onClearFocus,
    this.onPrimaryAction,
    this.onSkipStep,
    this.onStopShipment,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final title = DisplayNameResolver.resolveShipmentTitle(
      shipment,
      isArabic: isArabic,
      includeCodeSecondary: true,
    );

    return SelectionArea(
      child: Container(
        margin: const EdgeInsetsDirectional.only(bottom: 16),
        decoration: BoxDecoration(
          color: AppTheme.surfaceOf(context),
          borderRadius: BorderRadius.circular(AppTheme.radiusLg),
          border: Border.all(color: AppTheme.borderOf(context)),
          boxShadow: AppTheme.shadowSoft,
        ),
        padding: const EdgeInsetsDirectional.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            // ── Card Header ──────────────────────────────────────────────────
            _buildHeader(context, title),
            const SizedBox(height: 12),

            // ── 4 Pillars Responsive Grid ────────────────────────────────────
            LayoutBuilder(
              builder: (context, constraints) {
                final isWide = constraints.maxWidth >= 1200;
                if (isWide) {
                  return _buildWideLayout();
                } else {
                  return _buildCompactLayout();
                }
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(BuildContext context, String title) {
    final statusColor = shipment.status == 'Closed'
        ? AppTheme.crimson
        : AppTheme.emerald;
    final statusBg = shipment.status == 'Closed'
        ? AppTheme.crimsonLight
        : AppTheme.emeraldLight;

    return Row(
      children: [
        // Cockpit Icon
        Container(
          padding: const EdgeInsetsDirectional.all(8),
          decoration: BoxDecoration(
            color: AppTheme.cobaltLight,
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
          ),
          child: const Icon(
            Icons.space_dashboard_rounded,
            size: 18,
            color: AppTheme.cobalt,
          ),
        ),
        const SizedBox(width: 10),

        // Title and Subtitle
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.textPrimaryOf(context),
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 2),
              Text(
                isArabic
                    ? 'مركز التحكم الميداني الرباعي لمسار الشحنة'
                    : '4-Pillar Mission Control Cockpit',
                style: TextStyle(
                  fontSize: 11,
                  color: AppTheme.textSecondaryOf(context),
                ),
              ),
            ],
          ),
        ),

        // Status Badge
        Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 4),
          decoration: BoxDecoration(
            color: statusBg,
            borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            border: Border.all(color: statusColor),
          ),
          child: Text(
            shipment.status.isNotEmpty
                ? shipment.status
                : (isArabic ? 'نشط' : 'Active'),
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.bold,
              color: statusColor,
            ),
          ),
        ),
        const SizedBox(width: 8),

        // Pinned / Focus Actions
        if (isFocused && onClearFocus != null) ...[
          AppButton(
            label: isArabic ? 'إلغاء التثبيت' : 'Unpin',
            variant: AppButtonVariant.ghost,
            size: AppButtonSize.small,
            icon: Icons.push_pin_outlined,
            onPressed: onClearFocus,
          ),
          const SizedBox(width: 6),
        ],
        if (onChangeShipment != null)
          AppButton(
            label: isArabic ? 'تغيير الشحنة' : 'Change',
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            icon: Icons.swap_horiz_rounded,
            onPressed: onChangeShipment,
          ),
      ],
    );
  }

  Widget _buildWideLayout() {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Pillar 1: Origin
        Expanded(
          child: CockpitOriginPillar(
            shipment: shipment,
            isArabic: isArabic,
          ),
        ),
        const SizedBox(width: 10),

        // Pillar 2: Timing
        Expanded(
          child: CockpitTimingPillar(
            shipment: shipment,
            isArabic: isArabic,
          ),
        ),
        const SizedBox(width: 10),

        // Pillar 3: Destination
        Expanded(
          child: CockpitDestinationPillar(
            shipment: shipment,
            isArabic: isArabic,
          ),
        ),
        const SizedBox(width: 10),

        // Pillar 4: Action
        Expanded(
          child: CockpitActionPillar(
            shipment: shipment,
            isArabic: isArabic,
            onPrimaryAction: onPrimaryAction,
            onSkipStep: onSkipStep,
            onStopShipment: onStopShipment,
          ),
        ),
      ],
    );
  }

  Widget _buildCompactLayout() {
    return Column(
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: CockpitOriginPillar(
                shipment: shipment,
                isArabic: isArabic,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: CockpitTimingPillar(
                shipment: shipment,
                isArabic: isArabic,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: CockpitDestinationPillar(
                shipment: shipment,
                isArabic: isArabic,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: CockpitActionPillar(
                shipment: shipment,
                isArabic: isArabic,
                onPrimaryAction: onPrimaryAction,
                onSkipStep: onSkipStep,
                onStopShipment: onStopShipment,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
