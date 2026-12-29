// Vendor Statement of Account, 30/60/90 Aging & Credit Limit (Trello GzFff0Pc).
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/app_format.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../models/supplier_ledger_model.dart';
import '../providers/supplier_ledger_provider.dart';
import 'supplier_credit_tab.dart';

void showSupplierLedgerDialog(BuildContext context, {required int supplierId, required String supplierName}) {
  showDialog(
    context: context,
    builder: (_) => SupplierLedgerDialog(supplierId: supplierId, supplierName: supplierName),
  );
}

class SupplierLedgerDialog extends ConsumerStatefulWidget {
  final int supplierId;
  final String supplierName;

  const SupplierLedgerDialog({super.key, required this.supplierId, required this.supplierName});

  @override
  ConsumerState<SupplierLedgerDialog> createState() => _SupplierLedgerDialogState();
}

class _SupplierLedgerDialogState extends ConsumerState<SupplierLedgerDialog> {
  @override
  void initState() {
    super.initState();
    // Live load on open: never show a cached statement.
    ref.read(supplierLedgerActionsProvider).invalidateSupplier(widget.supplierId);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final size = MediaQuery.of(context).size;
    return Dialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: SizedBox(
        width: size.width * 0.9 > 1200 ? 1200 : size.width * 0.9,
        height: size.height * 0.85,
        child: DefaultTabController(
          length: 3,
          child: Column(
            children: [
              ListTile(
                leading: const Icon(Icons.account_balance_wallet_outlined, color: AppTheme.cobalt),
                title: Text(l10n.supplierLedgerTitle, style: const TextStyle(fontWeight: FontWeight.bold)),
                subtitle: Text(widget.supplierName),
                trailing: IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.of(context).pop()),
              ),
              TabBar(
                labelColor: AppTheme.cobalt,
                unselectedLabelColor: AppTheme.charcoal,
                tabs: [
                  Tab(text: l10n.supplierLedgerTabStatement),
                  Tab(text: l10n.supplierLedgerTabAging),
                  Tab(text: l10n.supplierLedgerTabCredit),
                ],
              ),
              Expanded(
                child: TabBarView(
                  children: [
                    _StatementTab(supplierId: widget.supplierId),
                    _AgingTab(supplierId: widget.supplierId),
                    SupplierCreditTab(supplierId: widget.supplierId),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

Widget _errorView(BuildContext context, Object error, VoidCallback onRetry) {
  final l10n = context.l10n;
  return Center(
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.error_outline, color: AppTheme.crimson, size: 40),
        const SizedBox(height: 8),
        Text(ApiErrorText.of(l10n, error), style: const TextStyle(color: AppTheme.crimson)),
        const SizedBox(height: 8),
        ElevatedButton(onPressed: onRetry, child: Text(l10n.retryConnectionBtn)),
      ],
    ),
  );
}

String _money(num? v, String ccy) => AppFormat.money(v, currency: ccy);

// ── Statement ───────────────────────────────────────────────────────────────────

class _StatementTab extends ConsumerStatefulWidget {
  final int supplierId;

  const _StatementTab({required this.supplierId});

  @override
  ConsumerState<_StatementTab> createState() => _StatementTabState();
}

class _StatementTabState extends ConsumerState<_StatementTab> {
  String _currency = '';
  final Set<String> _knownCurrencies = {};
  bool _syncing = false;

  Future<void> _sync() async {
    final l10n = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _syncing = true);
    try {
      await ref.read(supplierLedgerActionsProvider).syncLedger(widget.supplierId);
      messenger.showSnackBar(SnackBar(content: Text(l10n.supplierLedgerSynced), backgroundColor: AppTheme.emerald));
    } catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(ApiErrorText.of(l10n, e)), backgroundColor: AppTheme.crimson));
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final canManage =
        ref.watch(currentPermissionsProvider).valueOrNull?.can('trade_finance.manage') ?? false;
    final query = (supplierId: widget.supplierId, currency: _currency.isEmpty ? null : _currency);
    final async = ref.watch(supplierStatementProvider(query));
    return async.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => _errorView(context, e, () => ref.invalidate(supplierStatementProvider(query))),
      data: (st) {
        if (_currency.isEmpty) _knownCurrencies.addAll(st.currencies);
        final items = <SearchableDropdownItem<String>>[
          SearchableDropdownItem(value: '', label: l10n.supplierLedgerAllCurrencies),
          ...(_knownCurrencies.toList()..sort()).map((c) => SearchableDropdownItem(value: c, label: c)),
        ];
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                SizedBox(
                  width: 220,
                  child: SearchableDropdownField<String>(
                    value: _currency,
                    items: items,
                    labelText: l10n.supplierLedgerCurrencyFilter,
                    onChanged: (v) => setState(() => _currency = v ?? ''),
                  ),
                ),
                const Spacer(),
                if (canManage)
                  ElevatedButton.icon(
                    onPressed: _syncing ? null : _sync,
                    icon: _syncing
                        ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.sync),
                    label: Text(l10n.supplierLedgerRefresh),
                  ),
              ],
            ),
            for (final w in st.warnings)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(l10n.supplierLedgerWarningNotValued(w.importFileCode ?? '${w.importFileId ?? ''}'),
                    style: const TextStyle(color: AppTheme.orange)),
              ),
            const SizedBox(height: 12),
            Wrap(spacing: 12, runSpacing: 12, children: st.balances.map((b) => _BalanceCard(balance: b)).toList()),
            const SizedBox(height: 16),
            if (st.statements.isEmpty) Center(child: Text(l10n.supplierLedgerEmpty)),
            for (final s in st.statements) _StatementTable(statement: s),
          ],
        );
      },
    );
  }
}

