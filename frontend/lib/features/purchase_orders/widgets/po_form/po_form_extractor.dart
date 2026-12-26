import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../currencies/models/currency_model.dart';
import '../../../customs_tariff/models/customs_tariff_model.dart';
import '../../../experience_guide/models/guide_entry_model.dart';
import '../../../experience_guide/providers/experience_guide_provider.dart';
import '../../../import_companies/models/import_company_model.dart';
import '../../../import_files/providers/import_files_provider.dart';
import '../../../incoterms/models/incoterm_model.dart';
import '../../../incoterms/providers/incoterms_provider.dart';
import '../../../suppliers/models/supplier_model.dart';
import '../../../suppliers/providers/suppliers_provider.dart';
import '../../models/purchase_order_model.dart';
import '../../utils/po_hs_tariff_matcher.dart';
import '../../utils/po_payment_terms.dart';
import 'po_entity_matcher.dart';
import 'po_form_rate_resolver.dart';

export 'po_form_rate_resolver.dart';

/// Data class holding extracted fields from invoice / packing list.
class PoExtractionResult {
  final String? piNumber;
  final String? poReference;
  final DateTime? orderDate;
  final int? companyId;
  final int? supplierId;
  final int? incotermId;
  final int? currencyId;
  final String? countryOfOrigin;
  final String? paymentTerms;
  final List<POLineItemModel>? items;
  final List<PackingListItemModel>? packingItems;

  const PoExtractionResult({
    this.piNumber,
    this.poReference,
    this.orderDate,
    this.companyId,
    this.supplierId,
    this.incotermId,
    this.currencyId,
    this.countryOfOrigin,
    this.paymentTerms,
    this.items,
    this.packingItems,
  });
}

/// Helper extraction, normalization, and entity matching methods for the PO Form.
class PoFormExtractor {
  static List<Map<String, String>> get countryOptions => PoEntityMatcher.countryOptions;

  static String? normalizeCountryName(String? raw) => PoEntityMatcher.normalizeCountryName(raw);

  static dynamic getExt(Map<String, dynamic> ext, List<String> candidateKeys) =>
      PoEntityMatcher.getExt(ext, candidateKeys);

  static int? matchCompanyId(Map<String, dynamic> ext, List<ImportCompanyModel> companies) =>
      PoEntityMatcher.matchCompanyId(ext, companies);

  static int? matchSupplierId(Map<String, dynamic> ext, List<SupplierModel> suppliers) =>
      PoEntityMatcher.matchSupplierId(ext, suppliers);

  static int? matchIncotermId(dynamic extOrRaw, List<IncotermModel> incoterms) =>
      PoEntityMatcher.matchIncotermId(extOrRaw, incoterms);

  static int? matchCurrencyId(dynamic extOrRaw, List<CurrencyModel> currencies) =>
      PoEntityMatcher.matchCurrencyId(extOrRaw, currencies);

  static String formatDecimalInput(double val) {
    if (val == val.roundToDouble()) {
      return val.toInt().toString();
    }
    return val.toString().replaceAll(RegExp(r'0*$'), '').replaceAll(RegExp(r'\.$'), '');
  }

  static int numToInt(dynamic val, [int fallback = 0]) {
    if (val == null) return fallback;
    if (val is int) return val;
    if (val is num) return val.toInt();
    if (val is String) return int.tryParse(val) ?? fallback;
    return fallback;
  }

  static double numToDouble(dynamic val, [double fallback = 0.0]) {
    if (val == null) return fallback;
    if (val is num) return val.toDouble();
    if (val is String) return double.tryParse(val) ?? fallback;
    return fallback;
  }

  static DateTime? parseFlexDate(String? rawStr) {
    if (rawStr == null || rawStr.trim().isEmpty) return null;
    final s = rawStr.trim();
    final parsedIso = DateTime.tryParse(s);
    if (parsedIso != null) return parsedIso;

    final parts = s.split(RegExp(r'[/-]'));
    if (parts.length == 3) {
      final p0 = int.tryParse(parts[0]);
      final p1 = int.tryParse(parts[1]);
      final p2 = int.tryParse(parts[2]);
      if (p0 == null || p1 == null || p2 == null) return null;
      if (p2 > 1000 && p1 >= 1 && p1 <= 12 && p0 >= 1 && p0 <= 31) {
        return DateTime(p2, p1, p0);
      } else if (p0 > 1000 && p1 >= 1 && p1 <= 12 && p2 >= 1 && p2 <= 31) {
        return DateTime(p0, p1, p2);
      }
    }
    return null;
  }

