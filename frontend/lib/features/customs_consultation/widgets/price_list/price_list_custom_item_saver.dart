import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../providers/customs_consultation_provider.dart';

/// Service helper that handles saving alias mapping and registering new codes in the catalog
class PriceListCustomItemSaver {
  static Future<bool> saveAlias({
    required BuildContext context,
    required WidgetRef ref,
    required String? code,
    required String alias,
    required double price,
    required String currency,
    required String notes,
    required void Function(Map<String, dynamic> itemData) onItemSaved,
  }) async {
    final l = context.l10n;
    if (code == null || alias.isEmpty) return false;

    final catalogItems = ref.read(expenseCatalogProvider).valueOrNull ?? [];
    try {
      await ref.read(expenseCatalogProvider.notifier).addPattern(code, alias);
      final matchedCatItem = catalogItems.where((it) => it.code == code).firstOrNull ??
          (catalogItems.isNotEmpty ? catalogItems.first : null);

      onItemSaved({
        'code': code,
        'expense_name': alias,
        'canonical_name_ar': matchedCatItem?.canonicalNameAr ?? alias,
        'category': matchedCatItem?.category ?? 'Other Fees',
        'unit_type': matchedCatItem?.unitType ?? 'fixed',
        'standard_price': price,
        'currency': currency,
        'notes': notes,
        'is_uncoded': false,
        'is_active': true,
      });

      if (context.mounted) {
        Navigator.pop(context);
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            l.itemCodedSuccessfullyToast(alias, code),
            severity: AppSeverity.success,
            duration: const Duration(seconds: 3),
          ),
        );
      }
      return true;
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
        );
      }
      return false;
    }
  }

  static Future<bool> registerNewCode({
    required BuildContext context,
    required WidgetRef ref,
    required String selectedReferenceCode,
    required String customCodeText,
    required String nameAr,
    required String nameEn,
    required String newCategory,
    required String newUnit,
    required double price,
    required String currency,
    required String notes,
    required void Function(Map<String, dynamic> itemData) onItemSaved,
  }) async {
    final l = context.l10n;
    final finalCode = selectedReferenceCode == 'CUSTOM'
        ? customCodeText.trim().toUpperCase()
        : selectedReferenceCode.trim().toUpperCase();

    if (finalCode.isEmpty) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, l.selectReferenceCodeRequired, severity: AppSeverity.danger),
        );
      }
      return false;
    }

    final catalogItems = ref.read(expenseCatalogProvider).valueOrNull ?? [];
    final isAlreadyInCatalog = catalogItems.any((ci) => ci.code.toUpperCase() == finalCode);

    try {
      if (isAlreadyInCatalog) {
        if (nameAr.isNotEmpty) {
          await ref.read(expenseCatalogProvider.notifier).addPattern(finalCode, nameAr);
        }
      } else {
        await ref.read(expenseCatalogProvider.notifier).createItem({
          'code': finalCode,
          'canonical_name_ar': nameAr,
          if (nameEn.isNotEmpty) 'canonical_name_en': nameEn,
          'category': newCategory,
          'unit_type': newUnit,
          'allow_composite': false,
          'recognition_patterns': [nameAr],
        });
      }

      onItemSaved({
        'code': finalCode,
        'expense_name': nameAr,
        'canonical_name_ar': nameAr,
        'category': newCategory,
        'unit_type': newUnit,
        'standard_price': price,
        'currency': currency,
        'notes': notes,
        'is_uncoded': false,
        'is_active': true,
      });

      if (context.mounted) {
        Navigator.pop(context);
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            l.itemRegisteredInCatalogToast(finalCode),
            severity: AppSeverity.success,
            duration: const Duration(seconds: 3),
          ),
        );
      }
      return true;
    } catch (e) {
      String errStr = e.toString();
      if (e is DioException) {
        final d = e.response?.data;
        if (d is Map && d.containsKey('detail')) {
          errStr = d['detail'].toString();
        }
      }
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, errStr, severity: AppSeverity.danger),
        );
      }
      return false;
    }
  }
}
