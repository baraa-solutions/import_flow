import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../core/widgets/directional_icon.dart';
import '../../import_files/models/import_file_model.dart';
import 'operational_format_helper.dart';

/// 3-Way Stage Pathway widget: Previous -> Current -> Next (Responsive & RTL mirrored)
class OperationalStagePathway extends StatelessWidget {
  final ImportFileModel shipment;
  final bool isArabic;

  const OperationalStagePathway({
    super.key,
    required this.shipment,
    this.isArabic = true,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final l = context.l10n;
    final s = shipment;

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 8),
      padding: const EdgeInsetsDirectional.fromSTEB(10, 8, 10, 8),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
      ),
      child: LayoutBuilder(
        builder: (context, pathwayConstraints) {
          final isCompact = pathwayConstraints.maxWidth < 900;
          final prevStep = Container(
            padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 8, 4),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.darkElevatedSurface : AppTheme.border,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.check_circle, size: 12, color: AppTheme.wcagEmerald),
                const SizedBox(width: 4),
                CopyableText(
                  s.currentModule.contains('STEP_02') ||
                          s.currentModule.contains('Customs') ||
                          s.currentModule.contains('جمرك')
                      ? l.pathwayPrevFreightStudies
                      : l.pathwayPrevFilePlanning,
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.w600,
                    color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary,
                  ),
                ),
              ],
            ),
          );

          final currentStep = Container(
            padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 8, 4),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.wcagCobalt.withValues(alpha: 0.25) : AppTheme.infoBackground,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(
                color: isDark ? AppTheme.sorourSky : AppTheme.wcagCobalt,
                width: 1.2,
              ),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.bolt, size: 13, color: AppTheme.wcagCobalt),
                const SizedBox(width: 4),
                CopyableText(
                  '${l.pathwayCurrent}: ${OperationalFormatHelper.formatStageName(s.displayStepKey, isArabic: isArabic)}',
                  style: TextStyle(
                    fontSize: 11.0,
                    fontWeight: FontWeight.bold,
                    color: isDark ? AppTheme.sorourSky : AppTheme.wcagCobalt,
                  ),
                ),
              ],
            ),
          );

          final nextStep = Container(
            padding: const EdgeInsetsDirectional.fromSTEB(8, 4, 8, 4),
            decoration: BoxDecoration(
              color: isDark ? AppTheme.warningBackground.withValues(alpha: 0.2) : AppTheme.warningBackground,
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
              border: Border.all(
                color: isDark ? AppTheme.orangeLight : AppTheme.warningForeground.withValues(alpha: 0.5),
              ),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  isArabic ? Icons.arrow_circle_left_outlined : Icons.arrow_circle_right_outlined,
                  size: 13,
                  color: isDark ? AppTheme.orange : AppTheme.wcagOrange,
                ),
                const SizedBox(width: 4),
                Flexible(
                  child: CopyableText(
                    '${l.pathwayNext}: ${s.renderedNextAction(l) ?? (s.nextAction.isNotEmpty ? OperationalFormatHelper.formatActionName(s.nextAction, s.currentModule, isArabic: isArabic) : l.pathwayNextImportReqs)}',
                    style: TextStyle(
                      fontSize: 11.0,
                      fontWeight: FontWeight.bold,
                      color: isDark ? AppTheme.orange : AppTheme.wcagOrange,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          );

          if (isCompact) {
            return Wrap(
              spacing: 6,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                prevStep,
                const DirectionalIcon(Icons.arrow_forward, size: 14, color: AppTheme.wcagCobalt),
                currentStep,
                const DirectionalIcon(Icons.arrow_forward, size: 14, color: AppTheme.wcagOrange),
                nextStep,
              ],
            );
          }

          return Row(
            children: [
              prevStep,
              const Padding(
                padding: EdgeInsetsDirectional.symmetric(horizontal: 6),
                child: DirectionalIcon(Icons.arrow_forward, size: 14, color: AppTheme.wcagCobalt),
              ),
              currentStep,
              const Padding(
                padding: EdgeInsetsDirectional.symmetric(horizontal: 6),
                child: DirectionalIcon(Icons.arrow_forward, size: 14, color: AppTheme.wcagOrange),
              ),
              Expanded(child: nextStep),
            ],
          );
        },
      ),
    );
  }
}
