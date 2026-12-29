import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:frontend/core/widgets/widgets.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/services/file_save_helper.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../auth/providers/current_permissions_provider.dart';
import '../models/financial_settlement_model.dart';
import '../providers/financial_settlement_provider.dart';
import '../widgets/odoo_journal_lines_table.dart';
import '../widgets/settlement_ui.dart';

class OdooJournalEntryDialog extends ConsumerStatefulWidget {
  final int settlementId;
  final String settlementCode;

  const OdooJournalEntryDialog({
    super.key,
    required this.settlementId,
    required this.settlementCode,
  });

  @override
  ConsumerState<OdooJournalEntryDialog> createState() => _OdooJournalEntryDialogState();
}

class _OdooJournalEntryDialogState extends ConsumerState<OdooJournalEntryDialog> {
  OdooJournalEntryModel? _journalEntry;
  bool _isLoading = true;
  bool _isExporting = false;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    _loadJournal();
  }

  Future<void> _loadJournal() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });
    try {
      final entry = await ref
          .read(financialSettlementProvider.notifier)
          .fetchOdooJournalEntry(widget.settlementId);
      if (mounted) {
        setState(() {
          _journalEntry = entry;
          _isLoading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = ApiErrorText.of(context.l10n, e);
          _isLoading = false;
        });
      }
    }
  }

  String get _fileCode {
    final code = _journalEntry?.importFileCode ?? '';
    return code.isNotEmpty ? code : widget.settlementCode;
  }

  Future<void> _downloadOdooCsv(int settlementId) async {
    if (_isExporting) return;
    final l10n = context.l10n;
    setState(() => _isExporting = true);
    try {
      final notifier = ref.read(financialSettlementProvider.notifier);
      final csvData = await notifier.downloadOdooCsv(settlementId);
      if (!mounted) return;
      await FileSaveHelper.exportAndSaveFile(
        context: context,
        bytes: [0xEF, 0xBB, 0xBF, ...utf8.encode(csvData)],
        stageName: l10n.settlementStageOdooCsv,
        importFileNameOrCode: _fileCode,
        extension: 'csv',
        customDialogTitle: l10n.odooJournalSaveCsvDialogTitle,
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            ApiErrorText.of(l10n, e, fallback: l10n.settlementExportFailed),
            severity: AppSeverity.danger,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  Future<void> _downloadOdooExcel(int settlementId) async {
    if (_isExporting) return;
    final l10n = context.l10n;
    setState(() => _isExporting = true);
    try {
      final notifier = ref.read(financialSettlementProvider.notifier);
      final bytes = await notifier.downloadOdooExcel(settlementId);
      if (!mounted) return;
      await FileSaveHelper.exportAndSaveFile(
        context: context,
        bytes: bytes,
        stageName: l10n.settlementStageOdooExcel,
        importFileNameOrCode: _fileCode,
        extension: 'xlsx',
        customDialogTitle: l10n.odooJournalSaveExcelDialogTitle,
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            ApiErrorText.of(l10n, e, fallback: l10n.settlementExportFailed),
            severity: AppSeverity.danger,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final screenWidth = MediaQuery.of(context).size.width;
    final screenHeight = MediaQuery.of(context).size.height;
    final dialogWidth = (screenWidth - 32).clamp(320.0, 1100.0);
    final dialogHeight = (screenHeight - 48).clamp(400.0, 750.0);

    return Dialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: SelectionArea(
        child: SizedBox(
          width: dialogWidth,
          height: dialogHeight,
          child: _isLoading
              ? SettlementStateView.loading(message: l10n.odooJournalLoading)
              : _errorMessage != null
                  ? SettlementStateView.error(
                      message: l10n.odooJournalFetchError(_errorMessage!),
                      actionLabel: l10n.retry,
                      onAction: _loadJournal,
                    )
                  : _buildContent(density),
        ),
      ),
    );
  }

  Widget _buildContent(DisplayDensityMode density) {
    final l10n = context.l10n;
    final entry = _journalEntry!;
    final egp = l10n.financialSettlementCurrencyEgp;
    final canExport =
        ref.watch(currentPermissionsProvider).valueOrNull?.can('reports.export') ?? false;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SettlementDialogHeader(
          icon: Icons.receipt_long,
          title: l10n.odooJournalTitle(entry.settlementCode),
          subtitle: l10n.odooJournalSubtitle(entry.importFileCode, entry.reference),
          trailing: SettlementStatusChip(
            label: entry.isBalanced
                ? l10n.odooJournalBalanced
                : l10n.odooJournalUnbalanced(entry.difference.toStringAsFixed(2)),
            color: entry.isBalanced ? AppTheme.emerald : AppTheme.crimson,
            icon: entry.isBalanced ? Icons.check_circle : Icons.warning_amber_rounded,
          ),
          onClose: () => Navigator.pop(context),
          closeTooltip: l10n.settlementClose,
        ),
        Expanded(
          child: Padding(
            padding: density.contentPadding,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SettlementPanel(
                  filled: true,
                  padding: density.cardPadding,
                  child: LayoutBuilder(
                    builder: (context, constraints) {
                      if (constraints.maxWidth < 760) {
                        return Wrap(
                          spacing: 16,
                          runSpacing: 10,
                          children: [
                            _buildMetaWrapItem(
                                l10n.odooJournalMetaImporter, entry.companyName, Icons.business),
                            _buildMetaWrapItem(
                                l10n.odooJournalMetaSupplier, entry.supplierName, Icons.flight_takeoff),
                            _buildMetaWrapItem(
                                l10n.odooJournalMetaProject,
                                entry.projectName ?? l10n.settlementNotAvailable,
                                Icons.account_tree),
                            _buildMetaWrapItem(
                                l10n.odooJournalMetaDate, entry.entryDate, Icons.calendar_today),
                            _buildMetaWrapItem(
                              l10n.odooJournalMetaTotalDebitCredit,
                              '${formatSettlementMoney(entry.totalDebit)} $egp',
                              Icons.account_balance_wallet,
                              isHighlight: true,
                            ),
                          ],
                        );
                      }
                      return Row(
                        children: [
                          _buildMetaItem(
                              l10n.odooJournalMetaImporter, entry.companyName, Icons.business),
                          _buildMetaDivider(),
                          _buildMetaItem(
                              l10n.odooJournalMetaSupplier, entry.supplierName, Icons.flight_takeoff),
                          _buildMetaDivider(),
                          _buildMetaItem(
                              l10n.odooJournalMetaProject,
                              entry.projectName ?? l10n.settlementNotAvailable,
                              Icons.account_tree),
                          _buildMetaDivider(),
                          _buildMetaItem(
                              l10n.odooJournalMetaDate, entry.entryDate, Icons.calendar_today),
                          _buildMetaDivider(),
                          _buildMetaItem(
                            l10n.odooJournalMetaTotalDebitCredit,
                            '${formatSettlementMoney(entry.totalDebit)} $egp',
                            Icons.account_balance_wallet,
                            isHighlight: true,
                          ),
                        ],
                      );
                    },
                  ),
                ),
                const SizedBox(height: SettlementTokens.sectionGap),
                SettlementSectionHeader(
                  title: l10n.odooJournalLinesSectionHeader,
                  icon: Icons.menu_book_outlined,
                ),
                const SizedBox(height: 8),
                Expanded(child: OdooJournalLinesTable(entry: entry, egp: egp)),
              ],
            ),
          ),
        ),
        SettlementDialogFooter(
          leading: Wrap(
            spacing: 10,
            runSpacing: 8,
            children: [
              if (canExport)
                SettlementFit(
                  child: AppButton(
                    label: l10n.odooJournalExportCsvBtn,
                    icon: Icons.file_download,
                    variant: AppButtonVariant.primary,
                    isLoading: _isExporting,
                    onPressed: _isExporting ? null : () => _downloadOdooCsv(entry.settlementId),
                  ),
                ),
              if (canExport)
                SettlementFit(
                  child: AppButton(
                    label: l10n.odooJournalExportExcelBtn,
                    icon: Icons.table_view,
                    variant: AppButtonVariant.success,
                    isLoading: _isExporting,
                    onPressed: _isExporting ? null : () => _downloadOdooExcel(entry.settlementId),
                  ),
                ),
              SettlementFit(
                child: AppButton(
                  label: l10n.odooJournalCopyTsvBtn,
                  icon: Icons.copy_rounded,
                  variant: AppButtonVariant.secondary,
                  onPressed: () => copyOdooJournalEntryTsv(context, entry),
                ),
              ),
            ],
          ),
          actions: [
            SettlementFit(
              child: AppButton(
                label: l10n.close,
                icon: Icons.close,
                variant: AppButtonVariant.secondary,
                onPressed: () => Navigator.pop(context),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildMetaItem(String title, String value, IconData icon, {bool isHighlight = false}) {
    return Expanded(child: _buildMetaContent(title, value, icon, isHighlight: isHighlight));
  }

  Widget _buildMetaWrapItem(String title, String value, IconData icon, {bool isHighlight = false}) {
    return SizedBox(
      width: 210,
      child: _buildMetaContent(title, value, icon, isHighlight: isHighlight),
    );
  }

  Widget _buildMetaContent(String title, String value, IconData icon, {bool isHighlight = false}) {
    return Row(
      children: [
        Icon(icon, size: 18, color: isHighlight ? AppTheme.emerald : AppTheme.textSecondary),
        const SizedBox(width: 6),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                title,
                style: TextStyle(
                  color: AppTheme.textSecondary,
                  fontSize: DisplayDensityMode.clampFontSize(11.0),
                ),
              ),
              CopyableText(
                value,
                style: TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: isHighlight ? 12.5 : 11.5,
                  color: isHighlight ? AppTheme.emerald : AppTheme.charcoal,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildMetaDivider() {
    return Container(
      height: 24,
      width: 1,
      color: SettlementTokens.border,
      margin: const EdgeInsets.symmetric(horizontal: 8),
    );
  }
}
