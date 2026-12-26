import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/payment_pathway_provider.dart';
import '../../notifications/providers/notifications_provider.dart';
import '../../operational_dashboard/widgets/lifecycle_operations_dashboard_view.dart';
import '../providers/lifecycle_board_provider.dart';
import '../providers/live_polling_provider.dart';
import '../widgets/live_radar_view.dart';

/// Coordinator screen for the Import Lifecycle Operations Board and Live Logistics Radar.
/// Screen 48: "Shipment Lifecycle Operations Board (6 Phases / 25 Steps)"
class LifecycleBoardScreen extends ConsumerStatefulWidget {
  const LifecycleBoardScreen({super.key});

  @override
  ConsumerState<LifecycleBoardScreen> createState() => _LifecycleBoardScreenState();
}

class _LifecycleBoardScreenState extends ConsumerState<LifecycleBoardScreen> {
  int _viewModeIndex = 0; // 0: 6-Phase Kanban Board, 1: Live Logistics Tracking Radar

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.invalidate(lifecycleBoardSummaryProvider);
      ref.invalidate(liveLogisticsTrackingProvider);
      ref.invalidate(livePollingProvider);
      ref.invalidate(paymentPathwayStatusProvider);
    });
  }

  void _refreshAll() {
    ref.invalidate(lifecycleBoardSummaryProvider);
    ref.invalidate(liveLogisticsTrackingProvider);
    ref.invalidate(livePollingProvider);
    ref.invalidate(paymentPathwayStatusProvider);
    // CL-006: تشغيل فحص التنبيهات الحرجة عند كل تحديث يدوي
    ref.read(notificationsProvider.notifier).triggerExpiryCheck();
  }

  Widget _buildViewModeTab({
    required int index,
    required String label,
    required IconData icon,
  }) {
    final isSelected = _viewModeIndex == index;
    final density = ref.watch(displayDensityProvider);
    final textStyleColor = isSelected ? AppTheme.white : AppTheme.white.withValues(alpha: 0.7);

    return InkWell(
      onTap: () {
        if (_viewModeIndex != index) {
          setState(() => _viewModeIndex = index);
        }
      },
      borderRadius: BorderRadius.circular(AppTheme.radiusSm),
      child: Container(
        padding: const EdgeInsetsDirectional.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: isSelected ? AppTheme.cobalt : null,
          borderRadius: BorderRadius.circular(AppTheme.radiusSm),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: density.buttonIconSize - 2,
              color: textStyleColor,
            ),
            const SizedBox(width: 5),
            Text(
              label,
              style: TextStyle(
                color: textStyleColor,
                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                fontSize: 11.5,
                letterSpacing: 0,
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);

    final isArabic = Directionality.of(context) == TextDirection.rtl;

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: PageHeader(
        icon: _viewModeIndex == 0 ? Icons.view_kanban_outlined : Icons.radar_outlined,
        iconColor: AppTheme.cobalt,
        title: _viewModeIndex == 0
            ? (isArabic
                ? 'لوحة تتبع ومتابعة مراحل الشحنات التفاعلية المباشرة (6 مراحل و 25 خطوة)'
                : 'Shipment Lifecycle Operations Board (6 Phases & 25 Steps)')
            : l10n.viewModeLiveRadar,
        elevation: 2,
        actions: [
          // Dual View Switcher Segmented Control
          Container(
            margin: const EdgeInsetsDirectional.symmetric(vertical: 8),
            decoration: BoxDecoration(
              color: AppTheme.black.withValues(alpha: 0.26),
              borderRadius: BorderRadius.circular(AppTheme.radiusMd),
              border: Border.all(color: AppTheme.white.withValues(alpha: 0.24)),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _buildViewModeTab(
                  index: 0,
                  label: isArabic
                      ? 'لوحة مراحل العمليات (6 مراحل)'
                      : 'Operations Lifecycle Board (6 Phases)',
                  icon: Icons.view_kanban_outlined,
                ),
                _buildViewModeTab(
                  index: 1,
                  label: l10n.viewModeLiveRadar,
                  icon: Icons.radar,
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          // CL-004: مؤشر التحديث الحي (يظهر فقط في وضع الرادار)
          if (_viewModeIndex == 1) ...[
            ref.watch(isRefreshingProvider)
                ? const Padding(
                    padding: EdgeInsetsDirectional.symmetric(horizontal: 6),
                    child: SizedBox(
                      width: 16,
                      height: 16,
                      child: AppLoadingState.inline(),
                    ),
                  )
                : ref.watch(refreshCountdownProvider).when(
                    data: (seconds) => Container(
                      margin: const EdgeInsetsDirectional.symmetric(vertical: 10),
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(
                        color: seconds <= 10
                            ? AppTheme.orange.withValues(alpha: 0.3)
                            : AppTheme.white.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(AppTheme.radiusSm),
                        border: Border.all(
                          color: seconds <= 10
                              ? AppTheme.orange.withValues(alpha: 0.5)
                              : AppTheme.white.withValues(alpha: 0.24),
                        ),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            Icons.refresh,
                            size: density.buttonIconSize - 4,
                            color: seconds <= 10 ? AppTheme.orange : AppTheme.white.withValues(alpha: 0.6),
                          ),
                          const SizedBox(width: 4),
                          Text(
                            '\u200E${seconds}s\u200E',
                            style: TextStyle(
                              fontSize: 11.0,
                              color: seconds <= 10 ? AppTheme.orange : AppTheme.white.withValues(alpha: 0.6),
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                      ),
                    ),
                    loading: () => const SizedBox.shrink(),
                    error: (_, __) => const SizedBox.shrink(),
                  ),
            const SizedBox(width: 4),
          ],
          AppButton(
            label: l10n.refreshLiveBoardTooltip,
            icon: Icons.refresh,
            variant: AppButtonVariant.outline,
            size: AppButtonSize.small,
            onPressed: _refreshAll,
          ),
          const SizedBox(width: 6),
          const BackToDashboardButton(),
          const SizedBox(width: 8),
        ],
      ),
      body: SelectionArea(
        child: _viewModeIndex == 0
            ? LifecycleOperationsDashboardView(onRefresh: _refreshAll)
            : LiveRadarView(onRefresh: _refreshAll),
      ),
    );
  }
}
