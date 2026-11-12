import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../import_files/models/import_file_model.dart';
import '../../models/shipping_scenario_model.dart';
import 'shipping_scenarios_table_rows.dart';

class ShippingScenariosDataTable extends StatelessWidget {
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
  Widget build(BuildContext context) {
    final l = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return SingleChildScrollView(
      padding: const EdgeInsetsDirectional.fromSTEB(16, 12, 16, 24),
      child: Card(
        elevation: 2,
        color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: isDark ? AppTheme.darkBorder : AppTheme.cloudWhite),
        ),
        clipBehavior: Clip.antiAlias,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: DataTable(
            headingRowHeight: 48,
            dataRowMinHeight: 52,
            dataRowMaxHeight: 60,
            horizontalMargin: 16,
            columnSpacing: 20,
            dividerThickness: 0.5,
            headingRowColor: WidgetStateProperty.all(
              isDark ? AppTheme.darkScaffoldBackground : AppTheme.charcoal,
            ),
            headingTextStyle: const TextStyle(
              color: AppTheme.white,
              fontWeight: FontWeight.bold,
              fontSize: 12,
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
                        style: const TextStyle(
                          color: AppTheme.white,
                          fontWeight: FontWeight.bold,
                          fontSize: 12,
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
    );
  }
}
