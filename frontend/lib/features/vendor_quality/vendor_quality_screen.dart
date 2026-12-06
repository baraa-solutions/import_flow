import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/density_provider.dart';
import '../../core/widgets/back_to_dashboard_button.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/master_data_toolbar.dart';
import '../../core/widgets/page_header.dart';
import 'vendor_quality_provider.dart';
import 'widgets/import_precedents_table.dart';
import 'widgets/inspection_feasibility_banner.dart';
import 'widgets/inspection_shipment_selector.dart';
import 'widgets/new_vendor_assessment_dialog.dart';
import 'widgets/psi_certificate_uploader_card.dart';
import 'widgets/vendor_historical_ranking_table.dart';
import 'widgets/vendor_scorecard_radar_chart.dart';

/// Coordinator Screen: Pre-Shipment Inspection (PSI) & Vendor Quality Rating (Type B).
/// Upgraded to Smart Inspection Decision Gate with Parallel UI Decomposition.
/// Strict < 200 lines, Canonical AppTheme, SelectionArea.
class VendorQualityScreen extends ConsumerStatefulWidget {
  const VendorQualityScreen({super.key});

  @override
  ConsumerState<VendorQualityScreen> createState() => _VendorQualityScreenState();
}

class _VendorQualityScreenState extends ConsumerState<VendorQualityScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final l10n = context.l10n;
    final assessmentsAsync = ref.watch(vendorQualityProvider);

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAlt,
        appBar: PageHeader(
          title: l10n.vendorQualityTitle,
          subtitle: l10n.vendorQualitySubtitle,
          icon: Icons.fact_check_rounded,
          actions: [
            AppButton(
              label: l10n.vendorQualityRefreshBtn,
              icon: Icons.refresh,
              variant: AppButtonVariant.ghost,
              onPressed: () {
                ref.invalidate(vendorQualityProvider);
                ref.invalidate(vendorRankingsProvider);
                ref.invalidate(activeInspectionGateProvider);
                ref.invalidate(customsPrecedentsProvider);
              },
            ),
            const SizedBox(width: 8),
            AppButton(
              label: l10n.vendorQualityNewAssessmentBtn,
              icon: Icons.add_task_rounded,
              variant: AppButtonVariant.primary,
              onPressed: () => NewVendorAssessmentDialog.show(context),
            ),
            const SizedBox(width: 8),
            const BackToDashboardButton(),
            const SizedBox(width: 8),
          ],
        ),
        body: Column(
          children: [
            Padding(
              padding: EdgeInsetsDirectional.symmetric(
                horizontal: density.contentPadding.left,
                vertical: density.byDensity(8.0, 6.0, 4.0),
              ),
              child: MasterDataToolbarWidget(
                moduleEndpoint: 'api/v1/vendor-quality',
                title: l10n.vendorQualityToolbarTitle,
                onRefreshNeeded: () {
                  ref.invalidate(vendorQualityProvider);
                  ref.invalidate(vendorRankingsProvider);
                  ref.invalidate(activeInspectionGateProvider);
                  ref.invalidate(customsPrecedentsProvider);
                },
              ),
            ),
            Padding(
              padding: EdgeInsetsDirectional.fromSTEB(
                density.contentPadding.left,
                0.0,
                density.contentPadding.right,
                density.byDensity(8.0, 6.0, 4.0),
              ),
              child: Column(
                children: [
                  const InspectionShipmentSelector(),
                  SizedBox(height: density.byDensity(8.0, 6.0, 4.0)),
                  InspectionFeasibilityBanner(
                    onViewPrecedents: () => _tabController.animateTo(3),
                  ),
                ],
              ),
            ),
            Container(
              color: AppTheme.surface,
              child: TabBar(
                controller: _tabController,
                labelColor: AppTheme.cobalt,
                indicatorColor: AppTheme.cobalt,
                tabs: [
                  Tab(icon: const Icon(Icons.analytics_rounded), text: l10n.vendorQualityTabScorecards),
                  Tab(icon: const Icon(Icons.verified_user_rounded), text: l10n.vendorQualityTabPsi),
                  Tab(icon: const Icon(Icons.leaderboard_rounded), text: l10n.vendorQualityTabHistoricalRanking),
                  Tab(icon: const Icon(Icons.history_edu_rounded), text: l10n.vendorQualityTabPrecedents),
                ],
              ),
            ),
            Expanded(
              child: assessmentsAsync.when(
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
                data: (items) => TabBarView(
                  controller: _tabController,
                  children: [
                    _buildScorecardsTab(items, l10n, density),
                    _buildPsiCertificatesTab(items, l10n, density),
                    const VendorHistoricalRankingTable(),
                    const ImportPrecedentsTable(),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildScorecardsTab(
    List<VendorQualityModel> items,
    AppLocalizations l10n,
    DisplayDensityMode density,
  ) {
    if (items.isEmpty) {
      return Center(
        child: Text(
          l10n.vendorQualityEmptyScorecards,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(13),
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
      );
    }
    return ListView.builder(
      padding: density.contentPadding,
      itemCount: items.length,
      itemBuilder: (ctx, idx) => VendorScorecardRadarChart(assessment: items[idx]),
    );
  }

  Widget _buildPsiCertificatesTab(
    List<VendorQualityModel> items,
    AppLocalizations l10n,
    DisplayDensityMode density,
  ) {
    if (items.isEmpty) {
      return Center(
        child: Text(
          l10n.vendorQualityEmptyPsi,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(13),
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
      );
    }
    return ListView.builder(
      padding: density.contentPadding,
      itemCount: items.length,
      itemBuilder: (ctx, idx) => PsiCertificateUploaderCard(assessment: items[idx]),
    );
  }
}
