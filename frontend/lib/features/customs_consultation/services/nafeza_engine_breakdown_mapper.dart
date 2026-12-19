import '../models/customs_consultation_model.dart';
import 'customs_export_service.dart';

/// Pure mapper converting backend customs engine breakdown JSON into UI/export models.
/// Never invents 45/45/10 ratios or static placeholder fees.
class NafezaEngineBreakdownMapper {
  static double? parseDouble(dynamic val) {
    if (val == null) return null;
    if (val is num) return val.toDouble();
    if (val is String) {
      final trimmed = val.trim();
      if (trimmed.isEmpty) return null;
      return double.tryParse(trimmed);
    }
    return null;
  }

  /// Reconstructs [NafezaFeeBreakdownResult] strictly from engine `duty_breakdown_json`.
  /// Returns `null` when [breakdown] is null or empty (legacy records with only a grand total).
  static NafezaFeeBreakdownResult? buildNafezaFromEngineBreakdown(
    Map<String, dynamic>? breakdown,
  ) {
    if (breakdown == null || breakdown.isEmpty) return null;

    final feeCodesRaw = breakdown['fee_codes_breakdown'];
    final groups = <NafezaFeeGroup>[];

    if (feeCodesRaw is Map) {
      final feeCodes = Map<String, dynamic>.from(feeCodesRaw);
      final groupItemsRaw = feeCodes['group_items'];
      final itemizedRaw = feeCodes['itemized_fees'];
      final byGroupRaw = feeCodes['by_group'] is Map
          ? Map<String, dynamic>.from(feeCodes['by_group'] as Map)
          : const <String, dynamic>{};

      if (groupItemsRaw is Map && groupItemsRaw.isNotEmpty) {
        groupItemsRaw.forEach((groupNameObj, itemsObj) {
          final groupName = groupNameObj.toString();
          if (itemsObj is List) {
            final items = <NafezaFeeItem>[];
            for (final rawItem in itemsObj) {
              if (rawItem is Map) {
                final m = Map<String, dynamic>.from(rawItem);
                items.add(
                  NafezaFeeItem(
                    code: m['code']?.toString() ?? '',
                    nameAr: m['name_ar']?.toString() ?? '',
                    calculationType: m['calculation_type']?.toString() ?? 'flat',
                    calculatedAmount: parseDouble(m['calculated_amount']) ?? 0.0,
                  ),
                );
              }
            }
            if (items.isNotEmpty) {
              final sumItems = items.fold<double>(0.0, (s, i) => s + i.calculatedAmount);
              final groupTotal = parseDouble(byGroupRaw[groupName]) ?? sumItems;
              groups.add(
                NafezaFeeGroup(
                  groupName: groupName,
                  totalAmount: groupTotal,
                  items: items,
                ),
              );
            }
          }
        });
      } else if (itemizedRaw is List && itemizedRaw.isNotEmpty) {
        final grouped = <String, List<NafezaFeeItem>>{};
        for (final rawItem in itemizedRaw) {
          if (rawItem is Map) {
            final m = Map<String, dynamic>.from(rawItem);
            final gName = m['collection_group']?.toString() ?? 'أخرى';
            grouped.putIfAbsent(gName, () => []).add(
                  NafezaFeeItem(
                    code: m['code']?.toString() ?? '',
                    nameAr: m['name_ar']?.toString() ?? '',
                    calculationType: m['calculation_type']?.toString() ?? 'flat',
                    calculatedAmount: parseDouble(m['calculated_amount']) ?? 0.0,
                  ),
                );
          }
        }
        grouped.forEach((groupName, items) {
          final sumItems = items.fold<double>(0.0, (s, i) => s + i.calculatedAmount);
          final groupTotal = parseDouble(byGroupRaw[groupName]) ?? sumItems;
          groups.add(
            NafezaFeeGroup(
              groupName: groupName,
              totalAmount: groupTotal,
              items: items,
            ),
          );
        });
      }

      if (groups.isNotEmpty) {
        final sumGroups = groups.fold<double>(0.0, (s, g) => s + g.totalAmount);
        final grandTotal = parseDouble(feeCodes['grand_total']) ??
            parseDouble(breakdown['grand_total_payable_egp']) ??
            sumGroups;
        return NafezaFeeBreakdownResult(grandTotal: grandTotal, groups: groups);
      }
    }

    // Fallback inside an existing engine payload when fee_codes_breakdown is absent:
    // Use ONLY the actual engine component totals stored in the payload (no 45/45/10, no hardcoded fees).
    final duty = parseDouble(breakdown['total_duty_egp']) ?? 0.0;
    final vat = parseDouble(breakdown['total_vat_egp']) ?? 0.0;
    final svc = parseDouble(breakdown['total_customs_service_fee_egp']) ?? 0.0;
    final sched = parseDouble(breakdown['total_schedule_tax_egp']) ?? 0.0;
    final dev = parseDouble(breakdown['total_development_fee_egp']) ?? 0.0;
    final impFee = parseDouble(breakdown['total_import_fee_egp']) ?? 0.0;
    final insp = parseDouble(breakdown['total_inspection_fees_egp']) ?? 0.0;
    final remedy = parseDouble(breakdown['total_trade_remedy_duty_egp']) ?? 0.0;
    final extra = parseDouble(breakdown['additional_fees_egp']) ?? 0.0;

    if (duty > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'ضريبة جمارك',
        totalAmount: duty,
        items: [NafezaFeeItem(code: '1', nameAr: 'ضريبة الوارد', calculationType: 'reference', calculatedAmount: duty)],
      ));
    }
    if (svc > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'أ.ت.ص',
        totalAmount: svc,
        items: [NafezaFeeItem(code: '37', nameAr: 'ضريبة أ.ت.ص', calculationType: 'reference', calculatedAmount: svc)],
      ));
    }
    if (vat > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'ض.مبيعات',
        totalAmount: vat,
        items: [NafezaFeeItem(code: '32', nameAr: 'ضريبة قيمة مضافة', calculationType: 'reference', calculatedAmount: vat)],
      ));
    }
    if (sched > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'ضريبة الجدول',
        totalAmount: sched,
        items: [NafezaFeeItem(code: 'SCH', nameAr: 'ضريبة الجدول', calculationType: 'reference', calculatedAmount: sched)],
      ));
    }
    if (dev > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'رسم تنمية',
        totalAmount: dev,
        items: [NafezaFeeItem(code: 'DEV', nameAr: 'رسم تنمية الموارد', calculationType: 'reference', calculatedAmount: dev)],
      ));
    }
    if (impFee > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'رسوم استيراد',
        totalAmount: impFee,
        items: [NafezaFeeItem(code: 'IMP', nameAr: 'رسوم استيراد', calculationType: 'reference', calculatedAmount: impFee)],
      ));
    }
    if (remedy > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'رسوم الإغراق والتدابير',
        totalAmount: remedy,
        items: [NafezaFeeItem(code: 'TR', nameAr: 'رسم إغراق / تدابير وقائية', calculationType: 'reference', calculatedAmount: remedy)],
      ));
    }
    if (insp > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'فحص ومصروفات إضافية',
        totalAmount: insp,
        items: [NafezaFeeItem(code: 'INSP', nameAr: 'رسوم فحص', calculationType: 'flat', calculatedAmount: insp)],
      ));
    }
    if (extra > 0) {
      groups.add(NafezaFeeGroup(
        groupName: 'رسوم النافذة الموحدة وإدارية',
        totalAmount: extra,
        items: [NafezaFeeItem(code: 'ADD', nameAr: 'رسوم إضافية من المحرك', calculationType: 'flat', calculatedAmount: extra)],
      ));
    }

    if (groups.isEmpty) return null;
    final sumGroups = groups.fold<double>(0.0, (s, g) => s + g.totalAmount);
    final grandTotal = parseDouble(breakdown['grand_total_payable_egp']) ?? sumGroups;
    return NafezaFeeBreakdownResult(grandTotal: grandTotal, groups: groups);
  }

  /// Reconstructs [CustomsItemCalcRow] items from stored engine `duty_breakdown_json`.
  static List<CustomsItemCalcRow> buildCalcRowsFromEngineBreakdown(
    Map<String, dynamic>? breakdown,
  ) {
    if (breakdown == null || breakdown.isEmpty) return const [];
    final rawLines = breakdown['lines'];
    if (rawLines is! List || rawLines.isEmpty) return const [];

    final fxRate = parseDouble(breakdown['exchange_rate']) ?? 1.0;
    final rows = <CustomsItemCalcRow>[];
    for (final raw in rawLines) {
      if (raw is! Map) continue;
      final b = Map<String, dynamic>.from(raw);
      final valueFc = parseDouble(b['value_fc']) ?? 0.0;
      final fobEgp = valueFc * fxRate;
      final cifEgp = parseDouble(b['cif_value_egp']) ?? fobEgp;
      final dutyAmt = parseDouble(b['duty_egp']) ?? 0.0;
      final vatAmt = parseDouble(b['vat_egp']) ?? 0.0;
      final schedAmt = parseDouble(b['schedule_tax_egp']) ?? 0.0;
      final devAmt = parseDouble(b['development_fee_egp']) ?? 0.0;
      final svcAmt = parseDouble(b['customs_service_fee_egp']) ?? 0.0;
      final impAmt = parseDouble(b['import_fee_egp']) ?? 0.0;
      final remedyAmt = parseDouble(b['trade_remedy_duty_egp']) ?? 0.0;
      final inspAmt = parseDouble(b['inspection_fee_egp']) ?? 0.0;
      final totalLine = dutyAmt + vatAmt + schedAmt + devAmt + svcAmt + impAmt + remedyAmt + inspAmt;

      rows.add(
        CustomsItemCalcRow(
          hsCode: b['hs_code']?.toString() ?? '',
          description: b['hs_description']?.toString() ?? '',
          qty: parseDouble(b['qty']) ?? 1.0,
          unit: 'Unit',
          foreignPrice: valueFc,
          fobEgp: fobEgp,
          freightEgp: parseDouble(b['allocated_insurance_freight_egp']) ?? 0.0,
          insuranceEgp: 0.0,
          cifEgp: cifEgp,
          dutyRate: parseDouble(b['customs_duty_rate']) ?? 0.0,
          baseDutyRate: parseDouble(b['customs_duty_rate']) ?? 0.0,
          dutyAmountEgp: dutyAmt,
          vatRate: parseDouble(b['vat_rate']) ?? 0.0,
          vatBaseEgp: parseDouble(b['vat_base_egp']) ?? (cifEgp + dutyAmt + remedyAmt),
          vatAmountEgp: vatAmt,
          scheduleTaxRate: parseDouble(b['schedule_tax_rate']) ?? 0.0,
          scheduleTaxAmountEgp: schedAmt,
          developmentFeeRate: parseDouble(b['development_fee_rate']) ?? 0.0,
          developmentFeeAmountEgp: devAmt,
          customsServiceFeeRate: parseDouble(b['customs_service_fee_rate']) ?? 0.0,
          customsServiceFeeAmountEgp: svcAmt,
          totalTaxesAndDutiesEgp: totalLine,
          requiresCoo: b['requires_coo'] == true,
          requiresInspection: b['requires_inspection'] == true,
          requiresAcid: b['requires_acid'] == true,
          regulatoryAuthority: b['regulatory_authority']?.toString(),
          priorApprovalNote: b['conditions_note']?.toString(),
          countryOfOrigin: b['origin_country']?.toString(),
          appliedAgreementName: b['preferential_agreement_applied']?.toString(),
          hasExemption: b['is_exemption_applied'] == true,
          exemptionConditionsNote: b['conditions_note']?.toString(),
          requiredDocument: b['exemption_applied_details']?.toString(),
          isTariffMissing: false,
          status: 'CALCULATED',
        ),
      );
    }
    return rows;
  }
}
