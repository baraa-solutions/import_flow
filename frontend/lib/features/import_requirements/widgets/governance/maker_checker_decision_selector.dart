import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';

enum GovernanceDecision { approve, override, reject }

/// Decision selector (Approve, Override, Reject) for Maker-Checker dialog
class MakerCheckerDecisionSelector extends StatelessWidget {
  final GovernanceDecision decision;
  final ValueChanged<GovernanceDecision> onDecisionChanged;

  const MakerCheckerDecisionSelector({
    super.key,
    required this.decision,
    required this.onDecisionChanged,
  });

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          l10n.checkerDecisionLabel,
          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.textSecondary),
        ),
        const SizedBox(height: 6),
        Row(
          children: [
            Expanded(
              child: _buildDecisionCard(
                decisionValue: GovernanceDecision.approve,
                title: l10n.checkerDecisionApprove,
                icon: Icons.check_circle_outline,
                activeColor: AppTheme.emerald,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: _buildDecisionCard(
                decisionValue: GovernanceDecision.override,
                title: l10n.checkerDecisionOverride,
                icon: Icons.shield_outlined,
                activeColor: AppTheme.orange,
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: _buildDecisionCard(
                decisionValue: GovernanceDecision.reject,
                title: l10n.checkerDecisionReject,
                icon: Icons.cancel_outlined,
                activeColor: AppTheme.crimson,
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildDecisionCard({
    required GovernanceDecision decisionValue,
    required String title,
    required IconData icon,
    required Color activeColor,
  }) {
    final isSelected = decision == decisionValue;

    return InkWell(
      onTap: () => onDecisionChanged(decisionValue),
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
        decoration: BoxDecoration(
          color: isSelected ? activeColor.withValues(alpha: 0.1) : AppTheme.surface,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: isSelected ? activeColor : AppTheme.cloudWhite,
            width: isSelected ? 1.5 : 1.0,
          ),
        ),
        child: Column(
          children: [
            Icon(
              icon,
              size: 20,
              color: isSelected ? activeColor : AppTheme.textMuted,
            ),
            const SizedBox(height: 6),
            Text(
              title,
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 11,
                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                color: isSelected ? activeColor : AppTheme.charcoal,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
