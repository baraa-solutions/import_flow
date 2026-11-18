import 'dart:math' as math;
import 'package:flutter/material.dart';

import '../../features/cbm_calculator/models/cbm_calculator_model.dart';
import '../../features/purchase_orders/models/purchase_order_model.dart';
import '../localization/app_localizations.dart';
import '../services/container_load_plan_export_service.dart';
import '../theme/app_theme.dart';
import '../utils/container_requirement_engine.dart';
import 'buttons/app_button.dart';
import 'cargo_load_planner/cargo_load_planner_header.dart';
import 'cargo_load_planner/cargo_load_planner_metrics_strip.dart';
import 'cargo_load_planner/cargo_load_planner_scenario_bar.dart';
import 'cargo_load_planner/cargo_load_planner_table.dart';
import 'cargo_load_planner/cargo_load_planner_viewport.dart';

/// 🚢 Unified 3D Container Load Planner Dialog — ImportFlow ERP
///
/// Single Source of Truth for visual container load simulation, 3D packing,
/// high-resolution PNG image downloads, and comprehensive PDF report exports.
class CargoLoadPlannerDialog {
  CargoLoadPlannerDialog._();

  /// Primary display method using raw [CargoItem]s.
  static void show(
    BuildContext context, {
    required List<CargoItem> cargoItems,
    String? title,
  }) {
    final l = context.l10n;
    if (cargoItems.isEmpty) {
      showDialog(
        context: context,
        builder: (ctx) => SelectionArea(
          child: AlertDialog(
            title: Text(title ?? l.cbmCalculatorTitle),
            content: Text(l.noDataFound),
            actions: [
              AppButton(
                label: l.ok,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.small,
                onPressed: () => Navigator.pop(ctx),
              ),
            ],
          ),
        ),
      );
      return;
    }

    bool? activeStackingMode = cargoItems.any((i) => !i.isStackable) ? null : true;
    CargoOrientationPreference activeOrientationMode = CargoOrientationPreference.smartHybrid;
    String viewProjection = 'both';
    final GlobalKey simulationRepaintKey = GlobalKey();

    showDialog(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (dialogCtx, setDialogState) {
            final isArabic = Localizations.localeOf(dialogCtx).languageCode == 'ar';
            final plan = ContainerRequirementEngine.planShipment(
              cargoItems,
              forceStackable: activeStackingMode,
              forceOrientation: activeOrientationMode,
            );

            final totalPkgs = cargoItems.length;
            final stackableInActive = activeStackingMode == true
                ? totalPkgs
                : (activeStackingMode == false ? 0 : cargoItems.where((c) => c.isStackable).length);
            final nonStackableInActive = totalPkgs - stackableInActive;

            final totalPlanWeight = plan.fold<double>(0.0, (s, p) => s + p.totalWeight);
            final totalPlanNetWeight = plan.fold<double>(0.0, (s, p) => s + p.totalNetWeight);
            final totalPlanVolume = plan.fold<double>(0.0, (s, p) => s + p.totalVolume);

            final Map<String, int> containerCounts = {};
            for (final p in plan) {
              if (p.containerCode != 'FAILED') {
                containerCounts[p.containerCode] = (containerCounts[p.containerCode] ?? 0) + 1;
              }
            }
            final fleetSummaryText = containerCounts.entries.map((e) => '${e.value} x ${e.key}').join(' + ');
            final isDark = Theme.of(dialogCtx).brightness == Brightness.dark;
            final dialogTitle = title ?? l.visualLoadPlanSimulator;

            return SelectionArea(
              child: AlertDialog(
                backgroundColor: isDark ? AppTheme.darkCardBackground : AppTheme.white,
                title: CargoLoadPlannerHeader(
                  title: dialogTitle,
                  fleetSummaryText: fleetSummaryText,
                  planCount: plan.length,
                  onExportImage: () async {
                    await ContainerLoadPlanExportService.exportSimulationImage(
                      context: dialogCtx,
                      repaintKey: simulationRepaintKey,
                      displayName: '$dialogTitle - Container Load Simulation',
                      isArabic: isArabic,
                    );
                  },
                  onExportPdf: () async {
                    await ContainerLoadPlanExportService.exportLoadingPlanPdf(
                      context: dialogCtx,
                      repaintKey: simulationRepaintKey,
                      displayName: dialogTitle,
                      poNumber: '-',
                      companyName: '-',
                      supplierName: '-',
                      plan: plan,
                      fleetSummary: fleetSummaryText.isEmpty ? '-' : fleetSummaryText,
                      totalPlanWeight: totalPlanWeight,
                      totalPlanNetWeight: totalPlanNetWeight,
                      totalPlanVolume: totalPlanVolume,
                      totalPkgs: totalPkgs,
                      isArabic: isArabic,
                    );
                  },
                  onClose: () => Navigator.pop(dialogCtx),
                ),
                content: SizedBox(
                  width: math.min(1250.0, MediaQuery.of(dialogCtx).size.width * 0.96),
                  height: math.min(880.0, MediaQuery.of(dialogCtx).size.height * 0.92),
                  child: Column(
                    children: [
                      // 1. Scenario & Orientation Mode Switcher
                      CargoLoadPlannerScenarioBar(
                        activeStackingMode: activeStackingMode,
                        activeOrientationMode: activeOrientationMode,
                        viewProjection: viewProjection,
                        onScenarioChanged: (orientation, stacking) {
                          setDialogState(() {
                            activeOrientationMode = orientation;
                            activeStackingMode = stacking;
                          });
                        },
                        onViewProjectionChanged: (proj) {
                          setDialogState(() => viewProjection = proj);
                        },
                      ),
                      const SizedBox(height: 8),

                      // 2. Metrics Strip (Qty, Net Weight, Gross Weight, Volume, Stackable)
                      CargoLoadPlannerMetricsStrip(
                        totalPkgs: totalPkgs,
                        totalPlanNetWeight: totalPlanNetWeight,
                        totalPlanGrossWeight: totalPlanWeight,
                        totalPlanVolume: totalPlanVolume,
                        stackableCount: stackableInActive,
                        nonStackableCount: nonStackableInActive,
                      ),
                      const SizedBox(height: 8),

                      // 3. Table summary of container loads
                      CargoLoadPlannerTable(plan: plan),
                      const SizedBox(height: 10),

                      // 4. Enlarged 3D/2D Container Simulation Viewport
                      Expanded(
                        child: CargoLoadPlannerViewport(
                          plan: plan,
                          viewProjection: viewProjection,
                          simulationRepaintKey: simulationRepaintKey,
                        ),
                      ),
                    ],
                  ),
                ),
                actions: [
                  AppButton(
                    label: l.poDownloadSimulationImagePNG,
                    icon: Icons.image_outlined,
                    variant: AppButtonVariant.outline,
                    size: AppButtonSize.small,
                    onPressed: () async {
                      await ContainerLoadPlanExportService.exportSimulationImage(
                        context: dialogCtx,
                        repaintKey: simulationRepaintKey,
                        displayName: '$dialogTitle - Container Load Simulation',
                        isArabic: isArabic,
                      );
                    },
                  ),
                  AppButton(
                    label: l.poDownloadLoadingPlanPDF,
                    icon: Icons.picture_as_pdf_outlined,
                    variant: AppButtonVariant.outline,
                    size: AppButtonSize.small,
                    onPressed: () async {
                      await ContainerLoadPlanExportService.exportLoadingPlanPdf(
                        context: dialogCtx,
                        repaintKey: simulationRepaintKey,
                        displayName: dialogTitle,
                        poNumber: '-',
                        companyName: '-',
                        supplierName: '-',
                        plan: plan,
                        fleetSummary: fleetSummaryText.isEmpty ? '-' : fleetSummaryText,
                        totalPlanWeight: totalPlanWeight,
                        totalPlanNetWeight: totalPlanNetWeight,
                        totalPlanVolume: totalPlanVolume,
                        totalPkgs: totalPkgs,
                        isArabic: isArabic,
                      );
                    },
                  ),
                  AppButton(
                    label: l.closePlan,
                    icon: Icons.close,
                    variant: AppButtonVariant.secondary,
                    size: AppButtonSize.small,
                    onPressed: () => Navigator.pop(dialogCtx),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  /// Adapter for converting [CBMItemModel] list directly.
  static void showFromCbmItems(
    BuildContext context, {
    required List<CBMItemModel> items,
    String? title,
  }) {
    final List<CargoItem> cargoItems = [];
    int itemCounter = 1;

    for (final item in items) {
      for (int q = 0; q < item.quantity; q++) {
        double lCm = item.length;
        double wCm = item.width;
        double hCm = item.height;
        if (item.unit == 'mm') {
          lCm /= 10;
          wCm /= 10;
          hCm /= 10;
        } else if (item.unit == 'm') {
          lCm *= 100;
          wCm *= 100;
          hCm *= 100;
        }

        cargoItems.add(CargoItem(
          itemId: '$itemCounter',
          length: lCm,
          width: wCm,
          height: hCm,
          weight: item.grossWeightPerUnitKg,
          netWeight: item.netWeightPerUnitKg,
          rotate: true,
          isStackable: item.isStackable,
          packageType: item.packageType,
        ));
        itemCounter++;
      }
    }

    show(context, cargoItems: cargoItems, title: title);
  }

  /// Adapter for converting [PurchaseOrderModel] list directly.
  static void showFromPurchaseOrders(
    BuildContext context, {
    required List<PurchaseOrderModel> pos,
    double totalCbm = 0.0,
    double totalWeight = 0.0,
    String? title,
  }) {
    final List<CargoItem> baseCargoItems = [];
    int itemCounter = 1;

    for (final po in pos) {
      final hasPalletPlan = po.palletPlanItems.isNotEmpty && po.palletPlanItems.any((p) => p.palletCount > 0);
      final hasSinglePallet = po.palletCount > 0 && po.palletLengthCm > 0 && po.palletWidthCm > 0 && po.palletHeightCm > 0;

      if (hasPalletPlan) {
        final double totalGross = po.packingListItems.fold<double>(
          0.0,
          (sum, p) => sum + (p.totalGrossWeightKg > 0 ? p.totalGrossWeightKg : (p.qtyPkg * p.grossWeightUnitKg)),
        );
        final int totalPallets = po.palletPlanItems.fold<int>(0, (sum, p) => sum + p.palletCount);
        final double defaultPalletWeight = totalPallets > 0 && totalGross > 0 ? (totalGross / totalPallets) : 137.5;

        for (final pLine in po.palletPlanItems) {
          final pL = pLine.lengthCm > 0 ? pLine.lengthCm : 120.0;
          final pW = pLine.widthCm > 0 ? pLine.widthCm : 80.0;
          final pH = pLine.heightCm > 0 ? pLine.heightCm : 150.0;
          final pWt = pLine.grossWeightPerPalletKg > 0 ? pLine.grossWeightPerPalletKg : defaultPalletWeight;

          for (int i = 0; i < pLine.palletCount; i++) {
            baseCargoItems.add(CargoItem(
              itemId: 'PLT-$itemCounter',
              length: pL,
              width: pW,
              height: pH,
              weight: pWt,
              netWeight: pWt * 0.9,
              isStackable: pLine.isStackable,
              rotate: true,
              packageType: pLine.palletType,
              description: 'Pallet #$itemCounter (${pLine.palletType})',
            ));
            itemCounter++;
          }
        }
      } else if (hasSinglePallet) {
        final double pWt = po.totalGrossWeightKg > 0 ? (po.totalGrossWeightKg / po.palletCount) : 137.5;
        for (int i = 0; i < po.palletCount; i++) {
          baseCargoItems.add(CargoItem(
            itemId: 'PLT-$itemCounter',
            length: po.palletLengthCm,
            width: po.palletWidthCm,
            height: po.palletHeightCm,
            weight: pWt,
            netWeight: pWt * 0.9,
            isStackable: po.isPalletStackable,
            rotate: true,
            packageType: po.palletType,
            description: 'Pallet #$itemCounter (${po.palletType})',
          ));
          itemCounter++;
        }
      } else if (po.packingListItems.isNotEmpty) {
        for (final pl in po.packingListItems) {
          for (int q = 0; q < pl.qtyPkg.toInt(); q++) {
            double lCm = pl.lengthCm;
            double wCm = pl.widthCm;
            double hCm = pl.heightCm;
            if (pl.unit == 'mm') {
              lCm /= 10;
              wCm /= 10;
              hCm /= 10;
            } else if (pl.unit == 'm') {
              lCm *= 100;
              wCm *= 100;
              hCm *= 100;
            }

            baseCargoItems.add(CargoItem(
              itemId: '$itemCounter',
              length: lCm > 0 ? lCm : 100.0,
              width: wCm > 0 ? wCm : 80.0,
              height: hCm > 0 ? hCm : 60.0,
              weight: pl.grossWeightUnitKg > 0 ? pl.grossWeightUnitKg : (pl.totalGrossWeightKg / (pl.qtyPkg > 0 ? pl.qtyPkg : 1)),
              netWeight: pl.netWeightUnitKg > 0 ? pl.netWeightUnitKg : (pl.totalNetWeightKg / (pl.qtyPkg > 0 ? pl.qtyPkg : 1)),
              rotate: true,
              isStackable: pl.isStackable,
              packageType: pl.packageType,
            ));
            itemCounter++;
          }
        }
      }
    }

    if (baseCargoItems.isEmpty && totalCbm > 0) {
      final double targetCbm = totalCbm;
      final double targetWeight = totalWeight > 0 ? totalWeight : 1000.0;
      final int numPallets = (targetCbm / 2.0).ceil().clamp(1, 50);
      final double perPalletCbm = targetCbm / numPallets;
      final double perPalletWeight = targetWeight / numPallets;

      for (int i = 0; i < numPallets; i++) {
        baseCargoItems.add(CargoItem(
          itemId: 'PLT-$itemCounter',
          length: 120.0,
          width: 80.0,
          height: math.min(220.0, (perPalletCbm / (1.2 * 0.8)) * 100),
          weight: perPalletWeight,
          netWeight: perPalletWeight * 0.9,
          isStackable: true,
          rotate: true,
          packageType: 'Auto-Simulated Pallet',
          description: 'Auto Pallet #$itemCounter (${perPalletCbm.toStringAsFixed(2)} CBM)',
        ));
        itemCounter++;
      }
    }

    show(context, cargoItems: baseCargoItems, title: title);
  }
}
