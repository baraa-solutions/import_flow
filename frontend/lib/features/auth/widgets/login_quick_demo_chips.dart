import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/copyable_data_helper.dart';

/// Quick demo login chips for development and testing environments.
/// Enforces the 400-line ceiling on LoginScreen.
class LoginQuickDemoChips extends StatelessWidget {
  final ValueChanged<String> onQuickFill;

  const LoginQuickDemoChips({
    super.key,
    required this.onQuickFill,
  });

  static String demoSecretFor(String user) {
    if (kReleaseMode) return '';
    final base = user == 'operator1' ? 'operator' : user;
    return '$base' '123';
  }

  @override
  Widget build(BuildContext context) {
    if (kReleaseMode) return const SizedBox.shrink();
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const SizedBox(height: 24),
        Divider(color: isDark ? AppTheme.darkBorder : AppTheme.borderOf(context)),
        const SizedBox(height: 12),
        Text(
          l.loginQuickDemoAccess,
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w600,
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            _buildChip(
              context: context,
              icon: Icons.admin_panel_settings_rounded,
              color: AppTheme.crimson,
              roleLabel: l.loginRoleAdmin,
              username: 'admin',
              l: l,
            ),
            _buildChip(
              context: context,
              icon: Icons.manage_accounts_rounded,
              color: AppTheme.cobalt,
              roleLabel: l.loginRoleManager,
              username: 'manager',
              l: l,
            ),
            _buildChip(
              context: context,
              icon: Icons.badge_rounded,
              color: AppTheme.emerald,
              roleLabel: l.loginRoleSpecialist,
              username: 'operator1',
              l: l,
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildChip({
    required BuildContext context,
    required IconData icon,
    required Color color,
    required String roleLabel,
    required String username,
    required AppLocalizations l,
  }) {
    return Container(
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: color.withValues(alpha: 0.28)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          InkWell(
            onTap: () => onQuickFill(username),
            borderRadius: const BorderRadiusDirectional.horizontal(
              start: Radius.circular(20),
              end: Radius.circular(4),
            ).resolve(Directionality.of(context)),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 6),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 14, color: color),
                  const SizedBox(width: 6),
                  Text(
                    roleLabel,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                      color: color,
                    ),
                  ),
                ],
              ),
            ),
          ),
          InkWell(
            onTap: () => CopyHelper.copy(
              context,
              '$username (${demoSecretFor(username)})',
              customMessage: l.loginDemoCredentialsCopied,
            ),
            borderRadius: const BorderRadiusDirectional.horizontal(
              start: Radius.circular(4),
              end: Radius.circular(20),
            ).resolve(Directionality.of(context)),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 6),
              child: Tooltip(
                message: l.loginDemoCredentialsTooltip,
                child: Icon(Icons.copy_rounded, size: 13, color: color.withValues(alpha: 0.85)),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
