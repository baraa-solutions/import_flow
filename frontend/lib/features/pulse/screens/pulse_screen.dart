import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/providers/navigation_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../models/pulse_model.dart';
import '../providers/pulse_provider.dart';

/// Today's Operational Pulse screen displaying active shipments and the 3 smart alerts.
class PulseScreen extends ConsumerWidget {
  const PulseScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isAr = ref.watch(localeProvider).languageCode == 'ar';
    final density = ref.watch(displayDensityProvider);
    final pulseAsync = ref.watch(pulseTodayProvider);

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          icon: Icons.monitor_heart_outlined,
          iconColor: AppTheme.cobalt,
          title: isAr ? 'نبضة اليوم — الملخص التشغيلي' : "Today's Operational Pulse",
          subtitle: isAr ? 'أهم الشحنات النشطة والتنبيهات الثلاثة الحرجة' : 'Live shipments & 3 smart alerts',
          actions: [
            IconButton(
              icon: Icon(Icons.refresh, color: AppTheme.white, size: density.buttonIconSize),
              tooltip: isAr ? 'تحديث' : 'Refresh',
              onPressed: () => ref.invalidate(pulseTodayProvider),
            ),
            const BackToDashboardButton(),
            const SizedBox(width: 12),
          ],
        ),
        body: pulseAsync.when(
          loading: () => const AppLoadingState(),
          error: (err, _) => AppErrorState(
            message: ApiErrorText.of(context.l10n, err),
            onRetry: () => ref.invalidate(pulseTodayProvider),
          ),
          data: (pulse) => SingleChildScrollView(
            padding: const EdgeInsetsDirectional.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                MetricCardStrip(
                  metrics: [
                    MetricCardData(
                      title: isAr ? 'ملفات شحن نشطة' : 'Active Files',
                      value: '${pulse.activeFilesCount}',
                      icon: Icons.folder_open_outlined,
                      color: AppTheme.cobalt,
                      onTap: () => selectNavigationIndex(ref, 1),
                    ),
                    MetricCardData(
                      title: isAr ? 'تنبيهات حرجة' : 'Critical Alerts',
                      value: '${pulse.criticalCount}',
                      icon: Icons.crisis_alert_outlined,
                      color: AppTheme.crimson,
                    ),
                    MetricCardData(
                      title: isAr ? 'تحذيرات التكلفة والمعلّقات' : 'Cost & Pending Warnings',
                      value: '${pulse.warningCount}',
                      icon: Icons.warning_amber_rounded,
                      color: AppTheme.orange,
                    ),
                    MetricCardData(
                      title: isAr ? 'مغلق مع بنود معلّقة' : 'Closed With Pending Items',
                      value: '${pulse.pendingClosureCount}',
                      icon: Icons.pending_actions_outlined,
                      color: AppTheme.charcoal,
                      onTap: () => selectNavigationIndex(ref, 30),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: _AlertSectionCard(
                        title: isAr ? '1. أرضيات تنتهي خلال 48 ساعة' : '1. Demurrage <= 48h',
                        icon: Icons.timer_outlined,
                        color: AppTheme.crimson,
                        emptyLabel: isAr ? 'لا توجد حاويات قريبة من الغرامة' : 'No expiring free time',
                        onOpenModule: () => selectNavigationIndex(ref, 44),
                        openLabel: isAr ? 'فتح رادار الأرضيات' : 'Open Demurrage Radar',
                        items: pulse.demurrageAlerts
                            .map(
                              (d) => '${d.importFileCode} — ${d.carrierName} (${d.daysRemaining}d)',
                            )
                            .toList(),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _AlertSectionCard(
                        title: isAr ? '2. تجاوز التكلفة >= 10%' : '2. Cost Overrun >= 10%',
                        icon: Icons.trending_up_outlined,
                        color: AppTheme.orange,
                        emptyLabel: isAr ? 'لا توجد انحرافات تكلفة' : 'No cost overruns',
                        onOpenModule: () => selectNavigationIndex(ref, 29),
                        openLabel: isAr ? 'فتح التسوية المالية' : 'Open Settlement',
                        items: pulse.costOverruns
                            .map(
                              (c) => '${c.importFileCode} — +${c.variancePct.toStringAsFixed(1)}%',
                            )
                            .toList(),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _AlertSectionCard(
                        title: isAr ? '3. مستندات ناقصة قبل الإفراج' : '3. Missing Docs Blocking Release',
                        icon: Icons.description_outlined,
                        color: AppTheme.cobalt,
                        emptyLabel: isAr ? 'المستندات مكتملة' : 'All docs received',
                        onOpenModule: () => selectNavigationIndex(ref, 51),
                        openLabel: isAr ? 'فتح أرشيف المستندات' : 'Open Docs Archive',
                        items: pulse.missingDocs
                            .map((m) => '${m.importFileCode} — ${m.docName} (${m.status})')
                            .toList(),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                _buildActiveFilesCard(context, ref, pulse, isAr),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildActiveFilesCard(
    BuildContext context,
    WidgetRef ref,
    TodayPulseModel pulse,
    bool isAr,
  ) {
    return Container(
      padding: const EdgeInsetsDirectional.all(16),
      decoration: AppTheme.cardDecorationOf(context),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.local_shipping_outlined, color: AppTheme.cobalt, size: 18),
              const SizedBox(width: 8),
              Text(
                isAr ? 'الشحنات النشطة الآن' : 'Active Shipments Today',
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: DisplayDensityMode.clampFontSize(14),
                  color: AppTheme.textPrimaryOf(context),
                ),
              ),
              const Spacer(),
              AppButton(
                label: isAr ? 'كل ملفات الشحن' : 'All Import Files',
                variant: AppButtonVariant.outline,
                size: AppButtonSize.small,
                onPressed: () => selectNavigationIndex(ref, 1),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (pulse.activeFiles.isEmpty)
            AppEmptyState(
              message: isAr ? 'لا توجد ملفات نشطة حالياً' : 'No active import files',
              icon: Icons.folder_off_outlined,
            )
          else
            ...pulse.activeFiles.map(
              (f) => Container(
                margin: const EdgeInsetsDirectional.only(bottom: 8),
                padding: const EdgeInsetsDirectional.all(10),
                decoration: BoxDecoration(
                  color: AppTheme.surfaceAltOf(context),
                  borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                  border: Border.all(color: AppTheme.borderOf(context)),
                ),
                child: Row(
                  children: [
                    Directionality(
                      textDirection: TextDirection.ltr,
                      child: Text(
                        f.importFileCode,
                        style: const TextStyle(fontWeight: FontWeight.bold),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        '${f.supplierName} — ${f.currentStage}',
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: DisplayDensityMode.clampFontSize(12),
                          color: AppTheme.textSecondaryOf(context),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    AppStatusBadge.fromStatus(status: f.status),
                    const SizedBox(width: 10),
                    Text(
                      '${f.progressPercent.toStringAsFixed(0)}%',
                      style: const TextStyle(fontWeight: FontWeight.bold),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _AlertSectionCard extends StatelessWidget {
  final String title;
  final IconData icon;
  final Color color;
  final List<String> items;
  final String emptyLabel;
  final VoidCallback onOpenModule;
  final String openLabel;

  const _AlertSectionCard({
    required this.title,
    required this.icon,
    required this.color,
    required this.items,
    required this.emptyLabel,
    required this.onOpenModule,
    required this.openLabel,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsetsDirectional.all(14),
      decoration: AppTheme.cardDecorationOf(context),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: color, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  title,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    color: AppTheme.textPrimaryOf(context),
                  ),
                ),
              ),
              AppStatusBadge(
                label: '${items.length}',
                severity: items.isEmpty ? AppSeverity.success : AppSeverity.danger,
                size: AppStatusBadgeSize.small,
              ),
            ],
          ),
          const SizedBox(height: 10),
          if (items.isEmpty)
            Text(
              emptyLabel,
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(12),
                color: AppTheme.textSecondaryOf(context),
              ),
            )
          else
            ...items.take(6).map(
                  (line) => Padding(
                    padding: const EdgeInsetsDirectional.only(bottom: 6),
                    child: Text(
                      '• $line',
                      style: TextStyle(
                        fontSize: DisplayDensityMode.clampFontSize(12),
                        color: AppTheme.textPrimaryOf(context),
                      ),
                    ),
                  ),
                ),
          const SizedBox(height: 10),
          AppButton(
            label: openLabel,
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            onPressed: onOpenModule,
          ),
        ],
      ),
    );
  }
}
