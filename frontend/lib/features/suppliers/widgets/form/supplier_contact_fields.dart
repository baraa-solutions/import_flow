import 'package:flutter/material.dart';

import '../../../../core/localization/app_localizations.dart';
import '../../../../core/widgets/widgets.dart';
import 'supplier_form_controllers.dart';

/// Communication, digital contacts, brands, and notes fields for SupplierFormDialog
class SupplierContactFields extends StatelessWidget {
  final SupplierFormControllers controllers;

  const SupplierContactFields({super.key, required this.controllers});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: CustomTextField(
                controller: controllers.emailCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.emailCtrl),
                label: l10n.supplierEmailLabel,
                icon: Icons.email,
                hint: l10n.supplierEmailHint,
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: CustomTextField(
                controller: controllers.secondaryEmailCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.secondaryEmailCtrl),
                label: l10n.supplierSecondaryEmailLabel,
                icon: Icons.mark_email_read_outlined,
                hint: l10n.supplierSecondaryEmailHint,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        Row(
          children: [
            Expanded(
              child: CustomTextField(
                controller: controllers.phoneCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.phoneCtrl),
                label: l10n.supplierPhoneLabel,
                icon: Icons.phone,
                hint: l10n.supplierPhoneHint,
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: CustomTextField(
                controller: controllers.mobileCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.mobileCtrl),
                label: l10n.supplierMobileLabel,
                icon: Icons.smartphone,
                hint: l10n.supplierMobileHint,
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: CustomTextField(
                controller: controllers.faxCtrl,
                suffixIcon: controllers.buildCopySuffix(context, controllers.faxCtrl),
                label: l10n.supplierFaxLabel,
                icon: Icons.print,
                hint: l10n.supplierFaxHint,
              ),
            ),
          ],
        ),
        const SizedBox(height: 16),
        CustomTextField(
          controller: controllers.websiteCtrl,
          suffixIcon: controllers.buildCopySuffix(context, controllers.websiteCtrl),
          label: l10n.supplierWebsiteLabel,
          icon: Icons.language,
          hint: l10n.supplierWebsiteHint,
        ),
        const SizedBox(height: 16),
        CustomTextField(
          controller: controllers.brandsCtrl,
          suffixIcon: controllers.buildCopySuffix(context, controllers.brandsCtrl),
          label: l10n.brandsProductLinesLabel,
          icon: Icons.branding_watermark,
          hint: l10n.brandsProductLinesHint,
        ),
        const SizedBox(height: 16),
        CustomTextField(
          controller: controllers.notesCtrl,
          suffixIcon: controllers.buildCopySuffix(context, controllers.notesCtrl),
          label: l10n.supplierNotesLabel,
          icon: Icons.notes,
          hint: l10n.supplierNotesHint,
        ),
      ],
    );
  }
}
