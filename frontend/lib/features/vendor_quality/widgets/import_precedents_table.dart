import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../models/inspection_gate_model.dart';
import '../vendor_quality_provider.dart';

/// 4th Tab: Import Precedents Hub (سجل السوابق الجمركية والمطابقة).
/// Displays historical releases, Declaration 46 records, and passed PSI certificates.
/// Strict < 250 lines, canonical AppTheme tokens, SelectionArea.
class ImportPrecedentsTable extends ConsumerWidget {
  const ImportPrecedentsTable({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final precedentsAsync = ref.watch(customsPrecedentsProvider);
    final l10n = context.l10n;

    return precedentsAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => Center(
        child: Text(
          l10n.vendorQualityLoadError(e),
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(13),
            color: AppTheme.crimson,
          ),
        ),
      ),
      data: (items) {
        if (items.isEmpty) {
          return Center(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.history_edu_rounded, size: 48, color: AppTheme.textSecondaryOf(context)),
                const SizedBox(height: 12),
                Text(
                  l10n.vendorQualityPrecedentsEmptyTitle,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    color: AppTheme.textSecondaryOf(context),
                  ),
                ),
              ],
            ),
          );
        }

        return SelectionArea(
          child: ListView.builder(
            padding: const EdgeInsetsDirectional.all(16.0),
            itemCount: items.length,
            itemBuilder: (ctx, idx) => _buildPrecedentCard(ctx, items[idx], l10n),
          ),
        );
      },
    );
  }

  Widget _buildPrecedentCard(
    BuildContext context,
    CustomsPrecedentModel item,
    AppLocalizations l10n,
  ) {
    final isPassed = item.psiResult == 'PASSED' ||
        item.psiResult == 'WAIVED' ||
        item.sampleTestStatus == 'Approved' ||
        item.sampleTestStatus == 'Pre-Shipment Passed';

    final statusColor = isPassed ? AppTheme.emerald : AppTheme.cobalt;

    return Container(
      margin: const EdgeInsetsDirectional.only(bottom: 12.0),
      padding: const EdgeInsetsDirectional.all(16.0),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(8.0),
        border: Border.all(color: AppTheme.border),
        boxShadow: [
          BoxShadow(
            color: AppTheme.charcoal.withValues(alpha: 0.03),
            blurRadius: 4,
            offset: const Offset(0, 1),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8.0, vertical: 4.0),
                decoration: BoxDecoration(
                  color: AppTheme.cobaltLight.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(4.0),
                ),
                child: Text(
                  item.importFileCode,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(12),
                    fontWeight: FontWeight.bold,
                    color: AppTheme.cobalt,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  item.supplierName,
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(13),
                    fontWeight: FontWeight.w600,
                    color: AppTheme.textPrimaryOf(context),
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              Container(
                padding: const EdgeInsetsDirectional.symmetric(horizontal: 8.0, vertical: 3.0),
                decoration: BoxDecoration(
                  color: statusColor.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(12.0),
                ),
                child: Text(
                  item.sampleTestStatus ?? item.psiResult ?? 'Approved',
                  style: TextStyle(
                    fontSize: DisplayDensityMode.clampFontSize(11),
                    fontWeight: FontWeight.bold,
                    color: statusColor,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 16.0,
            runSpacing: 8.0,
            children: [
              if (item.hsCode != null && item.hsCode!.isNotEmpty)
                _buildInfoBadge(context, Icons.tag_rounded, '${l10n.vendorQualityColHsCode}: ${item.hsCode}'),
              if (item.declaration46No != null && item.declaration46No!.isNotEmpty)
                _buildInfoBadge(
                  context,
                  Icons.receipt_long_rounded,
                  '${l10n.vendorQualityColDec46}: ${item.declaration46No}',
                ),
              if (item.psiCertificateNumber != null && item.psiCertificateNumber!.isNotEmpty)
                _buildInfoBadge(
                  context,
                  Icons.verified_user_rounded,
                  '${item.psiAgency ?? "PSI"}: ${item.psiCertificateNumber}',
                ),
              if (item.isSampleDrawn && item.samplingRecordNo != null)
                _buildInfoBadge(
                  context,
                  Icons.science_rounded,
                  'Sample: ${item.samplingRecordNo}',
                ),
              if (item.releaseDate != null && item.releaseDate!.isNotEmpty)
                _buildInfoBadge(
                  context,
                  Icons.event_available_rounded,
                  '${l10n.vendorQualityColDate}: ${item.releaseDate}',
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildInfoBadge(BuildContext context, IconData icon, String text) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 14, color: AppTheme.textSecondaryOf(context)),
        const SizedBox(width: 4),
        Text(
          text,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(12),
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
      ],
    );
  }
}
