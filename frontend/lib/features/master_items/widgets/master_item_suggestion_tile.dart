import 'package:flutter/material.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../models/master_item_model.dart';

/// Clean utility to strip parenthetical notes from UOM and packaging values.
String cleanMasterItemUom(String raw) {
  final stripped = raw.replaceAll(RegExp(r'\s*\([^)]*\)'), '').trim();
  return stripped.isNotEmpty ? stripped : raw.replaceAll(RegExp(r'[()]'), '').trim();
}

/// A dedicated suggestion tile widget for Master Item autocomplete suggestions.
/// Adheres strictly to canonical design tokens and zero parenthetical stacking.
class MasterItemSuggestionTile extends StatelessWidget {
  final MasterItemModel item;
  final bool isSelected;
  final VoidCallback onTap;

  const MasterItemSuggestionTile({
    super.key,
    required this.item,
    required this.isSelected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final cleanUom = cleanMasterItemUom(item.defaultUom);

    return InkWell(
      onTap: onTap,
      hoverColor: AppTheme.cobaltLight.withValues(alpha: 0.3),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        color: isSelected ? AppTheme.cobaltLight.withValues(alpha: 0.4) : null,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
              decoration: BoxDecoration(
                color: AppTheme.cobalt.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(4),
                border: Border.all(color: AppTheme.cobalt.withValues(alpha: 0.3)),
              ),
              child: Text(
                item.itemCode,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: AppTheme.cobalt,
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item.descriptionAr,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppTheme.charcoal,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  if (item.descriptionEn != null && item.descriptionEn!.isNotEmpty)
                    Text(
                      item.descriptionEn!,
                      style: const TextStyle(fontSize: 11, color: AppTheme.textSecondary),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  const SizedBox(height: 2),
                  Wrap(
                    spacing: 6,
                    runSpacing: 2,
                    children: [
                      if (item.hsCode != null && item.hsCode!.isNotEmpty)
                        _TagChip('HS: ${item.hsCode}'),
                      _TagChip('UOM: $cleanUom'),
                      if (item.grossWeightKg > 0)
                        _TagChip('${item.grossWeightKg} KG'),
                      if (item.cbmPerUnit > 0)
                        _TagChip('${item.cbmPerUnit} CBM'),
                    ],
                  ),
                ],
              ),
            ),
            if (isSelected)
              const Padding(
                padding: EdgeInsetsDirectional.only(start: 6, top: 4),
                child: Icon(
                  Icons.check_circle_rounded,
                  size: 16,
                  color: AppTheme.emerald,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _TagChip extends StatelessWidget {
  final String label;
  const _TagChip(this.label);

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
      decoration: BoxDecoration(
        color: AppTheme.cloudWhite,
        borderRadius: BorderRadius.circular(3),
      ),
      child: Text(
        label,
        style: const TextStyle(fontSize: 10, color: AppTheme.textMuted),
      ),
    );
  }
}

/// Overlay entry helper and dropdown container for Master Item autocomplete.
/// Encapsulates suggestion rendering, zero-results view, and loading spinner.
class MasterItemSuggestionsOverlay extends StatelessWidget {
  final LayerLink layerLink;
  final double width;
  final bool isLoading;
  final bool hasSearched;
  final List<MasterItemModel> suggestions;
  final MasterItemModel? selectedItem;
  final ValueChanged<MasterItemModel> onItemSelected;
  final VoidCallback onDismiss;

  const MasterItemSuggestionsOverlay({
    super.key,
    required this.layerLink,
    required this.width,
    required this.isLoading,
    required this.hasSearched,
    required this.suggestions,
    required this.selectedItem,
    required this.onItemSelected,
    required this.onDismiss,
  });

  static OverlayEntry createEntry({
    required BuildContext context,
    required LayerLink layerLink,
    required double Function() widthProvider,
    required bool Function() isLoadingProvider,
    required bool Function() hasSearchedProvider,
    required List<MasterItemModel> Function() suggestionsProvider,
    required MasterItemModel? Function() selectedItemProvider,
    required ValueChanged<MasterItemModel> onItemSelected,
    required VoidCallback onDismiss,
  }) {
    return OverlayEntry(
      builder: (ctx) {
        return MasterItemSuggestionsOverlay(
          layerLink: layerLink,
          width: widthProvider(),
          isLoading: isLoadingProvider(),
          hasSearched: hasSearchedProvider(),
          suggestions: suggestionsProvider(),
          selectedItem: selectedItemProvider(),
          onItemSelected: onItemSelected,
          onDismiss: onDismiss,
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Stack(
      children: [
        Positioned.fill(
          child: GestureDetector(
            behavior: HitTestBehavior.translucent,
            onTap: onDismiss,
          ),
        ),
        Positioned(
          width: width,
          child: CompositedTransformFollower(
            link: layerLink,
            showWhenUnlinked: false,
            offset: const Offset(0.0, 48.0),
            child: Material(
              elevation: 8,
              borderRadius: BorderRadius.circular(8),
              color: Theme.of(context).cardColor,
              child: Container(
                constraints: const BoxConstraints(maxHeight: 280),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: AppTheme.cobalt.withValues(alpha: 0.3),
                    width: 1.2,
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: AppTheme.black.withValues(alpha: 0.08),
                      blurRadius: 10,
                      offset: const Offset(0, 4),
                    ),
                  ],
                ),
                child: _buildSuggestionsContent(context, l),
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildSuggestionsContent(BuildContext context, AppLocalizations l) {
    if (isLoading) {
      return Container(
        padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 16),
        alignment: Alignment.center,
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: AppTheme.cobalt,
              ),
            ),
            const SizedBox(width: 12),
            Text(
              l.isArabic ? 'جاري البحث في الكتالوج...' : 'Searching catalog...',
              style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
            ),
          ],
        ),
      );
    }

    if (hasSearched && suggestions.isEmpty) {
      return Container(
        padding: const EdgeInsets.all(16),
        alignment: Alignment.center,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.search_off_rounded,
              size: 28,
              color: AppTheme.textMuted,
            ),
            const SizedBox(height: 6),
            Text(
              l.masterItemNoResults,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.bold,
                color: AppTheme.charcoal,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 4),
            Text(
              l.masterItemCustomManual,
              style: const TextStyle(
                fontSize: 11,
                color: AppTheme.textSecondary,
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.symmetric(vertical: 4),
      shrinkWrap: true,
      itemCount: suggestions.length,
      separatorBuilder: (_, __) => const Divider(
        height: 1,
        thickness: 0.5,
        color: AppTheme.cloudWhite,
      ),
      itemBuilder: (context, index) {
        final item = suggestions[index];
        final isSelected = selectedItem?.itemId == item.itemId;

        return MasterItemSuggestionTile(
          item: item,
          isSelected: isSelected,
          onTap: () => onItemSelected(item),
        );
      },
    );
  }
}
