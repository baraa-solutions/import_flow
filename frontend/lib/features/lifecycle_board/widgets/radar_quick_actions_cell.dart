import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../demurrage_detention/screens/demurrage_detention_screen.dart';
import '../../import_documentation/screens/central_docs_archive_screen.dart';
import '../../import_documentation/screens/customs_declaration46_screen.dart';
import '../../import_requirements/screens/import_requirements_screen.dart';
import '../models/lifecycle_board_model.dart';
import 'shipment_timeline_dossier_dialog.dart';

/// Quick actions row cell for [RadarDataTable].
class RadarQuickActionsCell extends StatelessWidget {
  final LiveLogisticsTrackingItemModel item;
  final bool isAr;
  final AppLocalizations l10n;

  const RadarQuickActionsCell({
    super.key,
    required this.item,
    required this.isAr,
    required this.l10n,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        IconButton(
          icon: const Icon(Icons.timer_outlined, size: 16, color: AppTheme.cobalt),
          tooltip: l10n.btnDemurrageSimulator,
          onPressed: () {
            Navigator.push(
              context,
              MaterialPageRoute(builder: (ctx) => const DemurrageDetentionScreen()),
            );
          },
        ),
        IconButton(
          icon: const Icon(Icons.science_outlined, size: 16, color: AppTheme.orange),
          tooltip: l10n.btnRegulatorySamples,
          onPressed: () {
            Navigator.push(
              context,
              MaterialPageRoute(builder: (ctx) => const ImportRequirementsScreen()),
            );
          },
        ),
        IconButton(
          icon: const Icon(Icons.fact_check_outlined, size: 16, color: AppTheme.cobalt),
          tooltip: l10n.btnCustoms46,
          onPressed: () {
            Navigator.push(
              context,
              MaterialPageRoute(builder: (ctx) => const CustomsDeclaration46Screen()),
            );
          },
        ),
        IconButton(
          icon: const Icon(Icons.folder_shared_outlined, size: 16, color: AppTheme.charcoal),
          tooltip: l10n.btnCentralArchive,
          onPressed: () {
            Navigator.push(
              context,
              MaterialPageRoute(builder: (ctx) => const CentralDocsArchiveScreen()),
            );
          },
        ),
        IconButton(
          icon: const Icon(Icons.timeline_rounded, size: 16, color: AppTheme.cobalt),
          tooltip: isAr ? 'سجل المسار الزمني الشامل' : 'Master Timeline Dossier',
          onPressed: () {
            ShipmentTimelineDossierDialog.show(
              context,
              importFileId: item.importFileId,
              importFileCode: item.importFileCode,
            );
          },
        ),
      ],
    );
  }
}
