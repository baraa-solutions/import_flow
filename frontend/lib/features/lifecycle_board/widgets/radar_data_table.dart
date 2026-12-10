import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/screens/import_files_screen.dart';
import '../models/lifecycle_board_model.dart';
import 'radar_data_table_columns.dart';

/// Enterprise data table displaying live tracking items for the Live Logistics Radar.
class RadarDataTable extends ConsumerWidget {
  final List<LiveLogisticsTrackingItemModel> items;
  final List<ImportFileModel> allImportFiles;

  const RadarDataTable({
    super.key,
    required this.items,
    required this.allImportFiles,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final isAr = Directionality.of(context) == TextDirection.rtl;
    final density = ref.watch(displayDensityProvider);

    return SelectionArea(
      child: EnterpriseDataTable<LiveLogisticsTrackingItemModel>(
        storageKey: 'lifecycle_board_radar_table',
        data: items,
        isScrollable: true,
        headerHeight: density.headerHeight,
        rowHeight: density.byDensity(64.0, 56.0, 48.0),
        onRowTap: (item) {
          Navigator.push(
            context,
            MaterialPageRoute(
              builder: (_) => ImportFilesScreen(
                initialSearchQuery: item.importFileCode,
                highlightedFileId: item.importFileId,
              ),
            ),
          );
        },
        columns: RadarDataTableColumns.build(
          context: context,
          allImportFiles: allImportFiles,
          isDark: isDark,
          isAr: isAr,
          l10n: l10n,
        ),
      ),
    );
  }
}
