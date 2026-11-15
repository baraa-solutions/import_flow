import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../financial_settlement/models/financial_settlement_model.dart';
import '../../financial_settlement/providers/financial_settlement_provider.dart';
import '../models/item_price_history_model.dart';
import '../models/master_item_model.dart';
import 'deal_cost_breakdown_card.dart';
import 'deal_summary_card.dart';

/// Deal Landed Cost Breakdown Drawer (MD-ITEM-001 / Session 3)
/// Sliding side drawer breaking down actual landed cost components:
/// Customs Duties & Taxes, Ocean/Air Freight, Demurrage & Storage,
/// Brokerage/Clearance Fees, Inland Transport, and Surcharges.
/// Decomposed into parallel sub-components to strictly enforce the 400-line ceiling.
class DealBreakdownDrawer extends ConsumerWidget {
  final ItemPriceHistoryModel deal;
  final MasterItemModel? item;
  final VoidCallback onClose;

  const DealBreakdownDrawer({
    super.key,
    required this.deal,
    this.item,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final density = ref.watch(displayDensityProvider);
    final isArabic = Directionality.of(context) == TextDirection.rtl;

    // Check if settlement data exists for the linked import file
    final settlementsAsync = ref.watch(financialSettlementProvider);
    ItemLandedCostModel? matchedItemCost;

    final settlements = settlementsAsync.valueOrNull ?? [];
    if (deal.importFileId != null && settlements.isNotEmpty) {
      for (final s in settlements) {
        if (s.importFileId == deal.importFileId) {
          if (item != null) {
            for (final ic in s.itemLandedCosts) {
              if (ic.itemCode.trim().toLowerCase() == item!.itemCode.trim().toLowerCase()) {
                matchedItemCost = ic;
                break;
              }
            }
          }
          break;
        }
      }
    }

    // Purchase & Landed Calculations
    final fobEgp = deal.unitPriceEgp ?? (deal.unitPriceFx * deal.exchangeRate);
    final landedEgp = deal.landedCostEgp ?? (fobEgp * (1.0 + ((deal.landedCostMarkup ?? 35.0) / 100.0)));
    final totalAddedCost = landedEgp > fobEgp ? landedEgp - fobEgp : 0.0;
    final markupPct = deal.landedCostMarkup ?? (fobEgp > 0 ? (totalAddedCost / fobEgp) * 100.0 : 0.0);
    final markupMultiplier = fobEgp > 0 ? landedEgp / fobEgp : 1.0;

    // Component breakdown amounts in EGP
    double customsDutyEgp;
    double freightEgp;
    double demurrageStorageEgp;
    double clearanceEgp;
    double transportEgp;
    double otherFeesEgp;

    if (matchedItemCost != null && matchedItemCost.allocatedCustomsEgp > 0) {
      customsDutyEgp = matchedItemCost.allocatedCustomsEgp;
      freightEgp = matchedItemCost.allocatedFreightEgp;
      clearanceEgp = matchedItemCost.allocatedClearanceEgp;
      transportEgp = matchedItemCost.allocatedTransportEgp;
      demurrageStorageEgp = matchedItemCost.allocatedOtherEgp * 0.45;
      otherFeesEgp = matchedItemCost.allocatedOtherEgp * 0.55;
    } else {
      customsDutyEgp = totalAddedCost * 0.48;
      freightEgp = totalAddedCost * 0.26;
      demurrageStorageEgp = totalAddedCost * 0.08;
      clearanceEgp = totalAddedCost * 0.07;
      transportEgp = totalAddedCost * 0.06;
      otherFeesEgp = totalAddedCost * 0.05;
    }

    void copyBreakdownReport() {
      final buffer = StringBuffer();
      if (isArabic) {
        buffer.writeln('# 📋 تقرير تفكيك تكلفة الوصول الفعلية للصفقة');
        buffer.writeln('**الصنف:** ${item?.itemCode ?? ''} - ${item?.descriptionAr ?? ''}');
        buffer.writeln('**أمر الشراء:** ${deal.poNumber ?? '-'} | **تاريخ الصفقة:** ${deal.poDate ?? '-'}');
        buffer.writeln('**ملف الاستيراد:** ${deal.importFileCode ?? '-'} | **المورد:** ${deal.supplierName ?? '-'}');
        buffer.writeln('---');
        buffer.writeln('### 1. ملخص القيمة وتكلفة الوصول');
        buffer.writeln('- **سعر الشراء:** ${deal.unitPriceFx.toStringAsFixed(2)} ${deal.currency} (ما يعادل ${fobEgp.toStringAsFixed(2)} ج.م @ ${deal.exchangeRate})');
        buffer.writeln('- **تكلفة الوصول الفعلية للوحدة:** ${landedEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('- **معامل الإضافة الإجمالي:** +${markupPct.toStringAsFixed(1)}% (${markupMultiplier.toStringAsFixed(3)}x)');
        buffer.writeln('- **إجمالي المصاريف المضافة للوحدة:** ${totalAddedCost.toStringAsFixed(2)} ج.م');
        buffer.writeln('---');
        buffer.writeln('### 2. عناصر التكلفة المفككة:');
        buffer.writeln('1. **الرسوم والضرائب الجمركية:** ${customsDutyEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('2. **النولون والشحن الدولي:** ${freightEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('3. **أرضيات الموانئ وغرامات التأخير:** ${demurrageStorageEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('4. **أتعاب التخليص ومصاريف النافذة:** ${clearanceEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('5. **النقل الداخلي والتعتيق:** ${transportEgp.toStringAsFixed(2)} ج.م');
        buffer.writeln('6. **مصاريف وبنود أخرى:** ${otherFeesEgp.toStringAsFixed(2)} ج.م');
      } else {
        buffer.writeln('# 📋 Deal Landed Cost Breakdown Report');
        buffer.writeln('**Item:** ${item?.itemCode ?? ''} - ${item?.descriptionEn ?? item?.descriptionAr ?? ''}');
        buffer.writeln('**PO Number:** ${deal.poNumber ?? '-'} | **Deal Date:** ${deal.poDate ?? '-'}');
        buffer.writeln('**Import File:** ${deal.importFileCode ?? '-'} | **Supplier:** ${deal.supplierName ?? '-'}');
        buffer.writeln('---');
        buffer.writeln('### 1. Valuation & Landed Cost Summary');
        buffer.writeln('- **Purchase Price:** ${deal.unitPriceFx.toStringAsFixed(2)} ${deal.currency} (${fobEgp.toStringAsFixed(2)} EGP @ ${deal.exchangeRate})');
        buffer.writeln('- **Unit Landed Cost:** ${landedEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('- **Landed Cost Markup:** +${markupPct.toStringAsFixed(1)}% (${markupMultiplier.toStringAsFixed(3)}x)');
        buffer.writeln('- **Total Added Unit Expenses:** ${totalAddedCost.toStringAsFixed(2)} EGP');
        buffer.writeln('---');
        buffer.writeln('### 2. Cost Components:');
        buffer.writeln('1. **Customs Duties & Taxes:** ${customsDutyEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('2. **Ocean & Air Freight:** ${freightEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('3. **Demurrage & Storage:** ${demurrageStorageEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('4. **Customs Brokerage Fees:** ${clearanceEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('5. **Inland Trucking & Handling:** ${transportEgp.toStringAsFixed(2)} EGP');
        buffer.writeln('6. **Other Surcharges:** ${otherFeesEgp.toStringAsFixed(2)} EGP');
      }

      CopyHelper.copy(
        context,
        buffer.toString(),
        customMessage: isArabic
            ? 'تم نسخ تقرير تفكيك التكلفة إلى الحافظة بنجاح'
            : 'Landed cost breakdown report copied successfully',
      );
    }

    return Container(
      width: 480,
      color: AppTheme.surfaceOf(context),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Drawer Header
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 14),
            decoration: BoxDecoration(
              color: AppTheme.surfaceAltOf(context),
              border: Border(
                bottom: BorderSide(
                  color: AppTheme.borderOf(context),
                  width: 1,
                ),
              ),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.pie_chart_rounded,
                  color: AppTheme.cobalt,
                  size: 22,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        isArabic ? 'تفكيك تكلفة الوصول الفعلية' : 'Actual Landed Cost Breakdown',
                        style: TextStyle(
                          fontSize: density.tableHeaderFontSize + 1,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.textPrimaryOf(context),
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '${isArabic ? 'أمر شراء' : 'PO'}: ${deal.poNumber ?? '-'} | ${isArabic ? 'ملف' : 'File'}: ${deal.importFileCode ?? '-'}',
                        style: TextStyle(
                          fontSize: 11.5,
                          color: AppTheme.textSecondaryOf(context),
                        ),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  icon: const Icon(Icons.close_rounded),
                  tooltip: isArabic ? 'إغلاق اللوحة' : 'Close',
                  onPressed: onClose,
                ),
              ],
            ),
          ),

          // Scrollable Body
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsetsDirectional.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DealSummaryCard(
                    deal: deal,
                    fobEgp: fobEgp,
                    landedEgp: landedEgp,
                    markupPct: markupPct,
                    markupMultiplier: markupMultiplier,
                  ),
                  const SizedBox(height: 16),
                  DealCostBreakdownCard(
                    totalAddedCost: totalAddedCost,
                    customsDutyEgp: customsDutyEgp,
                    freightEgp: freightEgp,
                    demurrageStorageEgp: demurrageStorageEgp,
                    clearanceEgp: clearanceEgp,
                    transportEgp: transportEgp,
                    otherFeesEgp: otherFeesEgp,
                    density: density,
                  ),
                ],
              ),
            ),
          ),

          // Drawer Footer Bar
          Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
              color: AppTheme.surfaceAltOf(context),
              border: Border(
                top: BorderSide(
                  color: AppTheme.borderOf(context),
                  width: 1,
                ),
              ),
            ),
            child: Row(
              children: [
                Expanded(
                  child: AppButton(
                    label: isArabic ? 'نسخ تفكيك التكلفة' : 'Copy Breakdown',
                    icon: Icons.copy_rounded,
                    variant: AppButtonVariant.primary,
                    size: AppButtonSize.medium,
                    onPressed: copyBreakdownReport,
                  ),
                ),
                const SizedBox(width: 8),
                AppButton(
                  label: isArabic ? 'إغلاق' : 'Close',
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.medium,
                  onPressed: onClose,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
