import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/widgets.dart';
import '../models/supplier_refund_model.dart';
import '../providers/supplier_refunds_provider.dart';

/// Reusable follow-up panel for Supplier Refunds (W1.1 / G-09): DUE -> REQUESTED -> RECEIVED -> CLOSED.
class SupplierRefundsPanel extends ConsumerWidget {
  final int? importFileId;
  final VoidCallback? onChanged;

  const SupplierRefundsPanel({
    super.key,
    this.importFileId,
    this.onChanged,
  });

  static Future<void> showDialogForAll(BuildContext context) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    return showDialog<void>(
      context: context,
      builder: (ctx) => SelectionArea(
        child: Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 24),
          child: SizedBox(
            width: 960,
            height: 620,
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
                  child: Row(
                    children: [
                      const Icon(Icons.currency_exchange_rounded, color: AppTheme.cobalt),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          isAr
                              ? 'متابعة مرتجعات الموردين (فائض السويفت)'
                              : 'Supplier Refunds Follow-up (SWIFT Overpayments)',
                          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                      ),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.of(ctx).pop(),
                      ),
                    ],
                  ),
                ),
                const Divider(height: 1),
                const Expanded(
                  child: SingleChildScrollView(
                    padding: EdgeInsets.all(20),
                    child: SupplierRefundsPanel(),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _handleRequest(BuildContext context, WidgetRef ref, SupplierRefundModel item) async {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final notesCtrl = TextEditingController();
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(isAr ? 'طلب مرتجع المورد ${item.refundCode}' : 'Request Refund ${item.refundCode}'),
        content: TextField(
          controller: notesCtrl,
          decoration: InputDecoration(
            labelText: isAr ? 'ملاحظات المطالبة (اختياري)' : 'Request Notes (optional)',
            border: const OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(isAr ? 'إلغاء' : 'Cancel')),
          ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: Text(isAr ? 'تأكيد الطلب' : 'Confirm Request')),
        ],
      ),
    );
    final notes = notesCtrl.text.trim();
    notesCtrl.dispose();
    if (confirm != true || !context.mounted) return;
    try {
      await ref.read(supplierRefundsProvider.notifier).requestRefund(item.refundId, notes: notes.isEmpty ? null : notes);
      onChanged?.call();
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  Future<void> _handleReceive(BuildContext context, WidgetRef ref, SupplierRefundModel item) async {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final amountCtrl = TextEditingController(text: item.amount.toStringAsFixed(2));
    final notesCtrl = TextEditingController();
    bool closeRefund = true;

    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setState) => AlertDialog(
          title: Text(isAr ? 'تسجيل استلام مرتجع ${item.refundCode}' : 'Receive Refund ${item.refundCode}'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: amountCtrl,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    labelText: isAr ? 'المبلغ المستلم (${item.currency})' : 'Received Amount (${item.currency})',
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: notesCtrl,
                  decoration: InputDecoration(
                    labelText: isAr ? 'ملاحظات التحصيل البنكي' : 'Bank Receipt Notes',
                    border: const OutlineInputBorder(),
                  ),
                ),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: closeRefund,
                  onChanged: (v) => setState(() => closeRefund = v ?? true),
                  title: Text(isAr ? 'إغلاق المرتجع بعد الاستلام' : 'Close refund upon receipt'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(isAr ? 'إلغاء' : 'Cancel')),
            ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: Text(isAr ? 'تسجيل الاستلام' : 'Record Receipt')),
          ],
        ),
      ),
    );
    final parsedAmt = double.tryParse(amountCtrl.text.trim()) ?? item.amount;
    final notes = notesCtrl.text.trim();
    amountCtrl.dispose();
    notesCtrl.dispose();
    if (confirm != true || !context.mounted) return;
    try {
      await ref.read(supplierRefundsProvider.notifier).receiveRefund(
            item.refundId,
            receivedAmount: parsedAmt,
            closeRefund: closeRefund,
            notes: notes.isEmpty ? null : notes,
          );
      onChanged?.call();
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  Future<void> _handleClose(BuildContext context, WidgetRef ref, SupplierRefundModel item) async {
    try {
      await ref.read(supplierRefundsProvider.notifier).closeRefund(item.refundId);
      onChanged?.call();
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(context, ApiErrorText.of(context.l10n, e), severity: AppSeverity.danger),
        );
      }
    }
  }

  Color _statusColor(String status) {
    switch (status) {
      case 'CLOSED':
        return AppTheme.emerald;
      case 'RECEIVED':
        return AppTheme.cobalt;
      case 'REQUESTED':
        return AppTheme.orange;
      default:
        return AppTheme.crimson;
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isAr = Localizations.localeOf(context).languageCode == 'ar';
    final state = ref.watch(supplierRefundsProvider);

    return state.when(
      loading: () => const Padding(
        padding: EdgeInsets.all(16),
        child: Center(child: CircularProgressIndicator()),
      ),
      error: (err, _) => Text('${isAr ? "تعذر تحميل مرتجعات الموردين:" : "Failed to load supplier refunds:"} $err'),
      data: (allItems) {
        final items = importFileId == null
            ? allItems
            : allItems.where((i) => i.importFileId == importFileId).toList();

        if (items.isEmpty) {
          return Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppTheme.surfaceAltOf(context),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: AppTheme.borderOf(context)),
            ),
            child: Text(
              isAr ? 'لا توجد مرتجعات موردين مسجلة.' : 'No supplier refunds recorded.',
              style: TextStyle(fontSize: 12.5, color: AppTheme.textSecondaryOf(context)),
            ),
          );
        }

        return Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: AppTheme.surfaceAltOf(context),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppTheme.borderOf(context)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(Icons.currency_exchange_rounded, size: 18, color: AppTheme.cobalt),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      isAr ? 'مرتجعات الموردين المستحقة (فائض السويفت)' : 'Supplier Refund Receivables (SWIFT Surplus)',
                      style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold),
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.refresh, size: 18),
                    onPressed: () => ref.read(supplierRefundsProvider.notifier).fetchRefunds(),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              ...items.map((item) {
                final color = _statusColor(item.status);
                return Container(
                  margin: const EdgeInsets.only(bottom: 8),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Theme.of(context).cardColor,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: color.withValues(alpha: 0.35)),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Wrap(
                              spacing: 8,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                Text(item.refundCode, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5)),
                                if (item.importFileCode != null)
                                  Text(item.importFileCode!, style: const TextStyle(fontSize: 11.5, color: AppTheme.cobalt)),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: color.withValues(alpha: 0.12),
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                  child: Text(item.status, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: color)),
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            Text(
                              isAr
                                  ? 'المبلغ: ${item.amount.toStringAsFixed(2)} ${item.currency} | سويفت: ${item.swiftReferenceNo} | البنك: ${item.bankName ?? "-"} | الاستحقاق: ${item.dueDate ?? "-"}'
                                  : 'Amount: ${item.amount.toStringAsFixed(2)} ${item.currency} | SWIFT: ${item.swiftReferenceNo} | Bank: ${item.bankName ?? "-"} | Due: ${item.dueDate ?? "-"}',
                              style: const TextStyle(fontSize: 11.5),
                            ),
                            if (item.receivedAmount != null)
                              Text(
                                isAr
                                    ? 'المستلم: ${item.receivedAmount!.toStringAsFixed(2)} ${item.currency} بتاريخ ${item.receivedDate ?? "-"}'
                                    : 'Received: ${item.receivedAmount!.toStringAsFixed(2)} ${item.currency} on ${item.receivedDate ?? "-"}',
                                style: const TextStyle(fontSize: 11, color: AppTheme.emerald, fontWeight: FontWeight.w600),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      Wrap(
                        spacing: 6,
                        children: [
                          if (item.status == 'DUE')
                            AppButton(
                              label: isAr ? 'طلب المرتجع' : 'Request',
                              variant: AppButtonVariant.warning,
                              size: AppButtonSize.small,
                              onPressed: () => _handleRequest(context, ref, item),
                            ),
                          if (item.status == 'DUE' || item.status == 'REQUESTED')
                            AppButton(
                              label: isAr ? 'استلام' : 'Receive',
                              variant: AppButtonVariant.success,
                              size: AppButtonSize.small,
                              onPressed: () => _handleReceive(context, ref, item),
                            ),
                          if (item.status == 'RECEIVED')
                            AppButton(
                              label: isAr ? 'إغلاق' : 'Close',
                              variant: AppButtonVariant.primary,
                              size: AppButtonSize.small,
                              onPressed: () => _handleClose(context, ref, item),
                            ),
                        ],
                      ),
                    ],
                  ),
                );
              }),
            ],
          ),
        );
      },
    );
  }
}
