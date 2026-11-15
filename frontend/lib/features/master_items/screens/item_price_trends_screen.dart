import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/back_to_dashboard_button.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/states/app_empty_state.dart';
import '../../../core/widgets/states/app_error_state.dart';
import '../../../core/widgets/states/app_loading_state.dart';
import '../models/item_price_history_model.dart';
import '../models/master_item_model.dart';
import '../providers/item_price_trends_provider.dart';
import '../providers/master_items_provider.dart';
import '../services/price_trends_report_exporter.dart';
import '../widgets/deal_breakdown_drawer.dart';
import '../widgets/price_history_timeline_table.dart';
import '../widgets/price_trends_kpi_cards.dart';
import '../widgets/price_trends_summary_header.dart';
import '../widgets/supplier_comparison_radar_card.dart';

/// Price Trends Radar & Deal Comparison Screen (Type C Dashboard Screen)
/// Purpose: Executive analytical workbench for Procurement Managers to compare
/// item prices across deals, evaluate customs/landed markup, and benchmark suppliers.
/// Strictly complies with Clean Architecture and the 400-Line ceiling.
class ItemPriceTrendsScreen extends ConsumerStatefulWidget {
  final int? initialItemId;

  const ItemPriceTrendsScreen({
    super.key,
    this.initialItemId,
  });

  @override
  ConsumerState<ItemPriceTrendsScreen> createState() => _ItemPriceTrendsScreenState();
}

class _ItemPriceTrendsScreenState extends ConsumerState<ItemPriceTrendsScreen> {
  final GlobalKey<ScaffoldState> _scaffoldKey = GlobalKey<ScaffoldState>();
  ItemPriceHistoryModel? _selectedDealForBreakdown;

  @override
  void initState() {
    super.initState();
    if (widget.initialItemId != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        ref.read(selectedMasterItemIdProvider.notifier).state = widget.initialItemId;
      });
    }
  }

  void _openBreakdown(ItemPriceHistoryModel deal) {
    setState(() {
      _selectedDealForBreakdown = deal;
    });
    _scaffoldKey.currentState?.openEndDrawer();
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(displayDensityProvider);
    final itemsAsync = ref.watch(masterItemsProvider);
    final selectedItemId = ref.watch(selectedMasterItemIdProvider);
    final l10n = context.l10n;

    return Scaffold(
      key: _scaffoldKey,
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      endDrawer: _selectedDealForBreakdown != null
          ? Drawer(
              width: 500,
              child: Consumer(
                builder: (context, ref, _) {
                  final items = itemsAsync.valueOrNull?.items ?? [];
                  final activeItem = items.firstWhere(
                    (i) => i.itemId == selectedItemId,
                    orElse: () => items.isNotEmpty ? items.first : _dummyItem,
                  );
                  return DealBreakdownDrawer(
                    deal: _selectedDealForBreakdown!,
                    item: activeItem,
                    onClose: () => Navigator.of(context).pop(),
                  );
                },
              ),
            )
          : null,
      appBar: PageHeader(
        icon: Icons.insights_rounded,
        title: l10n.priceTrendsScreenTitle,
        subtitle: l10n.priceTrendsScreenSubtitle,
        actions: [
          Consumer(
            builder: (context, ref, _) {
              final activeItem = itemsAsync.valueOrNull?.items.firstWhere(
                (i) => i.itemId == selectedItemId,
                orElse: () => itemsAsync.valueOrNull?.items.isNotEmpty == true
                    ? itemsAsync.valueOrNull!.items.first
                    : _dummyItem,
              );
              if (activeItem == null || activeItem.itemId == 0) {
                return const SizedBox.shrink();
              }
              final trendsAsync = ref.watch(itemPriceTrendsProvider(activeItem.itemId));

              return trendsAsync.maybeWhen(
                data: (trends) => AppButton(
                  label: l10n.priceTrendsCopyReport,
                  icon: Icons.copy_all_rounded,
                  variant: AppButtonVariant.primary,
                  size: AppButtonSize.small,
                  onPressed: () => PriceTrendsReportExporter.copyReport(
                    context: context,
                    item: activeItem,
                    trends: trends,
                  ),
                ),
                orElse: () => const SizedBox.shrink(),
              );
            },
          ),
          const SizedBox(width: 8),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: l10n.refreshDataTooltip,
            onPressed: () {
              ref.read(masterItemsProvider.notifier).refresh();
              if (selectedItemId != null) {
                ref.invalidate(itemPriceTrendsProvider(selectedItemId));
              }
            },
          ),
          const SizedBox(width: 8),
          const BackToDashboardButton(),
        ],
      ),
      body: SelectionArea(
        child: itemsAsync.when(
          loading: () => const Center(child: AppLoadingState()),
          error: (err, _) => Center(
            child: AppErrorState(
              error: err,
              onRetry: () => ref.read(masterItemsProvider.notifier).refresh(),
            ),
          ),
          data: (state) {
            final items = state.items;
            if (items.isEmpty) {
              return Center(
                child: AppEmptyState(
                  message: l10n.priceTrendsEmptyCatalog,
                  subtitle: l10n.priceTrendsEmptyCatalogSub,
                ),
              );
            }

            final selectedItem = items.firstWhere(
              (i) => i.itemId == selectedItemId,
              orElse: () => items.first,
            );

            return SingleChildScrollView(
              padding: const EdgeInsetsDirectional.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  PriceTrendsSummaryHeader(
                    selectedItem: selectedItem,
                    items: items,
                    onItemSelected: (newId) {
                      ref.read(selectedMasterItemIdProvider.notifier).state = newId;
                    },
                  ),
                  const SizedBox(height: 16),
                  Consumer(
                    builder: (context, ref, _) {
                      final trendsAsync = ref.watch(itemPriceTrendsProvider(selectedItem.itemId));

                      return trendsAsync.when(
                        loading: () => Padding(
                          padding: const EdgeInsetsDirectional.symmetric(vertical: 40),
                          child: Center(
                            child: AppLoadingState(
                              message: l10n.priceTrendsAnalyzing,
                            ),
                          ),
                        ),
                        error: (err, _) => Padding(
                          padding: const EdgeInsetsDirectional.symmetric(vertical: 30),
                          child: Center(
                            child: AppErrorState(
                              error: err,
                              onRetry: () => ref.invalidate(itemPriceTrendsProvider(selectedItem.itemId)),
                            ),
                          ),
                        ),
                        data: (trends) {
                          return Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              PriceTrendsKpiCards(
                                trends: trends,
                                item: selectedItem,
                              ),
                              const SizedBox(height: 16),
                              SupplierComparisonRadarCard(item: selectedItem),
                              const SizedBox(height: 16),
                              PriceHistoryTimelineTable(
                                trends: trends,
                                onInspectBreakdown: _openBreakdown,
                              ),
                            ],
                          );
                        },
                      );
                    },
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}

const _dummyItem = MasterItemModel(
  itemId: 0,
  itemCode: '',
  descriptionAr: '',
);
