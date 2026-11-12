import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import 'freight_booking_ui.dart';

export 'screen/freight_booking_filter_bar.dart';

/// Action bar of the registry: create / clone / copy / export buttons.
class FbkActionBar extends StatelessWidget {
  const FbkActionBar({
    super.key,
    required this.onCreate,
    required this.onSearchClone,
    required this.onCopyTable,
    required this.onExportExcel,
    required this.onExportPdf,
  });

  final VoidCallback onCreate;
  final VoidCallback onSearchClone;
  final VoidCallback onCopyTable;
  final VoidCallback onExportExcel;
  final VoidCallback onExportPdf;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Container(
      width: double.infinity,
      padding: const EdgeInsetsDirectional.all(12),
      decoration: AppTheme.toolbarDecorationOf(context),
      child: FbkButtonWrap(
        buttons: [
          AppButton(
            key: const Key('createBookingBtn'),
            label: l.freightBookingCreateButton,
            icon: Icons.add_task,
            size: AppButtonSize.small,
            onPressed: onCreate,
          ),
          AppButton(
            key: const Key('searchAndCloneBookingBtn'),
            label: l.searchAndCloneFreightBookingBtn,
            icon: Icons.copy_all_rounded,
            variant: AppButtonVariant.secondary,
            size: AppButtonSize.small,
            onPressed: onSearchClone,
          ),
          AppButton(
            key: const Key('copyBookingsTableTsvBtn'),
            label: l.customsDeclExportTsvButton,
            icon: Icons.copy,
            variant: AppButtonVariant.ghost,
            size: AppButtonSize.small,
            onPressed: onCopyTable,
          ),
          AppButton(
            key: const Key('exportBookingsExcelBtn'),
            label: l.exportBookingsExcelTooltip,
            icon: Icons.table_view_outlined,
            variant: AppButtonVariant.success,
            size: AppButtonSize.small,
            onPressed: onExportExcel,
          ),
          AppButton(
            key: const Key('exportBookingsPdfBtn'),
            label: l.exportBookingsPdfTooltip,
            icon: Icons.picture_as_pdf_outlined,
            variant: AppButtonVariant.danger,
            size: AppButtonSize.small,
            onPressed: onExportPdf,
          ),
        ],
      ),
    );
  }
}