  static PoExtractionResult extract({
    required Map<String, dynamic> ext,
    required String targetTab,
    required List<ImportCompanyModel> companies,
    required List<SupplierModel> suppliers,
    required List<IncotermModel> incoterms,
    required List<CurrencyModel> currencies,
    required List<CustomsTariffModel> tariffs,
    required List<POLineItemModel> existingItems,
  }) {
    String? piNum;
    String? poRef;
    DateTime? orderDate;
    int? compId;
    int? suppId;
    int? incoId;
    int? currId;
    String? countryOfOrigin;
    String? paymentTerms;
    List<POLineItemModel>? lineItems;
    List<PackingListItemModel>? packingItems;

    if (targetTab == 'invoice' || targetTab == 'all') {
      piNum = (ext['invoice_number'] ?? ext['po_number'] ?? ext['proforma_invoice_number'])?.toString();
      poRef = (ext['po_reference'] ?? ext['reference'] ?? ext['order_title'])?.toString();
      final dStr = (ext['order_date'] ?? ext['invoice_date'] ?? ext['date'])?.toString();
      if (dStr != null && dStr.isNotEmpty) orderDate = parseFlexDate(dStr);

      compId = matchCompanyId(ext, companies);
      suppId = matchSupplierId(ext, suppliers);
      incoId = matchIncotermId(ext, incoterms);
      currId = matchCurrencyId(ext, currencies);

      final rawCty = getExt(ext, ['country_of_origin', 'country', 'origin_country'])?.toString().trim();
      if (rawCty != null) countryOfOrigin = normalizeCountryName(rawCty);

      paymentTerms = PoPaymentTerms.fromText((ext['payment_terms'] ?? ext['terms'])?.toString());

      if (ext['items'] is List && (ext['items'] as List).isNotEmpty) {
        lineItems = (ext['items'] as List).asMap().entries.map((e) {
          final rawHs = (e.value['hs_code'] ?? ext['hs_code'])?.toString().trim();
          final matched = matchTariffForPrintedHs(rawHs, tariffs, (t) => t.hsCode);
          final q = numToDouble(e.value['quantity'], 0.0);
          final p = numToDouble(e.value['unit_price'], 0.0);
          final rawTot = numToDouble(e.value['total_price']);
          final tot = rawTot > 0 ? rawTot : (q * p);
          return POLineItemModel(
            itemCode: e.value['item_code']?.toString(),
            mainDescription: e.value['main_description']?.toString(),
            descriptionAr: (e.value['description'] ?? e.value['item_name'] ?? '').toString(),
            descriptionEn: e.value['description_en']?.toString(),
            tariffId: matched?.tariffId,
            hsCode: rawHs,
            quantity: q,
            unitOfMeasure: (e.value['unit'] ?? e.value['unit_of_measure'] ?? '').toString(),
            unitPrice: p,
            totalPrice: tot,
            cbmPerUnit: numToDouble(e.value['cbm_per_unit']),
            totalCbm: numToDouble(e.value['total_cbm'] ?? e.value['cbm']),
            grossWeightKg: numToDouble(e.value['gross_weight_kg']),
            netWeightKg: numToDouble(e.value['net_weight_kg']),
          );
        }).toList();

        // Preserve every declared line item row (including duplicates across orders/specs with the same code, qty, or price).
      }
    }

    if (targetTab == 'packing' || targetTab == 'all') {
      final rawPackingList = ext['packing_list_items'] ?? ext['packing_items'] ?? (targetTab == 'packing' ? ext['items'] : null);
      if (rawPackingList is List && rawPackingList.isNotEmpty) {
        packingItems = rawPackingList.asMap().entries.map((e) {
          final idx = e.key;
          final p = Map<String, dynamic>.from(e.value as Map);
          return PackingListItemModel(
            hsCode: (p['hs_code'] ?? (idx < existingItems.length ? existingItems[idx].hsCode : "")).toString(),
            itemCode: (p['item_code'] ?? 'ITEM-${(idx + 1).toString().padLeft(3, "0")}').toString(),
            mainDescription: p['main_description']?.toString(),
            description: (p['description'] ?? p['item_name'] ?? (idx < existingItems.length ? existingItems[idx].descriptionAr : "")).toString(),
            qtyPcs: numToDouble(p['qty_pcs'] ?? p['quantity'], 0.0),
            qtyPkg: numToDouble(p['qty_pkg'], 0.0),
            packageType: p['package_type']?.toString() ?? '',
            unit: PackingListItemModel.normalizeLengthUnit(p['unit']?.toString()),
            lengthCm: numToDouble(p['length_cm'], 0.0),
            widthCm: numToDouble(p['width_cm'], 0.0),
            heightCm: numToDouble(p['height_cm'], 0.0),
            grossWeightUnitKg: numToDouble(p['gross_weight_unit_kg'] ?? p['gross_weight_kg'], 0.0),
            totalGrossWeightKg: numToDouble(p['total_gross_weight_kg']),
            totalNetWeightKg: numToDouble(p['total_net_weight_kg']),
            totalCbm: numToDouble(p['total_cbm']),
          );
        }).toList();
      }
    }

    // Reconcile packing list metrics into line items only when the item_code is unique on both sides.
    if (packingItems != null && packingItems.isNotEmpty) {
      final baseItems = lineItems ?? List<POLineItemModel>.from(existingItems);
      if (baseItems.isNotEmpty) {
        final baseCounts = <String, int>{};
        for (final it in baseItems) {
          final c = it.itemCode?.trim().toUpperCase();
          if (c != null && c.isNotEmpty && !c.startsWith('ITEM-')) {
            baseCounts[c] = (baseCounts[c] ?? 0) + 1;
          }
        }
        final packCounts = <String, int>{};
        for (final p in packingItems) {
          final c = p.itemCode.trim().toUpperCase();
          if (c.isNotEmpty && !c.startsWith('ITEM-')) {
            packCounts[c] = (packCounts[c] ?? 0) + 1;
          }
        }

        final reconciled = <POLineItemModel>[];
        for (final it in baseItems) {
          final itCode = it.itemCode?.trim().toUpperCase();
          PackingListItemModel? match;
          if (itCode != null &&
              itCode.isNotEmpty &&
              !itCode.startsWith('ITEM-') &&
              baseCounts[itCode] == 1 &&
              packCounts[itCode] == 1) {
            match = packingItems.where((p) => p.itemCode.trim().toUpperCase() == itCode).firstOrNull;
          }
          if (match != null) {
            final totCbm = match.totalCbm > 0
                ? match.totalCbm
                : (match.lengthCm * match.widthCm * match.heightCm * match.qtyPkg) / 1000000.0;
            final cbmUnit = it.quantity > 0 ? (totCbm / it.quantity) : 0.0;
            final gw = match.totalGrossWeightKg > 0 ? match.totalGrossWeightKg : (match.grossWeightUnitKg * match.qtyPkg);
            final nw = match.totalNetWeightKg > 0 ? match.totalNetWeightKg : gw;
            reconciled.add(it.copyWith(
              grossWeightKg: gw,
              netWeightKg: nw,
              cbmPerUnit: cbmUnit,
              totalCbm: totCbm,
            ));
          } else {
            reconciled.add(it);
          }
        }
        lineItems = reconciled;
      }
    }

    return PoExtractionResult(
      piNumber: piNum,
      poReference: poRef,
      orderDate: orderDate,
      companyId: compId,
      supplierId: suppId,
      incotermId: incoId,
      currencyId: currId,
      countryOfOrigin: countryOfOrigin,
      paymentTerms: paymentTerms,
      items: lineItems,
      packingItems: packingItems,
    );
  }

