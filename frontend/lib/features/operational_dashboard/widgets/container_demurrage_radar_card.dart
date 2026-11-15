import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/ltr_text.dart';
import '../../demurrage_detention/models/demurrage_model.dart';
import '../../demurrage_detention/providers/demurrage_provider.dart';
import '../../demurrage_detention/screens/demurrage_detention_screen.dart';

/// Interactive Radar Card for Container Demurrage & Detention Risk.
///
/// Follows strict enterprise design guardrails:
/// - Canonical [AppButton] controls only
/// - Fully tokenized colors via [AppTheme]
/// - Strictly <= 350 lines
/// - BiDi number isolation and [SelectionArea] support
class ContainerDemurrageRadarCard extends ConsumerWidget {
  const ContainerDemurrageRadarCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final radarAsync = ref.watch(containerRadarOverviewProvider);
    final isDark = AppTheme.isDark(context);

    return radarAsync.when(
      loading: () => Container(
        height: 140,
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkSurface : AppTheme.surface,
          borderRadius: BorderRadius.circular(AppTheme.radiusLg),
          border: Border.all(color: isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
        child: const Center(child: CircularProgressIndicator(color: AppTheme.cobalt)),
      ),
      error: (_, __) => const SizedBox.shrink(),
      data: (radar) => SelectionArea(child: _buildRadarCard(context, ref, radar, isDark)),
    );
  }

