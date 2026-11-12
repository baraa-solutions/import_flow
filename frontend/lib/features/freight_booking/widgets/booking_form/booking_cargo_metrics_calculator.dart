import '../../../../core/utils/container_requirement_engine.dart';

/// Helper to calculate cargo CBM and Gross Weight metrics from import file packing lists and POs.
class BookingCargoMetricsCalculator {
  static ContainerRecommendationResult? calculate({
    required int? selectedImportFileId,
    required List<dynamic> importFiles,
    required List<dynamic> poList,
    required bool isStackable,
  }) {
    if (selectedImportFileId == null) return null;
    final curFile = importFiles.where((f) => f.importFileId == selectedImportFileId).firstOrNull;
    if (curFile == null) return null;

    double totalCargoCbm = 0.0;
    double totalCargoWeightKg = 0.0;
    for (var pl in curFile.packingListsData) {
      totalCargoCbm += pl.cbm;
      totalCargoWeightKg += pl.grossWeightKg;
    }
    final filePos = poList.where((p) => (curFile.poIds ?? []).contains(p.poId)).toList();
    for (var po in filePos) {
      for (var pl in po.packingListItems) {
        totalCargoCbm += (pl.totalCbm > 0 ? pl.totalCbm : pl.calculatedCbm);
        totalCargoWeightKg += (pl.totalGrossWeightKg > 0 ? pl.totalGrossWeightKg : (pl.grossWeightUnitKg * pl.qtyPkg));
      }
    }

    if (totalCargoCbm <= 0 && totalCargoWeightKg <= 0) return null;
    final dual = ContainerRequirementEngine.calculateBoth(totalCbm: totalCargoCbm, totalWeightKg: totalCargoWeightKg);
    return isStackable ? dual.stackableResult : dual.nonStackableResult;
  }
}