class _BalanceCard extends StatelessWidget {
  final SupplierCurrencyBalance balance;

  const _BalanceCard({required this.balance});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final b = balance;
    final color = b.isAdvance ? AppTheme.emerald : (b.balanceFx > 0 ? AppTheme.crimson : AppTheme.charcoal);
    return Container(
      width: 260,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border.all(color: color.withValues(alpha: 0.4)),
        borderRadius: BorderRadius.circular(10),
        color: color.withValues(alpha: 0.05),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${l10n.supplierLedgerColBalance} (${b.currency})', style: const TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          Text(_money(b.balanceFx, b.currency),
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: color)),
          Text('${l10n.supplierLedgerColBalanceEgp}: ${_money(b.bookBalanceEgp, 'EGP')}'),
          Text('${l10n.supplierLedgerBalanceEgpNow}: '
              '${b.currentBalanceEgp == null ? l10n.supplierLedgerRateMissing : _money(b.currentBalanceEgp, 'EGP')}'),
          if (b.openCommitmentsFx > 0)
            Text('${l10n.supplierLedgerOpenCommitments}: ${_money(b.openCommitmentsFx, b.currency)}'),
          if (b.unappliedFx > 0) Text('${l10n.supplierLedgerAdvance}: ${_money(b.unappliedFx, b.currency)}'),
        ],
      ),
    );
  }
}

class _StatementTable extends StatelessWidget {
  final SupplierCurrencyStatement statement;

  const _StatementTable({required this.statement});

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final ccy = statement.currency;
    return Card(
      margin: const EdgeInsets.only(bottom: 16),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowColor: WidgetStateProperty.all(AppTheme.cloudWhite),
          columns: [
            DataColumn(label: Text(l10n.supplierLedgerColDate)),
            DataColumn(label: Text(l10n.supplierLedgerColType)),
            DataColumn(label: Text(l10n.supplierLedgerColReference)),
            DataColumn(label: Text(l10n.supplierLedgerColDue)),
            DataColumn(label: Text('${l10n.supplierLedgerColCredit} $ccy'), numeric: true),
            DataColumn(label: Text('${l10n.supplierLedgerColDebit} $ccy'), numeric: true),
            DataColumn(label: Text('${l10n.supplierLedgerColBalance} $ccy'), numeric: true),
            DataColumn(label: Text(l10n.supplierLedgerColBalanceEgp), numeric: true),
            DataColumn(label: Text(l10n.supplierLedgerColStatus)),
          ],
          rows: statement.lines.map((ln) {
            final memoStyle = ln.isMemo ? const TextStyle(color: Colors.grey, fontStyle: FontStyle.italic) : null;
            return DataRow(cells: [
              DataCell(Text(AppFormat.date(ln.entryDate))),
              DataCell(Text(l10n.supplierLedgerEntryTypeLabel(ln.entryType), style: memoStyle)),
              DataCell(SelectableText(ln.reference ?? ln.entryCode ?? '')),
              DataCell(Text(AppFormat.date(ln.dueDate))),
              DataCell(Text(ln.isMemo ? '(${AppFormat.number(ln.amountFx)})' : AppFormat.number(ln.creditFx), style: memoStyle)),
              DataCell(Text(AppFormat.number(ln.debitFx))),
              DataCell(Text(AppFormat.number(ln.balanceFx), style: const TextStyle(fontWeight: FontWeight.bold))),
              DataCell(Text(AppFormat.number(ln.balanceEgp))),
              DataCell(Text(l10n.supplierLedgerStatusLabel(ln.status))),
            ]);
          }).toList(),
        ),
      ),
    );
  }
}

