import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/theme/density_provider.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../models/shipping_scenario_model.dart';
import 'shipping_scenarios_table_rows.dart';

class ShippingScenariosDataTable extends ConsumerWidget {
  final List<ShippingEvaluationModel> sessions;
  final List<ImportFileModel> importFiles;
  final void Function(ShippingEvaluationModel sess) onView;
  final void Function(ShippingEvaluationModel sess) onEdit;
  final void Function(ShippingEvaluationModel sess) onClone;
  final void Function(ShippingEvaluationModel sess) onPrint;
  final void Function(ShippingEvaluationModel sess) onDeleteOrRestore;

  const ShippingScenariosDataTable({
    super.key,
    required this.sessions,
    required this.importFiles,
    required this.onView,
    required this.onEdit,
    required this.onClone,
    required this.onPrint,
    required this.onDeleteOrRestore,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final density = ref.watch(displayDensityProvider);
    final headerFontSize = DisplayDensityMode.clampFontSize(density.tableHeaderFontSize);
    final padH = density.contentPadding.left;

    return SingleChildScrollView(
      padding: EdgeInsetsDirectional.fromSTEB(padH, 12, padH, 24),
      child: Card(
        elevation: 2,
        color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite),
        ),
        clipBehavior: Clip.antiAlias,
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: ConstrainedBox(
              constraints: BoxConstraints(minWidth: constraints.maxWidth),
              child: DataTable(
                headingRowHeight: density.tableHeadingHeight,
                dataRowMinHeight: density.tableRowHeight,
                dataRowMaxHeight: density.tableRowHeight + 14,
                horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
                columnSpacing: density.byDensity(20.0, 14.0, 10.0),
                dividerThickness: 0.5,
                headingRowColor: WidgetStateProperty.all(
                  isDark ? AppTheme.darkScaffoldBackground : AppTheme.charcoal,
                ),
                headingTextStyle: TextStyle(
                  color: AppTheme.white,
                  fontWeight: FontWeight.bold,
                  fontSize: headerFontSize,
                  letterSpacing: 0.3,
                ),
                columns: [
                  DataColumn(
                    label: SizedBox(
                      width: 168,
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const Icon(Icons.bolt_rounded, size: 14, color: AppTheme.orange),
                          const SizedBox(width: 4),
                          Text(
                            l.actionsCol,
                            style: TextStyle(
                              color: AppTheme.white,
                              fontWeight: FontWeight.bold,
                              fontSize: headerFontSize,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  DataColumn(label: Text('📋 ${l.studyCodeCol}')),
                  DataColumn(label: Text('📁 ${l.linkImportFile}')),
                  DataColumn(label: Text('📝 ${l.titleField}')),
                  DataColumn(label: Text('⏱️ ${l.avgTransitMetric}')),
                  DataColumn(label: Text('🏭 ${l.avgWarehouseArrivalMetric}')),
                  DataColumn(label: Text('⭐ ${l.recommendedLineMetric}')),
                  DataColumn(label: Text('🔢 ${l.optionsCountCol}')),
                  DataColumn(label: Text('🔗 ${l.linkPurchaseOrder}')),
                  DataColumn(label: Text('📅 ${l.crdLabel}')),
                  DataColumn(label: Text('📍 ${l.pickupAddressLabel}')),
                ],
                rows: ShippingScenariosTableRows.buildRows(
                  context: context,
                  sessions: sessions,
                  importFiles: importFiles,
                  isDark: isDark,
                  l: l,
                  onView: onView,
                  onEdit: onEdit,
                  onClone: onClone,
                  onPrint: onPrint,
                  onDeleteOrRestore: onDeleteOrRestore,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
