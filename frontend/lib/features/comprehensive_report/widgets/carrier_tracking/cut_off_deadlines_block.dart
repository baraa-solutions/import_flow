import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../models/carrier_booking_dossier_model.dart';

/// Precision Cut-off deadlines & Port Terminals block.
class CutOffDeadlinesBlock extends StatelessWidget {
  final CutOffDatesModel cutoffs;

  const CutOffDeadlinesBlock({
    super.key,
    required this.cutoffs,
  });

  @override
  Widget build(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final textPrimary = AppTheme.textPrimaryOf(context);
    final borderColor = AppTheme.borderOf(context);

    final docCut = cutoffs.docCutoffDate ?? '—';
    final vgmCut = cutoffs.vgmCutoffDate ?? '—';
    final gateCut = cutoffs.cargoCutoffDate ?? '—';
    final earliestGate = cutoffs.earliestGateInDate ?? '—';
    final polTerminal = cutoffs.polTerminalName ?? '—';
    final podTerminal = cutoffs.podTerminalName ?? '—';

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.surfaceAltOf(context),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor, width: 0.8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.schedule_outlined, size: 15, color: AppTheme.orange),
              const SizedBox(width: 6),
              Text(
                isAr ? 'المواعيد النهائية للشحن ومحطات الموانئ' : 'Precision Cut-offs & Port Terminals',
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(12),
                  fontWeight: FontWeight.bold,
                  color: textPrimary,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          LayoutBuilder(
            builder: (context, constraints) {
              final itemWidth = constraints.maxWidth < 650
                  ? constraints.maxWidth
                  : (constraints.maxWidth - 24) / 3;

              final items = [
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'الموعد النهائي للمستندات' : 'Doc Cut-off',
                  value: docCut,
                  icon: Icons.description_outlined,
                  accentColor: AppTheme.cobalt,
                ),
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'الموعد النهائي للوزن المعتمد' : 'VGM Cut-off',
                  value: vgmCut,
                  icon: Icons.scale_outlined,
                  accentColor: AppTheme.orange,
                ),
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'الموعد النهائي لدخول الحاوية' : 'Cargo Gate-in Cut-off',
                  value: gateCut,
                  icon: Icons.meeting_room_outlined,
                  accentColor: AppTheme.crimson,
                ),
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'أبكر موعد لدخول البوابة' : 'Earliest Gate-in Date',
                  value: earliestGate,
                  icon: Icons.login_outlined,
                  accentColor: AppTheme.emerald,
                ),
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'محطة ميناء الشحن' : 'POL Terminal',
                  value: polTerminal,
                  icon: Icons.anchor_outlined,
                  accentColor: AppTheme.cobalt,
                ),
                _buildDeadlineBadge(
                  context,
                  title: isAr ? 'محطة ميناء الوصول' : 'POD Terminal',
                  value: podTerminal,
                  icon: Icons.location_on_outlined,
                  accentColor: AppTheme.emerald,
                ),
              ];

              return Wrap(
                spacing: 12,
                runSpacing: 10,
                children: items.map((w) => SizedBox(width: itemWidth, child: w)).toList(),
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildDeadlineBadge(
    BuildContext context, {
    required String title,
    required String value,
    required IconData icon,
    required Color accentColor,
  }) {
    final cardBg = AppTheme.surfaceOf(context);
    final borderColor = AppTheme.borderOf(context);
    final textPrimary = AppTheme.textPrimaryOf(context);
    final textSecondary = AppTheme.textSecondaryOf(context);

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: cardBg,
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: borderColor, width: 0.8),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(6),
            decoration: BoxDecoration(
              color: accentColor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(AppTheme.radiusSm),
            ),
            child: Icon(icon, size: 14, color: accentColor),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  title,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11),
                    color: textSecondary,
                    fontWeight: FontWeight.w500,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(
                    value,
                    style: TextStyle(
                      fontSize: DisplayDensityMode.clampFontSize(12),
                      color: textPrimary,
                      fontWeight: FontWeight.bold,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
