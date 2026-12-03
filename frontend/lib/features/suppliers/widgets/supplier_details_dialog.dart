import 'package:flutter/material.dart';
import '../../../core/theme/app_theme.dart';
import '../models/supplier_model.dart';
import 'details_dialog/supplier_details_action_toolbar.dart';
import 'details_dialog/supplier_details_banking_section.dart';
import 'details_dialog/supplier_details_compliance_section.dart';
import 'details_dialog/supplier_details_contact_certs_section.dart';
import 'details_dialog/supplier_details_header.dart';

class SupplierDetailsDialog extends StatelessWidget {
  final SupplierModel supplier;
  final VoidCallback? onEdit;

  const SupplierDetailsDialog({
    super.key,
    required this.supplier,
    this.onEdit,
  });

  static Future<void> show(
    BuildContext context,
    SupplierModel supplier, {
    VoidCallback? onEdit,
  }) {
    return showDialog(
      context: context,
      barrierDismissible: true,
      builder: (ctx) => SupplierDetailsDialog(supplier: supplier, onEdit: onEdit),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
      backgroundColor: AppTheme.transparent,
      child: SelectionArea(
        child: Container(
          width: 760,
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.85),
          decoration: BoxDecoration(
            color: AppTheme.white,
            borderRadius: BorderRadius.circular(16),
            boxShadow: [
              BoxShadow(
                color: AppTheme.black.withValues(alpha: 0.15),
                blurRadius: 20,
                offset: const Offset(0, 8),
              ),
            ],
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Top Header Banner
              SupplierDetailsHeader(supplier: supplier),

              // Scrollable Body
              Flexible(
                child: SingleChildScrollView(
                  padding: const EdgeInsetsDirectional.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SupplierDetailsComplianceSection(supplier: supplier),
                      const SizedBox(height: 18),
                      SupplierDetailsBankingSection(supplier: supplier),
                      const SizedBox(height: 18),
                      SupplierDetailsContactCertsSection(supplier: supplier),
                    ],
                  ),
                ),
              ),

              // Action Toolbar
              SupplierDetailsActionToolbar(supplier: supplier, onEdit: onEdit),
            ],
          ),
        ),
      ),
    );
  }
}
