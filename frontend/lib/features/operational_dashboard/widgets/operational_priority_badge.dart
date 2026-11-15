import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import 'operational_format_helper.dart';

/// Badge widget representing shipment or task priority.
class OperationalPriorityBadge extends StatelessWidget {
  final String priority;
  final AppLocalizations? l;

  const OperationalPriorityBadge({
    super.key,
    required this.priority,
    this.l,
  });

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final loc = l ?? context.l10n;

    Color bg = isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt;
    Color fg = isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary;
    if (priority == 'High') {
      bg = isDark ? AppTheme.orangeLight : AppTheme.warningBackground;
      fg = isDark ? AppTheme.orange : AppTheme.wcagOrange;
    } else if (priority == 'Critical') {
      bg = isDark ? AppTheme.crimsonLight : AppTheme.dangerBackground;
      fg = isDark ? AppTheme.crimson : AppTheme.wcagCrimson;
    } else if (priority == 'Medium') {
      bg = isDark ? AppTheme.cobaltLight : AppTheme.infoBackground;
      fg = isDark ? AppTheme.cobalt : AppTheme.wcagCobalt;
    }

    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 3, 8, 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      ),
      child: Text(
        OperationalFormatHelper.getPriorityLabel(priority, loc),
        style: TextStyle(
          fontWeight: FontWeight.bold,
          color: fg,
          fontSize: 11,
        ),
      ),
    );
  }
}
