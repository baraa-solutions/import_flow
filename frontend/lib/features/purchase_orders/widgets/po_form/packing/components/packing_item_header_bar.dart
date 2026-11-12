import 'package:flutter/material.dart';

import '../../../../../../core/localization/app_localizations.dart';
import '../../../../../../core/theme/app_theme.dart';
import '../../../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../../models/purchase_order_model.dart';
import '../../../../utils/po_row_list.dart';
import '../../../po_form_dialog.dart';
import '../../po_hs_picker_dialog.dart';

/// Header bar for packing item card (< 90 lines).
class PackingItemHeaderBar extends StatelessWidget {
  final POFormDialogState dialog;
  final int idx;
  final PackingListItemModel p;
  final bool isMismatched;
  final List<CustomsTariffModel> tariffs;
  final bool isArabic;
  final AppLocalizations l;

  const PackingItemHeaderBar({
    super.key,
    required this.dialog,
    required this.idx,
    required this.p,
    required this.isMismatched,
    required this.tariffs,
    required this.isArabic,
    required this.l,
  });

  String? get _presetLabel {
    final t = p.packageType.toLowerCase();
    final isP = t.contains('pallet') || t.contains('بالت') || p.packageType == 'PX' || p.packageType == 'PL';
    final isE = (p.lengthCm == 120 && p.widthCm == 80) || (p.lengthCm == 80 && p.widthCm == 120);
    final isS = (p.lengthCm == 120 && p.widthCm == 100) || (p.lengthCm == 100 && p.widthCm == 120);
    return isE ? (isArabic ? 'يورو 120×80' : 'Euro 120x80') : isS ? (isArabic ? 'قياسي 120×100' : 'Std 120x100') : isP ? (isArabic ? 'طرد بالتة' : 'Pallet') : null;
  }

  Widget _txt(String kId, String? val, String lbl, ValueChanged<String> fn, {String? hint, String? Function(String?)? valFn, int flex = 3}) =>
      Expanded(flex: flex, child: TextFormField(key: ValueKey('po_pkg_${kId}_${PoRowList.keyOf(p)}'), initialValue: val ?? '', decoration: InputDecoration(labelText: lbl, hintText: hint, isDense: true), validator: valFn, onChanged: fn));

  @override
  Widget build(BuildContext context) {
    final preset = _presetLabel;
    return Row(
      children: [
        Container(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: 8, vertical: 4),
          decoration: BoxDecoration(color: isMismatched ? AppTheme.crimson.withValues(alpha: 0.15) : AppTheme.cobalt.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(4)),
          child: Text(l.pkgCardNumber(idx + 1), style: TextStyle(fontWeight: FontWeight.bold, color: isMismatched ? AppTheme.crimson : AppTheme.cobalt, fontSize: 12)),
        ),
        const SizedBox(width: 8),
        Expanded(
          flex: 3,
          child: InkWell(
            onTap: () async {
              final picked = await PoHsPickerDialog.show(context, tariffs);
              if (picked != null) dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(hsCode: picked.hsCode));
            },
            child: InputDecorator(
              decoration: InputDecoration(labelText: l.hsCodeSearchFieldLabel, isDense: true, suffixIcon: isMismatched ? const Icon(Icons.warning_amber_rounded, color: AppTheme.crimson, size: 16) : null),
              child: Text(p.hsCode.isNotEmpty ? p.hsCode : l.selectTariffItemHint, style: TextStyle(fontWeight: p.hsCode.isNotEmpty ? FontWeight.bold : FontWeight.normal, color: isMismatched ? AppTheme.crimson : (p.hsCode.isNotEmpty ? AppTheme.cobalt : AppTheme.textSecondary), fontSize: 12), overflow: TextOverflow.ellipsis),
            ),
          ),
        ),
        const SizedBox(width: 8),
        _txt('code', p.itemCode, l.itemCodeLabel, (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(itemCode: v.trim())), valFn: (v) => v == null || v.trim().isEmpty ? l.fieldRequired : null, flex: 2),
        const SizedBox(width: 8),
        _txt('main_desc', p.mainDescription, isArabic ? 'الوصف الرئيسي' : 'Main Description', (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(mainDescription: v.trim().isNotEmpty ? v.trim() : null))),
        const SizedBox(width: 8),
        _txt('desc', p.description, l.itemDescriptionLabel, (v) => dialog.updateState(() => dialog.dialogPackingItems[idx] = p.copyWith(description: v.trim().isNotEmpty ? v.trim() : null)), hint: l.itemNameOrDescHint),
        if (preset != null) ...[
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 6, vertical: 3),
            decoration: BoxDecoration(color: AppTheme.cobalt.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(4), border: Border.all(color: AppTheme.cobaltBorder)),
            child: Text(preset, style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.cobalt)),
          ),
        ],
        IconButton(icon: const Icon(Icons.copy_rounded, color: AppTheme.cobalt, size: 20), tooltip: isArabic ? 'استنساخ الطرد' : 'Clone Package', onPressed: () => dialog.clonePackingItem(idx)),
        IconButton(icon: const Icon(Icons.remove_circle_outline, color: AppTheme.crimson, size: 20), tooltip: isArabic ? 'حذف الطرد' : 'Remove Package', onPressed: () => dialog.updateState(() => dialog.dialogPackingItems.removeAt(idx))),
      ],
    );
  }
}
