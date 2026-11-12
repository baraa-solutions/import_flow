import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/metric_card.dart';
import '../deposits_recovery_provider.dart';

class PendingRecoveryStrip extends ConsumerWidget {
  const PendingRecoveryStrip({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final metricsAsync = ref.watch(depositRecoveryMetricsProvider);
    final m = metricsAsync.value ?? DepositRecoveryMetricsModel.empty;

    final metrics = [
      MetricCardData(
        title: l10n.depositsRecoveryMetricTotal,
        value: '${m.totalDepositsCount}',
        icon: Icons.account_balance_wallet_rounded,
        color: AppTheme.cobalt,
      ),
      MetricCardData(
        title: l10n.depositsRecoveryMetricPendingRecovery,
        value: '${m.pendingRecoveryAmountEgp.toStringAsFixed(0)} ${l10n.egpCurrency}',
        icon: Icons.hourglass_top_rounded,
        color: AppTheme.orange,
      ),
      MetricCardData(
        title: l10n.depositsRecoveryMetricRecovered,
        value: '${m.recoveredAmountEgp.toStringAsFixed(0)} ${l10n.egpCurrency}',
        icon: Icons.check_circle_outline_rounded,
        color: AppTheme.emerald,
      ),
      MetricCardData(
        title: l10n.depositsRecoveryMetricDeductions,
        value: '${m.totalDeductionsEgp.toStringAsFixed(0)} ${l10n.egpCurrency}',
        icon: Icons.cleaning_services_rounded,
        color: AppTheme.crimson,
      ),
      MetricCardData(
        title: l10n.depositsRecoveryMetricActiveBankLg,
        value: '${m.activeBankLgCount}',
        icon: Icons.security_rounded,
        color: AppTheme.charcoal,
      ),
    ];

    return SelectionArea(
      child: MetricCardStrip(metrics: metrics),
    );
  }
}