  Widget _buildRadarCard(
    BuildContext context,
    WidgetRef ref,
    ContainerRadarOverviewModel radar,
    bool isDark,
  ) {
    final l = context.l10n;
    final isCritical = radar.criticalOverdueCount > 0;
    final isWarning = radar.warningContainersCount > 0;
    final iconColor = isCritical ? AppTheme.crimson : (isWarning ? AppTheme.orange : AppTheme.emerald);
    final borderColor = isCritical
        ? AppTheme.crimson.withValues(alpha: 0.5)
        : (isWarning ? AppTheme.orange.withValues(alpha: 0.5) : (isDark ? AppTheme.darkBorder : AppTheme.border));

    return Container(
      key: const Key('containerDemurrageRadarCard'),
      padding: const EdgeInsetsDirectional.fromSTEB(16, 14, 16, 14),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkSurface : AppTheme.surface,
        borderRadius: BorderRadius.circular(AppTheme.radiusLg),
        border: Border.all(color: borderColor, width: isCritical ? 1.5 : 1.0),
        boxShadow: [
          BoxShadow(
            color: AppTheme.charcoal.withValues(alpha: 0.04),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          LayoutBuilder(
            builder: (context, constraints) {
              final isCompact = constraints.maxWidth < 600;
              final buttons = Row(
                mainAxisSize: isCompact ? MainAxisSize.max : MainAxisSize.min,
                mainAxisAlignment: isCompact ? MainAxisAlignment.end : MainAxisAlignment.start,
                children: [
                  AppButton(
                    key: const Key('refreshDemurrageRadarBtn'),
                    label: l.refresh,
                    icon: Icons.refresh_rounded,
                    size: AppButtonSize.small,
                    variant: AppButtonVariant.secondary,
                    onPressed: () => ref.invalidate(containerRadarOverviewProvider),
                  ),
                  const SizedBox(width: 8),
                  AppButton(
                    key: const Key('openDemurrageRadarBtn'),
                    label: l.demurrageRadarOpenScreenBtn,
                    icon: Icons.open_in_new_rounded,
                    size: AppButtonSize.small,
                    variant: AppButtonVariant.primary,
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute(builder: (_) => const DemurrageDetentionScreen()),
                    ),
                  ),
                ],
              );

              final headerInfo = Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: iconColor.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                    ),
                    child: Icon(Icons.radar_rounded, color: iconColor, size: 20),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          l.demurrageRadarCardTitle,
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.bold,
                            color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary,
                          ),
                          overflow: TextOverflow.ellipsis,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          l.demurrageRadarCardSubtitle,
                          style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                ],
              );

              if (isCompact) {
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    headerInfo,
                    const SizedBox(height: 10),
                    buttons,
                  ],
                );
              }

              return Row(
                children: [
                  Expanded(child: headerInfo),
                  const SizedBox(width: 8),
                  buttons,
                ],
              );
            },
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: [
              _buildKpiBadge(l.demurrageRadarSafeBadge, radar.safeContainersCount, AppTheme.emerald, Icons.check_circle_rounded, isDark),
              _buildKpiBadge(l.demurrageRadarWarningBadge, radar.warningContainersCount, AppTheme.orange, Icons.warning_amber_rounded, isDark),
              _buildKpiBadge(l.demurrageRadarActiveFinesBadge, radar.criticalOverdueCount, AppTheme.crimson, Icons.error_rounded, isDark),
              _buildKpiBadge(l.demurrageRadarReturnedBadge, radar.returnedContainersCount, isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary, Icons.assignment_turned_in_rounded, isDark),
            ],
          ),
          if (radar.totalEstimatedExposureEgp > 0) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
                border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.priority_high_rounded, color: AppTheme.crimson, size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      l.demurrageRadarExposureBanner(
                        '\u200E${radar.totalAccruedDemurrageUsd.toStringAsFixed(2)}\u200F',
                        '\u200E${radar.totalAccruedStorageEgp.toStringAsFixed(0)}\u200F',
                        '\u200E${radar.totalEstimatedExposureEgp.toStringAsFixed(0)}\u200F',
                      ),
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: AppTheme.crimson),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 12),
          if (radar.radarItems.isEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(vertical: 20),
              decoration: BoxDecoration(
                color: isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt,
                borderRadius: BorderRadius.circular(AppTheme.radiusMd),
              ),
              child: Center(
                child: Text(
                  l.demurrageRadarEmptyState,
                  style: TextStyle(fontSize: 12, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                ),
              ),
            )
          else
            SizedBox(
              height: 148,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: radar.radarItems.length,
                separatorBuilder: (_, __) => const SizedBox(width: 10),
                itemBuilder: (ctx, idx) => _buildContainerCard(ctx, radar.radarItems[idx], isDark),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildKpiBadge(String title, int count, Color color, IconData icon, bool isDark) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(10, 5, 10, 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: 6),
          Text('$title: ', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary)),
          Text('\u200E$count\u200F', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: color)),
        ],
      ),
    );
  }

  Widget _buildContainerCard(BuildContext context, ContainerRadarItemModel item, bool isDark) {
    final l = context.l10n;
    final statusColor = _parseStatusColor(item.colorCode, item.radarStatus);
    final statusLabel = _resolveStatusLabel(l, item);
    final alertMessage = _resolveAlertMessage(l, item);
    final progress = item.demurrageFreeDays > 0 ? (item.demurrageDaysConsumed / item.demurrageFreeDays).clamp(0.0, 1.0) : 1.0;

    return Container(
      key: Key('radar_item_${item.containerNumber}'),
      width: 320,
      padding: const EdgeInsetsDirectional.fromSTEB(12, 10, 12, 10),
      decoration: BoxDecoration(
        color: isDark ? AppTheme.darkElevatedSurface : AppTheme.surfaceAlt,
        borderRadius: BorderRadius.circular(AppTheme.radiusMd),
        border: Border.all(color: statusColor.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              const Icon(Icons.inventory_2_rounded, size: 15, color: AppTheme.cobalt),
              const SizedBox(width: 5),
              Expanded(
                child: LtrText(item.containerNumber, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12), overflow: TextOverflow.ellipsis),
              ),
              const SizedBox(width: 6),
              Flexible(
                child: Container(
                  padding: const EdgeInsetsDirectional.fromSTEB(6, 2, 6, 2),
                  decoration: BoxDecoration(color: statusColor.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(AppTheme.radiusSm)),
                  child: Text(statusLabel, style: TextStyle(color: statusColor, fontSize: 10, fontWeight: FontWeight.bold), maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
              ),
            ],
          ),
          Text('${item.carrierName} • ${item.importFileCode}', style: TextStyle(fontSize: 11, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary), overflow: TextOverflow.ellipsis),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(l.demurrageRadarCarrierFreeDays, style: TextStyle(fontSize: 10, color: isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary), overflow: TextOverflow.ellipsis),
                  ),
                  Text(l.demurrageRadarDaysCount(item.demurrageDaysConsumed, item.demurrageFreeDays), style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold)),
                ],
              ),
              const SizedBox(height: 3),
              ClipRRect(
                borderRadius: BorderRadius.circular(2),
                child: LinearProgressIndicator(
                  value: progress,
                  backgroundColor: isDark ? AppTheme.darkBorder : AppTheme.border,
                  valueColor: AlwaysStoppedAnimation<Color>(
                    item.demurrageDaysRemaining <= 0 ? AppTheme.crimson : (item.demurrageDaysRemaining <= 4 ? AppTheme.orange : AppTheme.emerald),
                  ),
                  minHeight: 4,
                ),
              ),
            ],
          ),
          Text(alertMessage, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: statusColor), maxLines: 1, overflow: TextOverflow.ellipsis),
        ],
      ),
    );
  }

  String _resolveStatusLabel(AppLocalizations l, ContainerRadarItemModel item) {
    if (l.isArabic) return item.statusLabelAr;
    if (item.radarStatus.contains('SAFE') && !item.radarStatus.contains('RETURNED')) return l.demurrageRadarStatusSafe;
    if (item.radarStatus.contains('WARNING')) return l.demurrageRadarStatusWarning;
    if (item.radarStatus.contains('CRITICAL')) return l.demurrageRadarStatusCritical;
    if (item.radarStatus.contains('RETURNED')) return l.demurrageRadarStatusReturned;
    return item.statusLabelAr;
  }

  String _resolveAlertMessage(AppLocalizations l, ContainerRadarItemModel item) {
    if (l.isArabic) return item.alertMessageAr;
    if (item.radarStatus.contains('CRITICAL')) {
      final days = item.demurrageDaysConsumed > item.demurrageFreeDays ? item.demurrageDaysConsumed - item.demurrageFreeDays : 1;
      return 'Fine Risk: Exceeded by $days days! Expedite unstuffing & return.';
    }
    if (item.radarStatus.contains('WARNING')) return 'Warning: Only ${item.demurrageDaysRemaining} free days left before fines apply.';
    if (item.radarStatus.contains('RETURNED')) return 'Container ${item.containerNumber} returned safely to shipping line.';
    return 'Safe: Container is within free time (${item.demurrageDaysRemaining} days remaining).';
  }

  Color _parseStatusColor(String hex, String status) {
    if (status.contains('CRITICAL') || hex.toUpperCase().contains('C0392B')) return AppTheme.crimson;
    if (status.contains('WARNING') || hex.toUpperCase().contains('E67E22')) return AppTheme.orange;
    if (status.contains('RETURNED') || hex.toUpperCase().contains('7F8C8D')) return AppTheme.textSecondary;
    return AppTheme.emerald;
  }
}
