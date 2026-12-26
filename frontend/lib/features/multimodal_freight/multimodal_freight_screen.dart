import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/localization/api_error_text.dart';
import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/density_provider.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/import_file_scope_selector.dart';
import '../../core/widgets/master_data_toolbar.dart';
import '../../core/widgets/page_header.dart';
import '../air_freight/widgets/air_freight_panel.dart';
import 'multimodal_freight_provider.dart';
import 'widgets/air_freight_details_card.dart';
import 'widgets/lcl_consolidation_card.dart';
import 'widgets/roro_bulk_specs_card.dart';

/// Coordinator screen for Multimodal Freight (Type B List/Master Screen).
class MultimodalFreightScreen extends ConsumerStatefulWidget {
  /// Import file to open on; null shows the file picker's empty state.
  final int? shipmentId;

  const MultimodalFreightScreen({super.key, this.shipmentId});

  @override
  ConsumerState<MultimodalFreightScreen> createState() => _MultimodalFreightScreenState();
}

class _MultimodalFreightScreenState extends ConsumerState<MultimodalFreightScreen> {
  int _selectedModeIndex = 0; // 0: AIR, 1: LCL, 2: RORO/BULK

  late int? _fileId = widget.shipmentId;

  void _handleSave(Map<String, dynamic> payload) async {
    final fileId = _fileId;
    if (fileId == null) return;
    try {
      await ref.read(multimodalFreightRepositoryProvider).createDetails(fileId, payload);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
      return;
    }
    ref.invalidate(multimodalFreightListProvider);
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        AppTheme.snackBar(context, context.l10n.multimodalSaveSuccess, severity: AppSeverity.success),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final density = ref.watch(displayDensityProvider);
    final fileId = _fileId;
    final l10n = context.l10n;
    final pad = density.contentPadding;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAlt,
        appBar: PageHeader(
          icon: Icons.alt_route,
          iconColor: AppTheme.cobalt,
          title: l10n.multimodalTitle,
          subtitle: l10n.multimodalSubtitle,
          actions: [
            AppButton(
              label: l10n.refresh,
              icon: Icons.refresh,
              variant: AppButtonVariant.secondary,
              onPressed: fileId == null ? null : () => ref.invalidate(multimodalFreightListProvider),
            ),
            const SizedBox(width: 12),
          ],
        ),
        body: Column(
          children: [
            ImportFileScopeSelector(selectedImportFileId: fileId, onChanged: (id) => setState(() => _fileId = id)),
            if (fileId == null)
              const Expanded(child: ImportFileRequiredState())
            else ...[
              MasterDataToolbarWidget(
                moduleEndpoint: '/api/v1/multimodal-freight/shipments/$fileId/freight-details',
                title: l10n.multimodalExportDataTitle,
                onRefreshNeeded: () => ref.invalidate(multimodalFreightListProvider),
              ),
              Padding(
                padding: EdgeInsets.symmetric(
                  horizontal: pad.left,
                  vertical: density.byDensity(8.0, 5.0, 3.0),
                ),
                child: Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: [
                      ChoiceChip(
                        avatar: const Icon(Icons.flight_takeoff, size: 18),
                        label: Text(l10n.multimodalModeAir),
                        selected: _selectedModeIndex == 0,
                        onSelected: (sel) => setState(() => _selectedModeIndex = 0),
                      ),
                      ChoiceChip(
                        avatar: const Icon(Icons.inventory_2_outlined, size: 18),
                        label: Text(l10n.multimodalModeLcl),
                        selected: _selectedModeIndex == 1,
                        onSelected: (sel) => setState(() => _selectedModeIndex = 1),
                      ),
                      ChoiceChip(
                        avatar: const Icon(Icons.directions_car, size: 18),
                        label: Text(l10n.multimodalModeRoroBulk),
                        selected: _selectedModeIndex == 2,
                        onSelected: (sel) => setState(() => _selectedModeIndex = 2),
                      ),
                    ],
                  ),
                ),
              ),
              Expanded(
                child: ref
                    .watch(multimodalFreightListProvider(fileId))
                    .when(
                      loading: () => const Center(child: CircularProgressIndicator()),
                      error: (err, _) => Center(
                        child: Text(
                          ApiErrorText.of(context.l10n, err),
                          style: TextStyle(
                            color: AppTheme.crimson,
                            fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize),
                          ),
                        ),
                      ),
                      data: (result) {
                        MultimodalFreightRecord? activeRecord;
                        if (_selectedModeIndex == 0) {
                          activeRecord = result.items.where((i) => i.transportMode == 'AIR').firstOrNull;
                        } else if (_selectedModeIndex == 1) {
                          activeRecord = result.items.where((i) => i.transportMode == 'LCL').firstOrNull;
                        } else {
                          activeRecord = result.items
                              .where((i) => i.transportMode == 'RORO' || i.transportMode == 'BULK')
                              .firstOrNull;
                        }

                        Widget cardWidget;
                        if (_selectedModeIndex == 0) {
                          cardWidget = AirFreightDetailsCard(record: activeRecord, onSave: _handleSave);
                        } else if (_selectedModeIndex == 1) {
                          cardWidget = LclConsolidationCard(record: activeRecord, onSave: _handleSave);
                        } else {
                          cardWidget = RoroBulkSpecsCard(record: activeRecord, onSave: _handleSave);
                        }

                        return SingleChildScrollView(
                          padding: pad,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              if (_selectedModeIndex == 0)
                                SizedBox(
                                  height: MediaQuery.sizeOf(context).height * .72,
                                  child: AirFreightPanel(
                                    key: ValueKey('air_freight_panel_$fileId'),
                                    importFileId: fileId,
                                  ),
                                ),
                              cardWidget,
                              SizedBox(height: density.byDensity(16.0, 10.0, 6.0)),
                              Card(
                                elevation: 0,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(10),
                                  side: BorderSide(color: AppTheme.border.withValues(alpha: 0.3)),
                                ),
                                child: Padding(
                                  padding: density.cardPadding,
                                  child: Wrap(
                                    alignment: WrapAlignment.spaceAround,
                                    spacing: density.byDensity(16.0, 12.0, 8.0),
                                    runSpacing: density.byDensity(10.0, 6.0, 4.0),
                                    children: [
                                      _buildMetric(density, l10n.multimodalMetricAirCount, '${result.airCount}'),
                                      _buildMetric(density, l10n.multimodalMetricLclCount, '${result.lclCount}'),
                                      _buildMetric(density, l10n.multimodalMetricRoroCount, '${result.roroCount}'),
                                      _buildMetric(density, l10n.multimodalMetricBulkCount, '${result.bulkCount}'),
                                      _buildMetric(
                                        density,
                                        l10n.multimodalMetricTotalCost,
                                        '${result.totalEstimatedCharges.toStringAsFixed(2)} ${l10n.usdCurrency}',
                                        isHighlight: true,
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildMetric(DisplayDensityMode density, String title, String val, {bool isHighlight = false}) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          title,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.tableCellSecondaryFontSize),
            color: AppTheme.textSecondary,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          val,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(density.metricValueFontSize + 1),
            fontWeight: FontWeight.bold,
            color: isHighlight ? AppTheme.cobalt : AppTheme.charcoal,
          ),
        ),
      ],
    );
  }
}
