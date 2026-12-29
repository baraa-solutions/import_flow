import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/localization/api_error_text.dart';
import '../../../../core/localization/app_localizations.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/utils/app_format.dart';
import '../../../../core/widgets/searchable_dropdown_field.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../../currencies/providers/currencies_provider.dart';
import '../models/supplier_credit_model.dart';
import '../providers/supplier_ledger_provider.dart';

class SupplierCreditTab extends ConsumerStatefulWidget {
  final int supplierId;

  const SupplierCreditTab({super.key, required this.supplierId});

  @override
  ConsumerState<SupplierCreditTab> createState() => _SupplierCreditTabState();
}

class _SupplierCreditTabState extends ConsumerState<SupplierCreditTab> {
  final _formKey = GlobalKey<FormState>();
  final _limitCtrl = TextEditingController();
  String? _currency;
  String _policy = 'BLOCK';
  bool _initialized = false;
  bool _saving = false;

  @override
  void dispose() {
    _limitCtrl.dispose();
    super.dispose();
  }

  void _initFrom(SupplierCreditStatus status) {
    if (_initialized) return;
    _initialized = true;
    final c = status.credit;
    _limitCtrl.text = c.hasLimit ? c.limitAmount.toStringAsFixed(2) : '0';
    _currency = c.currency.isNotEmpty
        ? c.currency
        : (status.balances.isNotEmpty ? status.balances.first.currency : 'USD');
    _policy = c.policy.isNotEmpty ? c.policy : 'BLOCK';
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _saving = true);
    try {
      await ref.read(supplierLedgerActionsProvider).updateCreditLimit(
            widget.supplierId,
            creditLimit: double.parse(_limitCtrl.text.trim()),
            currency: _currency,
            policy: _policy,
          );
      _initialized = false;
      messenger.showSnackBar(SnackBar(content: Text(l10n.supplierCreditSaved), backgroundColor: AppTheme.emerald));
    } catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(ApiErrorText.of(l10n, e)), backgroundColor: AppTheme.crimson));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final canManage =
        ref.watch(currentPermissionsProvider).valueOrNull?.can('trade_finance.manage') ?? false;
    final currencies = ref.watch(currenciesProvider).valueOrNull ?? const [];
    return ref.watch(supplierCreditStatusProvider(widget.supplierId)).when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.error_outline, color: AppTheme.crimson, size: 40),
                const SizedBox(height: 8),
                Text(ApiErrorText.of(l10n, e), style: const TextStyle(color: AppTheme.crimson)),
                const SizedBox(height: 8),
                ElevatedButton(
                  onPressed: () => ref.invalidate(supplierCreditStatusProvider(widget.supplierId)),
                  child: Text(l10n.retryConnectionBtn),
                ),
              ],
            ),
          ),
          data: (status) {
            _initFrom(status);
            final c = status.credit;
            final ratio = c.utilizationRatio;
            final barColor = c.exceeded || (ratio ?? 0) >= 1
                ? AppTheme.crimson
                : ((ratio ?? 0) >= 0.8 ? AppTheme.orange : AppTheme.emerald);
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                if (!c.hasLimit)
                  Text(l10n.supplierCreditNoLimit, style: const TextStyle(fontWeight: FontWeight.bold))
                else ...[
                  Text(
                    '${l10n.supplierCreditUtilization}: ${AppFormat.money(c.utilizationAmount, currency: c.currency)} / '
                    '${AppFormat.money(c.limitAmount, currency: c.currency)} (${AppFormat.percent(c.utilizationPct)})',
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 8),
                  LinearProgressIndicator(
                    value: ratio,
                    minHeight: 10,
                    color: barColor,
                    backgroundColor: AppTheme.cloudWhite,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${l10n.supplierCreditAvailable}: ${AppFormat.money(c.availableAmount, currency: c.currency)}',
                    style: TextStyle(color: barColor),
                  ),
                  if (c.openPoAmount > 0)
                    Text('${l10n.supplierCreditOpenPos}: ${AppFormat.money(c.openPoAmount, currency: c.currency)}'),
                ],
                const Divider(height: 32),
                Form(
                  key: _formKey,
                  child: Wrap(
                    spacing: 16,
                    runSpacing: 12,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      SizedBox(
                        width: 220,
                        child: TextFormField(
                          controller: _limitCtrl,
                          readOnly: !canManage,
                          decoration: InputDecoration(labelText: '${l10n.supplierCreditLimitLabel} *', isDense: true),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                          validator: (v) {
                            final parsed = double.tryParse((v ?? '').trim());
                            return parsed == null || parsed < 0 ? l10n.supplierCreditLimitInvalid : null;
                          },
                        ),
                      ),
                      SizedBox(
                        width: 220,
                        child: SearchableDropdownField<String>(
                          value: _currency,
                          enabled: canManage,
                          labelText: l10n.supplierCreditLimitCurrency,
                          items: currencies
                              .map((cur) => SearchableDropdownItem(value: cur.currencyCode, label: cur.currencyCode))
                              .toList(),
                          onChanged: canManage ? (v) => setState(() => _currency = v) : null,
                        ),
                      ),
                      SizedBox(
                        width: 420,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(l10n.supplierCreditPolicyLabel),
                            const SizedBox(height: 6),
                            SegmentedButton<String>(
                              segments: [
                                ButtonSegment(value: 'BLOCK', label: Text(l10n.supplierCreditPolicyBlock)),
                                ButtonSegment(value: 'WARN', label: Text(l10n.supplierCreditPolicyWarn)),
                              ],
                              selected: {_policy},
                              onSelectionChanged: canManage ? (s) => setState(() => _policy = s.first) : null,
                            ),
                          ],
                        ),
                      ),
                      if (canManage)
                        ElevatedButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: _saving
                              ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                              : const Icon(Icons.save_outlined),
                          label: Text(l10n.supplierCreditSave),
                        ),
                    ],
                  ),
                ),
                const Divider(height: 32),
                Text(l10n.supplierCreditOverridesTitle, style: const TextStyle(fontWeight: FontWeight.bold)),
                if (status.overrides.isEmpty) Text(l10n.supplierCreditNoOverrides),
                for (final o in status.overrides)
                  ListTile(
                    dense: true,
                    leading: const Icon(Icons.admin_panel_settings_outlined, color: AppTheme.orange),
                    title: Text('${o.reference ?? o.context} • ${AppFormat.money(o.requestedAmount, currency: o.currency)}'),
                    subtitle: Text('${o.reason} — ${o.createdBy} • ${AppFormat.dateTime(o.createdAt)}'),
                    trailing: Text(
                      '${AppFormat.money(o.projectedAmount, currency: o.currency)} / ${AppFormat.money(o.limitAmount, currency: o.currency)}',
                    ),
                  ),
              ],
            );
          },
        );
  }
}