  /// Reconciles incoming extracted line items into existing items without collapsing
  /// distinct/duplicate rows that share an itemCode across orders or specs.
  static List<POLineItemModel> reconcileLineItems({
    required List<POLineItemModel> existing,
    required List<POLineItemModel> extracted,
    required bool isFullInvoice,
  }) {
    if (isFullInvoice) {
      return extracted;
    }

    final existingCounts = <String, int>{};
    for (final ex in existing) {
      final code = ex.itemCode?.trim().toUpperCase();
      if (code != null && code.isNotEmpty && !code.startsWith('ITEM-')) {
        existingCounts[code] = (existingCounts[code] ?? 0) + 1;
      }
    }
    final extractedCounts = <String, int>{};
    for (final inc in extracted) {
      final code = inc.itemCode?.trim().toUpperCase();
      if (code != null && code.isNotEmpty && !code.startsWith('ITEM-')) {
        extractedCounts[code] = (extractedCounts[code] ?? 0) + 1;
      }
    }

    final List<POLineItemModel> merged = [];
    final Set<int> consumedExtractedIdx = {};

    for (final ex in existing) {
      final code = ex.itemCode?.trim().toUpperCase();
      if (code != null &&
          code.isNotEmpty &&
          !code.startsWith('ITEM-') &&
          existingCounts[code] == 1 &&
          extractedCounts[code] == 1) {
        final matchIdx = extracted.indexWhere((it) => it.itemCode?.trim().toUpperCase() == code);
        if (matchIdx != -1) {
          final incoming = extracted[matchIdx];
          consumedExtractedIdx.add(matchIdx);
          merged.add(ex.copyWith(
            grossWeightKg: incoming.grossWeightKg > 0 ? incoming.grossWeightKg : ex.grossWeightKg,
            netWeightKg: incoming.netWeightKg > 0 ? incoming.netWeightKg : ex.netWeightKg,
            cbmPerUnit: incoming.cbmPerUnit > 0 ? incoming.cbmPerUnit : ex.cbmPerUnit,
            totalCbm: incoming.totalCbm > 0 ? incoming.totalCbm : ex.totalCbm,
          ));
          continue;
        }
      }
      merged.add(ex);
    }

    for (var i = 0; i < extracted.length; i++) {
      if (!consumedExtractedIdx.contains(i)) {
        merged.add(extracted[i]);
      }
    }

    return merged;
  }

