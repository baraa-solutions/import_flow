import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/app_status_badge.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../vendor_quality_provider.dart';

class VendorScorecardRadarChart extends ConsumerWidget {
  final VendorQualityModel assessment;

  const VendorScorecardRadarChart({super.key, required this.assessment});

  Widget _buildPillarBar(BuildContext context, String title, double score, double weight, Color color) {
    final l10n = context.l10n;
    return Padding(
      padding: const EdgeInsetsDirectional.symmetric(vertical: 6.0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                title,
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(12),
                  fontWeight: FontWeight.w500,
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
              Text(
                '${score.toStringAsFixed(1)}% (${l10n.vendorScorecardWeight((weight * 100).toInt())})',
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(12),
                  fontWeight: FontWeight.bold,
                  color: color,
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: (score / 100.0).clamp(0.0, 1.0),
              minHeight: 8,
              backgroundColor: color.withValues(alpha: 0.15),
              valueColor: AlwaysStoppedAnimation<Color>(color),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final grade = assessment.ratingGrade;
    final rating = assessment.overallVendorRating;

    Color gradeColor;
    switch (grade) {
      case 'A':
        gradeColor = AppTheme.emerald;
        break;
      case 'B':
        gradeColor = AppTheme.cobalt;
        break;
      case 'C':
        gradeColor = AppTheme.orange;
        break;
      default:
        gradeColor = AppTheme.crimson;
    }

    return SelectionArea(
      child: Container(
        margin: const EdgeInsetsDirectional.only(bottom: 12),
        padding: const EdgeInsetsDirectional.all(16),
        decoration: BoxDecoration(
          color: AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusMd),
          border: Border.all(color: AppTheme.border),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        assessment.vendorName,
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(15),
                          color: AppTheme.textPrimaryOf(context),
                        ),
                      ),
                      const SizedBox(height: 2),
                      InkWell(
                        onTap: () => CopyHelper.copy(context, assessment.assessmentCode),
                        child: Text(
                          l10n.vendorScorecardAssessmentCodePrefix(assessment.assessmentCode),
                          style: TextStyle(
                            color: AppTheme.cobalt,
                            fontSize: DisplayDensityMode.clampFontSize(12),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                Container(
                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 8),
                  decoration: BoxDecoration(
                    color: gradeColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: gradeColor.withValues(alpha: 0.4)),
                  ),
                  child: Row(
                    children: [
                      Text(
                        l10n.vendorScorecardGradePrefix(grade),
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(16),
                          color: gradeColor,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Text(
                        '${rating.toStringAsFixed(1)}%',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: DisplayDensityMode.clampFontSize(14),
                          color: gradeColor,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const Divider(height: 20),
            _buildPillarBar(context, l10n.vendorScorecardPillarQuality, assessment.qualityScore, 0.40, AppTheme.emerald),
            _buildPillarBar(context, l10n.vendorScorecardPillarTimeliness, assessment.deliveryTimelinessScore, 0.25, AppTheme.cobalt),
            _buildPillarBar(context, l10n.vendorScorecardPillarDocs, assessment.documentationAccuracyScore, 0.20, AppTheme.orange),
            _buildPillarBar(context, l10n.vendorScorecardPillarCompliance, assessment.complianceScore, 0.15, AppTheme.charcoal),
            if (assessment.correctiveActionRequired) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsetsDirectional.all(10),
                decoration: BoxDecoration(
                  color: AppTheme.crimson.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.3)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.report_problem_rounded, color: AppTheme.crimson, size: 20),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        assessment.correctiveActionPlan ?? l10n.vendorScorecardCorrectiveActionWarning,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          color: AppTheme.crimson,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                    AppStatusBadge(label: l10n.vendorScorecardCorrectiveActionBadge, severity: AppSeverity.danger),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
