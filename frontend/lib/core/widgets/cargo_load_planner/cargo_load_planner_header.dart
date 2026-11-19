import 'package:flutter/material.dart';

import '../../localization/app_localizations.dart';
import '../../theme/app_theme.dart';

/// Top header of the Cargo Load Planner Dialog with fleet badge & export action buttons.
class CargoLoadPlannerHeader extends StatelessWidget {
  final String title;
  final String fleetSummaryText;
  final int planCount;
  final VoidCallback onExportImage;
  final VoidCallback onExportPdf;
  final VoidCallback onClose;

  const CargoLoadPlannerHeader({
    super.key,
    required this.title,
    required this.fleetSummaryText,
    required this.planCount,
    required this.onExportImage,
    required this.onExportPdf,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Row(
      children: [
        const Icon(Icons.view_in_ar, color: AppTheme.cobalt, size: 24),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            title,
            style: TextStyle(
              fontWeight: FontWeight.bold,
              fontSize: 16,
              color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
            ),
            overflow: TextOverflow.ellipsis,
          ),
        ),
        const SizedBox(width: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          decoration: BoxDecoration(
            color: AppTheme.cobalt.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(6),
            border: Border.all(color: AppTheme.cobalt),
          ),
          child: Text(
            '${l.requiredFleet}: ${fleetSummaryText.isEmpty ? '-' : fleetSummaryText} ($planCount)',
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.cobalt),
          ),
        ),
        const SizedBox(width: 6),
        IconButton(
          icon: const Icon(Icons.image_outlined, color: AppTheme.cobalt, size: 22),
          tooltip: l.poDownloadSimulationImagePNG,
          onPressed: onExportImage,
        ),
        IconButton(
          icon: const Icon(Icons.picture_as_pdf_outlined, color: AppTheme.crimson, size: 22),
          tooltip: l.poDownloadLoadingPlanPDF,
          onPressed: onExportPdf,
        ),
        IconButton(
          icon: const Icon(Icons.close, size: 22),
          tooltip: l.closePlan,
          onPressed: onClose,
        ),
      ],
    );
  }
}
