import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../import_files/models/import_file_model.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../vendor_quality_provider.dart';

/// Dynamic Shipment & PO Selector for Smart Inspection Decision Gate.
/// Strict < 180 lines, canonical AppTheme tokens, SelectionArea.
class InspectionShipmentSelector extends ConsumerWidget {
  const InspectionShipmentSelector({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    final selectedFileId = ref.watch(selectedInspectionFileIdProvider);
    final filesAsync = ref.watch(importFilesProvider);

    return Container(
      padding: const EdgeInsetsDirectional.symmetric(horizontal: 16.0, vertical: 12.0),
      decoration: BoxDecoration(
        color: AppTheme.surface,
        borderRadius: BorderRadius.circular(8.0),
        border: Border.all(color: AppTheme.border),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsetsDirectional.all(8.0),
            decoration: BoxDecoration(
              color: AppTheme.cobaltLight.withValues(alpha: 0.15),
              borderRadius: BorderRadius.circular(6.0),
            ),
            child: const Icon(Icons.shield_outlined, color: AppTheme.cobalt, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: filesAsync.when(
              loading: () => Text(
                l10n.vendorQualityGateEvaluating,
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(13),
                  color: AppTheme.textSecondaryOf(context),
                ),
              ),
              error: (_, __) => Text(
                l10n.vendorQualitySelectShipmentLabel,
                style: TextStyle(
                  fontSize: DisplayDensityMode.clampFontSize(13),
                  color: AppTheme.crimson,
                ),
              ),
              data: (files) => _buildDropdown(context, ref, files, selectedFileId, l10n),
            ),
          ),
          if (selectedFileId != null) ...[
            const SizedBox(width: 8),
            AppButton(
              label: '',
              icon: Icons.close_rounded,
              variant: AppButtonVariant.ghost,
              onPressed: () {
                ref.read(selectedInspectionFileIdProvider.notifier).state = null;
              },
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildDropdown(
    BuildContext context,
    WidgetRef ref,
    List<ImportFileModel> files,
    int? selectedId,
    AppLocalizations l10n,
  ) {
    final effectiveValue = files.any((f) => f.importFileId == selectedId) ? selectedId : null;

    return DropdownButtonHideUnderline(
      child: DropdownButton<int>(
        isExpanded: true,
        value: effectiveValue,
        hint: Text(
          l10n.vendorQualitySelectShipmentHint,
          style: TextStyle(
            fontSize: DisplayDensityMode.clampFontSize(13),
            color: AppTheme.textSecondaryOf(context),
          ),
        ),
        dropdownColor: AppTheme.surface,
        icon: Icon(Icons.arrow_drop_down_rounded, color: AppTheme.textSecondaryOf(context)),
        items: files.map((file) {
          final hsText = (file.hsCode != null && file.hsCode!.isNotEmpty)
              ? ' | HS: ${file.hsCode}'
              : '';
          return DropdownMenuItem<int>(
            value: file.importFileId,
            child: Text(
              '${file.importFileCode} - ${file.supplierName}$hsText',
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: DisplayDensityMode.clampFontSize(13),
                fontWeight: FontWeight.w500,
                color: AppTheme.textPrimaryOf(context),
              ),
            ),
          );
        }).toList(),
        onChanged: (newId) {
          ref.read(selectedInspectionFileIdProvider.notifier).state = newId;
        },
      ),
    );
  }
}
