import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/copyable_data_helper.dart';
import '../../models/import_requirement_model.dart';

/// Maker Assessment Snapshot Card displaying original assessment metadata & safeguards
class MakerCheckerSnapshotCard extends StatelessWidget {
  final ImportRequirementModel req;

  const MakerCheckerSnapshotCard({
    super.key,
    required this.req,
  });

  Color _getRiskColor(String risk) {
    switch (risk) {
      case 'Low':
      case 'منخفض':
        return AppTheme.emerald;
      case 'Medium':
      case 'متوسط':
        return AppTheme.orange;
      case 'High':
      case 'مرتفع':
        return AppTheme.crimson;
      default:
        return AppTheme.textMuted;
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final riskColor = _getRiskColor(req.riskLevel);

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.charcoalSurface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.cloudWhite),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                l10n.makerSectionTitle,
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.charcoal,
                ),
              ),
              const Spacer(),
              InkWell(
                onTap: () => CopyHelper.copy(context, req.assessmentCode, customMessage: l10n.copyAssessmentCodeTooltip),
                borderRadius: BorderRadius.circular(4),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: AppTheme.cobalt.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.copy, size: 11, color: AppTheme.cobalt),
                      const SizedBox(width: 4),
                      Text(
                        req.assessmentCode,
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.cobalt,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),

          // Details Grid
          Row(
            children: [
              Expanded(
                child: _buildMetaItem(l10n.makerAssessedByLabel, req.assessedBy),
              ),
              Expanded(
                child: _buildMetaItem(
                  l10n.makerRiskLevelLabel,
                  req.riskLevel,
                  color: riskColor,
                  isBadge: true,
                ),
              ),
              Expanded(
                child: _buildMetaItem(
                  l10n.makerOverallStatusLabel,
                  req.overallStatus,
                  color: AppTheme.cobalt,
                  isBadge: true,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Active Regulatory Safeguards Badges
          Wrap(
            spacing: 6,
            runSpacing: 4,
            children: [
              if (req.decree43Applicable)
                _buildSafeguardBadge(
                  l10n.pillar1Decree43Tab,
                  req.whiteListVerified ? AppTheme.emerald : AppTheme.orange,
                  req.whiteListVerified ? Icons.check_circle_outline : Icons.pending_outlined,
                ),
              if (req.cooRequired)
                _buildSafeguardBadge(
                  l10n.pillar2CooTab,
                  req.cooStatus == 'Obtained' ? AppTheme.emerald : AppTheme.orange,
                  Icons.public,
                ),
              if (req.inspectionRequired)
                _buildSafeguardBadge(
                  l10n.pillar3InspectionTab,
                  req.inspectionStatus == 'Completed' ? AppTheme.emerald : AppTheme.orange,
                  Icons.fact_check_outlined,
                ),
              if (req.importPermitRequired)
                _buildSafeguardBadge(
                  l10n.pillar4PermitsTab,
                  req.permitStatus == 'Approved' ? AppTheme.emerald : AppTheme.orange,
                  Icons.verified_outlined,
                ),
              if (req.isHazmat)
                _buildSafeguardBadge(
                  l10n.hazardousMaterialsHeader,
                  AppTheme.crimson,
                  Icons.warning_rounded,
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildMetaItem(String label, String value, {Color? color, bool isBadge = false}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 10, color: AppTheme.textMuted),
        ),
        const SizedBox(height: 2),
        if (isBadge)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: (color ?? AppTheme.charcoal).withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Text(
              value,
              style: TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.bold,
                color: color ?? AppTheme.charcoal,
              ),
            ),
          )
        else
          Text(
            value,
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              color: AppTheme.charcoal,
            ),
          ),
      ],
    );
  }

  Widget _buildSafeguardBadge(String text, Color color, IconData icon) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 10, color: color),
          const SizedBox(width: 4),
          Text(
            text,
            style: TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
