import 'package:flutter/material.dart';

import '../../../../core/theme/app_theme.dart';
import 'smart_stage_skip_indicator.dart';

/// Horizontal Stepper Line for Shipment Milestone Tracker
class MilestoneStepperLine extends StatelessWidget {
  final List<Map<String, dynamic>> allPhases;
  final int activeIndex;
  final bool isClosed;
  final List<String> skippedStages;
  final bool isArabic;
  final bool isDark;

  const MilestoneStepperLine({
    super.key,
    required this.allPhases,
    required this.activeIndex,
    required this.isClosed,
    required this.skippedStages,
    required this.isArabic,
    required this.isDark,
  });

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: List.generate(allPhases.length, (idx) {
          final phase = allPhases[idx];
          final phaseNum = phase['num'] as int;
          final isSkipped = SmartStageSkipIndicator.isPhaseSkipped(skippedStages, phaseNum);
          final isDone = (idx < activeIndex || isClosed) && !isSkipped;
          final isCurrent = idx == activeIndex && !isClosed && !isSkipped;
          final phaseName = isArabic ? (phase['name_ar'] as String) : (phase['name_en'] as String);

          Color circleColor = isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt;
          Color iconColor = isDark ? AppTheme.darkTextMuted : AppTheme.textMuted;
          Border? circleBorder;
          if (isSkipped) {
            circleColor = isDark
                ? AppTheme.emerald.withValues(alpha: 0.25)
                : AppTheme.emerald.withValues(alpha: 0.15);
            iconColor = isDark ? AppTheme.wcagEmerald : AppTheme.emerald;
            circleBorder = Border.all(
              color: isDark ? AppTheme.wcagEmerald : AppTheme.emerald,
              width: 1.5,
            );
          } else if (isDone) {
            circleColor = AppTheme.emerald;
            iconColor = AppTheme.cloudWhite;
          } else if (isCurrent) {
            circleColor = AppTheme.cobalt;
            iconColor = AppTheme.cloudWhite;
          }

          return Row(
            children: [
              Column(
                children: [
                  Container(
                    width: 36,
                    height: 36,
                    decoration: BoxDecoration(
                      color: circleColor,
                      shape: BoxShape.circle,
                      border: circleBorder,
                      boxShadow: isCurrent
                          ? [
                              BoxShadow(
                                color: AppTheme.cobalt.withValues(alpha: isDark ? 0.6 : 0.4),
                                blurRadius: 8,
                                spreadRadius: 2,
                              ),
                            ]
                          : null,
                    ),
                    child: Icon(
                      isSkipped
                          ? Icons.verified_outlined
                          : (isDone ? Icons.check : (phase['icon'] as IconData)),
                      color: iconColor,
                      size: 18,
                    ),
                  ),
                  const SizedBox(height: 6),
                  if (isSkipped)
                    SmartStageSkipIndicator.phaseBadge(isArabic: isArabic, isDark: isDark)
                  else
                    Text(
                      isArabic ? 'م${phase['num']}' : 'P${phase['num']}',
                      style: TextStyle(
                        fontSize: 10,
                        fontWeight: isCurrent ? FontWeight.bold : FontWeight.normal,
                        color: isCurrent
                            ? (isDark ? AppTheme.wcagCobalt : AppTheme.cobalt)
                            : (isDone
                                ? (isDark ? AppTheme.wcagEmerald : AppTheme.emerald)
                                : (isDark ? AppTheme.darkTextMuted : AppTheme.textMuted)),
                      ),
                    ),
                  const SizedBox(height: 2),
                  SizedBox(
                    width: 78,
                    child: Column(
                      children: [
                        Text(
                          phaseName,
                          textAlign: TextAlign.center,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 9,
                            fontWeight: isCurrent ? FontWeight.bold : FontWeight.normal,
                            color: isCurrent
                                ? (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal)
                                : (isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                          ),
                        ),
                        if (isSkipped)
                          Padding(
                            padding: const EdgeInsets.only(top: 2),
                            child: Text(
                              isArabic ? 'معفى نظامياً' : 'Exempt (Postal)',
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontSize: 8,
                                fontWeight: FontWeight.bold,
                                color: isDark ? AppTheme.wcagEmerald : AppTheme.emerald,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
              if (idx < allPhases.length - 1)
                Container(
                  width: 40,
                  height: 3,
                  margin: const EdgeInsets.only(bottom: 24),
                  color: (isDone || isSkipped)
                      ? AppTheme.emerald
                      : (isDark ? AppTheme.darkBorder : AppTheme.border),
                ),
            ],
          );
        }),
      ),
    );
  }
}
