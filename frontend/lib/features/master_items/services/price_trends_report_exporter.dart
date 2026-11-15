import 'package:flutter/material.dart';

import '../../../core/widgets/copyable_data_helper.dart';
import '../models/item_price_trends_model.dart';
import '../models/master_item_model.dart';

/// Pure Localized Markdown Report Exporter for Item Price Trends
/// Complies with Rule 5 (Anti-Stacking & Pure Single-Locale Presentation).
/// Generates 100% Arabic or 100% English markdown without mixed parenthetical terms.
class PriceTrendsReportExporter {
  static void copyReport({
    required BuildContext context,
    required MasterItemModel item,
    required ItemPriceTrendsModel trends,
  }) {
    final isArabic = Directionality.of(context) == TextDirection.rtl;
    final now = DateTime.now();
    final formattedDate =
        '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';

    final buffer = StringBuffer();

    final avgPrice = trends.averageUnitPriceFx;
    final minPrice = trends.minUnitPriceFx;
    final maxPrice = trends.maxUnitPriceFx;
    final spread = maxPrice - minPrice;
    final variancePct = avgPrice > 0 ? (spread / avgPrice) * 100 : 0.0;
    final stabilityScore = (100.0 - variancePct).clamp(0.0, 100.0);
    final currency =
        trends.history.isNotEmpty ? trends.history.first.currency : 'USD';
    final avgMarkup = trends.averageMarkupPercent ?? 0.0;
    final markupMultiplier = 1.0 + (avgMarkup / 100.0);

    if (isArabic) {
      buffer.writeln('# 📊 التقرير الفني لتحليل اتجاه الأسعار ومقارنة الصفقات');
      buffer.writeln('**تاريخ التقرير:** $formattedDate | **نظام إدارة الاستيراد الموحد (ImportFlow ERP)**');
      buffer.writeln('---');

      // 1. المواصفات
      buffer.writeln('## 1. مواصفات السلعة والتعريفة الجمركية');
      buffer.writeln('- **كود الصنف الداخلي:** `${item.itemCode}`');
      buffer.writeln('- **توصيف الصنف المعتمد:** ${item.descriptionAr}');
      if (item.descriptionEn != null && item.descriptionEn!.isNotEmpty) {
        buffer.writeln('- **المسمى باللغة الإنجليزية:** ${item.descriptionEn}');
      }
      buffer.writeln('- **بند التعريفة الجمركية:** ${item.hsCode ?? 'غير محدد'}');
      buffer.writeln('- **ضريبة الوارد:** ${item.lastCustomsDutyPct?.toStringAsFixed(1) ?? '0.0'}%');
      buffer.writeln('- **ضريبة القيمة المضافة:** ${item.lastVatPct?.toStringAsFixed(1) ?? '14.0'}%');
      buffer.writeln('- **وحدة القياس المعتمدة:** ${item.defaultUom}');
      buffer.writeln('- **الأبعاد والوزن:** ${item.cbmPerUnit} م³ للوحدة | ${item.grossWeightKg} كجم قائم');
      buffer.writeln('---');

      // 2. مؤشرات الأداء
      buffer.writeln('## 2. مؤشرات الأداء السعري والتكلفة');
      buffer.writeln('- **أقل سعر شراء مسجل:** ${minPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **أعلى سعر شراء مسجل:** ${maxPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **متوسط سعر الشراء:** ${avgPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **المدى السعري والتذبذب:** ${spread.toStringAsFixed(2)} $currency (${variancePct.toStringAsFixed(1)}%)');
      buffer.writeln(
          '- **مؤشر استقرار السعر:** ${stabilityScore.toStringAsFixed(0)}% (${variancePct <= 8 ? 'استقرار ممتاز' : variancePct <= 20 ? 'تذبذب معتدل' : 'تذبذب مرتفع'})');
      buffer.writeln(
          '- **متوسط نسبة الإضافة الجمركية:** +${avgMarkup.toStringAsFixed(1)}% (معامل وصول ${markupMultiplier.toStringAsFixed(2)} ضعف)');
      if (trends.averageLandedCostEgp != null) {
        buffer.writeln(
            '- **متوسط تكلفة الوصول الفعلية:** ${trends.averageLandedCostEgp!.toStringAsFixed(2)} جنيه مصري');
      }
      buffer.writeln('- **إجمالي الصفقات المدروسة:** ${trends.totalPurchasesCount} صفقة مسجلة');
      buffer.writeln('---');

      // 3. جدول الصفقات
      buffer.writeln('## 3. سجل الصفقات التاريخية وتكلفة الوصول');
      buffer.writeln(
          '| م | التاريخ | أمر الشراء | ملف الاستيراد | المورد | الكمية | السعر الأجنبي | سعر الصرف | السعر بالجنيه | تكلفة الوصول | نسبة الإضافة |');
      buffer.writeln('|---|---|---|---|---|---|---|---|---|---|---|');

      for (var i = 0; i < trends.history.length; i++) {
        final h = trends.history[i];
        buffer.writeln(
            '| ${i + 1} | ${h.poDate ?? '-'} | ${h.poNumber ?? '-'} | ${h.importFileCode ?? '-'} | ${h.supplierName ?? '-'} | ${h.quantity?.toStringAsFixed(0) ?? '-'} | ${h.unitPriceFx.toStringAsFixed(2)} ${h.currency} | ${h.exchangeRate.toStringAsFixed(2)} | ${h.unitPriceEgp?.toStringAsFixed(2) ?? '-'} | ${h.landedCostEgp?.toStringAsFixed(2) ?? '-'} | ${h.landedCostMarkup != null ? '+${h.landedCostMarkup!.toStringAsFixed(1)}%' : '-'} |');
      }
      buffer.writeln('---');

      // 4. التوصية
      buffer.writeln('## 4. التوصية الاستراتيجية لمدير الشراء');
      if (variancePct <= 8.0) {
        buffer.writeln(
            '✅ يتميز الصنف باستقرار سعري ممتاز عبر الصفقات السابقة، مع معامل إضافة جمركي مستقر بمعدل +${avgMarkup.toStringAsFixed(1)}%. يُوصى بالاعتماد على أسعار العقود طويلة الأجل.');
      } else {
        buffer.writeln(
            '⚠️ يُظهر الصنف تبايناً سعرياً بنسبة ${variancePct.toStringAsFixed(1)}% بين أقل سعر وأعلى سعر. يُوصى بتوحيد التفاوض واستهداف عروض الموردين الأفضل سعراً مع مراجعة تكاليف الشحن والأرضيات.');
      }
    } else {
      buffer.writeln('# 📊 Technical Report: Price Trends & Procurement Benchmarking');
      buffer.writeln('**Report Date:** $formattedDate | **ImportFlow ERP System**');
      buffer.writeln('---');

      // 1. Item Specs
      buffer.writeln('## 1. Item Specifications & Customs Classification');
      buffer.writeln('- **Internal Item Code:** `${item.itemCode}`');
      buffer.writeln('- **Standard Description:** ${item.descriptionEn ?? item.descriptionAr}');
      buffer.writeln('- **Tariff HS Code:** ${item.hsCode ?? 'Unspecified'}');
      buffer.writeln('- **Customs Duty Rate:** ${item.lastCustomsDutyPct?.toStringAsFixed(1) ?? '0.0'}%');
      buffer.writeln('- **VAT Rate:** ${item.lastVatPct?.toStringAsFixed(1) ?? '14.0'}%');
      buffer.writeln('- **Standard Unit of Measure:** ${item.defaultUom}');
      buffer.writeln('- **Volume & Weight:** ${item.cbmPerUnit} CBM/Unit | ${item.grossWeightKg} KG Gross');
      buffer.writeln('---');

      // 2. Executive KPIs
      buffer.writeln('## 2. Executive Price & Cost Performance Metrics');
      buffer.writeln('- **Lowest Purchase Price:** ${minPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **Highest Purchase Price:** ${maxPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **Average Purchase Price:** ${avgPrice.toStringAsFixed(2)} $currency');
      buffer.writeln('- **Price Spread & Volatility:** ${spread.toStringAsFixed(2)} $currency (${variancePct.toStringAsFixed(1)}%)');
      buffer.writeln(
          '- **Price Stability Index:** ${stabilityScore.toStringAsFixed(0)}% (${variancePct <= 8 ? 'Highly Stable' : variancePct <= 20 ? 'Moderate Volatility' : 'High Volatility'})');
      buffer.writeln(
          '- **Average Landed Cost Markup:** +${avgMarkup.toStringAsFixed(1)}% (Landed Multiplier ${markupMultiplier.toStringAsFixed(2)}x)');
      if (trends.averageLandedCostEgp != null) {
        buffer.writeln(
            '- **Average Actual Landed Cost:** ${trends.averageLandedCostEgp!.toStringAsFixed(2)} EGP');
      }
      buffer.writeln('- **Total Evaluated Deals:** ${trends.totalPurchasesCount} transactions');
      buffer.writeln('---');

      // 3. Historical Deals Matrix
      buffer.writeln('## 3. Historical Deals & Landed Cost Register');
      buffer.writeln(
          '| # | Date | PO Number | Import File | Supplier | Quantity | Foreign Price | FX Rate | Price (EGP) | Landed Cost (EGP) | Markup % |');
      buffer.writeln('|---|---|---|---|---|---|---|---|---|---|---|');

      for (var i = 0; i < trends.history.length; i++) {
        final h = trends.history[i];
        buffer.writeln(
            '| ${i + 1} | ${h.poDate ?? '-'} | ${h.poNumber ?? '-'} | ${h.importFileCode ?? '-'} | ${h.supplierName ?? '-'} | ${h.quantity?.toStringAsFixed(0) ?? '-'} | ${h.unitPriceFx.toStringAsFixed(2)} ${h.currency} | ${h.exchangeRate.toStringAsFixed(2)} | ${h.unitPriceEgp?.toStringAsFixed(2) ?? '-'} | ${h.landedCostEgp?.toStringAsFixed(2) ?? '-'} | ${h.landedCostMarkup != null ? '+${h.landedCostMarkup!.toStringAsFixed(1)}%' : '-'} |');
      }
      buffer.writeln('---');

      // 4. Strategic Recommendation
      buffer.writeln('## 4. Strategic Procurement Recommendation');
      if (variancePct <= 8.0) {
        buffer.writeln(
            '✅ Item demonstrates high price stability across past transactions with consistent landed markup (+${avgMarkup.toStringAsFixed(1)}%). Long-term contract rates are recommended.');
      } else {
        buffer.writeln(
            '⚠️ Item shows a price variance of ${variancePct.toStringAsFixed(1)}% between lowest and highest rates. Volume consolidation and target negotiation with top-tier suppliers are recommended.');
      }
    }

    CopyHelper.copy(
      context,
      buffer.toString(),
      customMessage: isArabic
          ? 'تم نسخ التقرير الفني للمقارنة إلى الحافظة بنجاح'
          : 'Technical price trends report copied to clipboard successfully',
    );
  }
}