  /// Queries the Experience Guide using Riverpod ref to suggest shipment insights.
  static Future<GuideMatchResultModel?> queryExperienceGuide({
    required WidgetRef ref,
    required int? supplierId,
    required String? countryOfOrigin,
    required int? incotermId,
    required int? importFileId,
    required String? firstHs,
  }) async {
    final suppliers = ref.read(suppliersProvider).valueOrNull ?? [];
    final supplier = supplierId != null ? suppliers.where((s) => s.supplierId == supplierId).firstOrNull : null;
    final incoterms = ref.read(incotermsProvider).valueOrNull ?? [];
    final inco = incotermId != null ? incoterms.where((i) => i.incotermId == incotermId).firstOrNull : null;
    final files = ref.read(importFilesProvider).valueOrNull ?? [];
    final file = importFileId != null ? files.where((f) => f.importFileId == importFileId).firstOrNull : null;

    if (supplier == null && countryOfOrigin == null && firstHs == null && file == null) {
      return null;
    }
    try {
      return await ref.read(experienceGuideProvider.notifier).matchShipment(
        supplier: supplier?.companyName,
        countryOfOrigin: countryOfOrigin,
        incoterm: inco?.incotermCode,
        hsCode: firstHs,
        importFileReference: file?.importFileCode,
      );
    } catch (_) {
      return null;
    }
  }

  /// Resolves exchange rate information for a given currency and order date.
  static PoExchangeRateResolution resolveExchangeRate({
    required int? currencyId,
    required List<CurrencyModel> currencies,
    required DateTime orderDate,
  }) =>
      PoFormRateResolver.resolveExchangeRate(
        currencyId: currencyId,
        currencies: currencies,
        orderDate: orderDate,
      );

  /// Asynchronously resolves exchange rate, querying the backend historical rate if absent locally.
  static Future<PoExchangeRateResolution> resolveExchangeRateAsync({
    required WidgetRef ref,
    required int? currencyId,
    required List<CurrencyModel> currencies,
    required DateTime orderDate,
  }) =>
      PoFormRateResolver.resolveExchangeRateAsync(
        ref: ref,
        currencyId: currencyId,
        currencies: currencies,
        orderDate: orderDate,
      );
}
