import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/cargo_insurance_model.dart';
import '../providers/cargo_insurance_provider.dart';
import 'insurance_policy_card.dart';

class CargoInsuranceScreenActions {
  CargoInsuranceScreenActions._();

  static void showPolicyCardPreview(
    BuildContext context,
    CargoInsuranceModel cert,
    ValueChanged<CargoInsuranceModel> onView,
  ) {
    showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
        backgroundColor: AppTheme.surfaceOf(ctx),
        insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 32),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: InsurancePolicyCard(
            policy: cert,
            onViewDetails: () {
              Navigator.of(ctx).pop();
              onView(cert);
            },
            onPrint: () {
              Navigator.of(ctx).pop();
              onView(cert);
            },
          ),
        ),
      ),
    );
  }

  static Future<void> confirmIssueCertificate(
    BuildContext context,
    WidgetRef ref,
    CargoInsuranceModel cert,
  ) async {
    final l = context.l10n;
    final confirm = await AppConfirmDialog.show(
      context,
      title: l.insuranceConfirmIssueTitle,
      message: l.insuranceConfirmIssueMsg(cert.certificateCode),
      confirmLabel: l.insuranceConfirmIssueBtn,
      cancelLabel: l.cancel,
      confirmVariant: AppButtonVariant.success,
      icon: Icons.verified_rounded,
    );
    if (!confirm) return;
    try {
      await ref.read(cargoInsuranceProvider.notifier).issueCertificate(cert.certificateId);
      ref.invalidate(importFilesProvider);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, l.insuranceIssueSuccessMsg, severity: AppSeverity.success),
        );
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  static Future<void> confirmDeleteCertificate(
    BuildContext context,
    WidgetRef ref,
    CargoInsuranceModel cert,
  ) async {
    final l = context.l10n;
    final confirm = await AppConfirmDialog.show(
      context,
      title: l.insuranceConfirmDeleteTitle,
      message: l.insuranceConfirmDeleteMsg,
      confirmLabel: l.insuranceDeleteBtn,
      cancelLabel: l.cancel,
      confirmVariant: AppButtonVariant.danger,
      icon: Icons.delete_outline_rounded,
    );
    if (!confirm) return;
    try {
      await ref.read(cargoInsuranceProvider.notifier).deleteCertificate(cert.certificateId);
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(l, e), severity: AppSeverity.danger),
        );
      }
    }
  }
}