// ── Aging ───────────────────────────────────────────────────────────────────────

const _bucketOrder = ['CURRENT', '1_30', '31_60', '61_90', 'OVER_90'];

Color _bucketColor(String bucket) => switch (bucket) {
      'CURRENT' => AppTheme.emerald,
      '1_30' => AppTheme.cobalt,
      '31_60' => AppTheme.orange,
      _ => AppTheme.crimson,
    };

class _AgingTab extends ConsumerWidget {
  final int supplierId;

  const _AgingTab({required this.supplierId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = context.l10n;
    return ref.watch(supplierAgingProvider(supplierId)).when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => _errorView(context, e, () => ref.invalidate(supplierAgingProvider(supplierId))),
          data: (aging) {
            if (aging.currencies.isEmpty) return Center(child: Text(l10n.supplierAgingNone));
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text(l10n.supplierAgingAsOf(AppFormat.date(aging.asOf)),
                    style: const TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: DataTable(
                    headingRowColor: WidgetStateProperty.all(AppTheme.cloudWhite),
                    columns: [
                      DataColumn(label: Text(l10n.supplierLedgerCurrencyFilter)),
                      for (final b in _bucketOrder)
                        DataColumn(
                          label: Text(l10n.supplierAgingBucketLabel(b), style: TextStyle(color: _bucketColor(b))),
                          numeric: true,
                        ),
                      DataColumn(label: Text(l10n.supplierAgingTotalOpen), numeric: true),
                      DataColumn(label: Text(l10n.supplierLedgerBalanceEgpNow), numeric: true),
                    ],
                    rows: aging.currencies
                        .map((c) => DataRow(cells: [
                              DataCell(Text(c.currency, style: const TextStyle(fontWeight: FontWeight.bold))),
                              for (final b in _bucketOrder) DataCell(Text(AppFormat.number(c.buckets[b]))),
                              DataCell(Text(AppFormat.number(c.totalOpenFx),
                                  style: const TextStyle(fontWeight: FontWeight.bold))),
                              DataCell(Text(c.totalOpenEgp == null
                                  ? l10n.supplierLedgerRateMissing
                                  : AppFormat.number(c.totalOpenEgp))),
                            ]))
                        .toList(),
                  ),
                ),
                const SizedBox(height: 16),
                for (final c in aging.currencies)
                  for (final it in c.items)
                    ListTile(
                      dense: true,
                      leading: CircleAvatar(
                        radius: 6,
                        backgroundColor: _bucketColor(it.bucket),
                      ),
                      title: Text('${it.reference ?? it.entryCode ?? ''} • ${_money(it.openAmountFx, c.currency)}'),
                      subtitle: Text('${l10n.supplierLedgerColDue}: ${AppFormat.date(it.dueDate)} • '
                          '${l10n.supplierAgingDaysPastDue}: ${it.daysPastDue}'),
                      trailing: Text(l10n.supplierAgingBucketLabel(it.bucket),
                          style: TextStyle(color: _bucketColor(it.bucket))),
                    ),
              ],
            );
          },
        );
  }
}
