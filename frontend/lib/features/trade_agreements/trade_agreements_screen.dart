import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/localization/app_localizations.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/app_status_badge.dart';
import '../../core/widgets/buttons/app_button.dart';
import '../../core/widgets/copyable_data_helper.dart';
import '../../core/widgets/master_data_toolbar.dart';
import '../../core/widgets/page_header.dart';
import 'trade_agreements_provider.dart';
import 'widgets/certificate_authenticity_checklist.dart';
import 'widgets/new_origin_certificate_dialog.dart';
import 'widgets/provisional_escrow_calculator_card.dart';
import 'widgets/verify_original_certificate_dialog.dart';

/// Trade Agreements & Origin Certificates Registry Screen (MD-008 Addendum)
/// Strictly complies with Clean Architecture, the 400-Line ceiling, and Canonical Design Tokens:
/// - Screen size kept strictly under 200 lines via modular dialog extraction.
/// - Pure single-language strings, zero ad-hoc buttons, wrapped in SelectionArea.
class TradeAgreementsScreen extends ConsumerStatefulWidget {
  final int? importFileId;

  const TradeAgreementsScreen({super.key, this.importFileId});

  @override
  ConsumerState<TradeAgreementsScreen> createState() => _TradeAgreementsScreenState();
}

class _TradeAgreementsScreenState extends ConsumerState<TradeAgreementsScreen> {
  TradeAgreementItem? _selectedItem;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.read(tradeAgreementsProvider.notifier).fetchVerifications(fileId: widget.importFileId);
    });
  }

  void _showAddCertificateDialog() async {
    final result = await NewOriginCertificateDialog.show(context, importFileId: widget.importFileId);
    if (result == true) {
      ref.read(tradeAgreementsProvider.notifier).fetchVerifications(fileId: widget.importFileId);
    }
  }

  void _showVerifyOriginalDialog(TradeAgreementItem item) async {
    final result = await VerifyOriginalCertificateDialog.show(context, item: item);
    if (result == true) {
      setState(() => _selectedItem = null);
      ref.read(tradeAgreementsProvider.notifier).fetchVerifications(fileId: widget.importFileId);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(tradeAgreementsProvider);
    final l10n = context.l10n;

    return SelectionArea(
      child: Scaffold(
        backgroundColor: AppTheme.surfaceAltOf(context),
        appBar: PageHeader(
          title: l10n.tradeAgreementsTitle,
          subtitle: l10n.tradeAgreementsSubtitle,
          icon: Icons.verified_user_outlined,
          actions: [
            AppButton(
              label: l10n.tradeAgreementsRegisterCert,
              icon: Icons.add,
              variant: AppButtonVariant.primary,
              size: AppButtonSize.small,
              onPressed: _showAddCertificateDialog,
            ),
            const SizedBox(width: 8),
          ],
        ),
        body: Column(
          children: [
            MasterDataToolbarWidget(
              moduleEndpoint: '/api/v1/trade-agreements',
              title: l10n.tradeAgreementsToolbarTitle,
              onRefreshNeeded: () =>
                  ref.read(tradeAgreementsProvider.notifier).fetchVerifications(fileId: widget.importFileId),
            ),
            Expanded(
              child: state.isLoading
                  ? const Center(child: CircularProgressIndicator())
                  : SingleChildScrollView(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (_selectedItem != null) ...[
                            CertificateAuthenticityChecklist(
                              item: _selectedItem!,
                              onVerifyOriginal: () => _showVerifyOriginalDialog(_selectedItem!),
                            ),
                            ProvisionalEscrowCalculatorCard(
                              item: _selectedItem!,
                              onRecordRefund: () => _showVerifyOriginalDialog(_selectedItem!),
                            ),
                          ],
                          Card(
                            elevation: 0,
                            margin: const EdgeInsetsDirectional.all(12),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(10),
                              side: BorderSide(color: AppTheme.borderOf(context)),
                            ),
                            child: SingleChildScrollView(
                              scrollDirection: Axis.horizontal,
                              child: DataTable(
                                headingRowColor: WidgetStateProperty.all(AppTheme.sorourSurfaceTint),
                                columns: [
                                  DataColumn(label: Text(l10n.tradeAgreementsColCode)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColAgreement)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColCertNumber)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColOriginCountry)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColSubmissionState)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColEscrowAmount)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColEscrowDeadline)),
                                  DataColumn(label: Text(l10n.tradeAgreementsColActions)),
                                ],
                                rows: state.items.map((it) {
                                  return DataRow(
                                    cells: [
                                      DataCell(
                                        InkWell(
                                          onTap: () => CopyHelper.copy(context, it.verificationCode),
                                          child: Text(
                                            it.verificationCode,
                                            style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
                                          ),
                                        ),
                                      ),
                                      DataCell(Text(it.agreementName)),
                                      DataCell(
                                        InkWell(
                                          onTap: () => CopyHelper.copy(context, it.certificateNumber),
                                          child: Text(
                                            it.certificateNumber,
                                            style: const TextStyle(fontWeight: FontWeight.w600),
                                          ),
                                        ),
                                      ),
                                      DataCell(Text(it.issuingCountry)),
                                      DataCell(
                                        AppStatusBadge.fromStatus(
                                          status: it.submissionStatus,
                                          label: it.hasOriginalReceived
                                              ? l10n.tradeAgreementsOriginalReceived
                                              : l10n.tradeAgreementsProvisionalCopy,
                                        ),
                                      ),
                                      DataCell(
                                        Text(it.provisionalEscrowRequired
                                            ? '${it.provisionalEscrowAmount.toStringAsFixed(0)} ${l10n.egpCurrency}'
                                            : l10n.tradeAgreementsNoEscrow),
                                      ),
                                      DataCell(
                                        Text(
                                          it.provisionalEscrowDeadline != null
                                              ? it.provisionalEscrowDeadline!.toIso8601String().substring(0, 10)
                                              : l10n.tradeAgreementsNotApplicable,
                                          style: TextStyle(
                                            color: it.isEscrowAtRisk ? AppTheme.crimson : AppTheme.charcoal,
                                            fontWeight: it.isEscrowAtRisk ? FontWeight.bold : FontWeight.normal,
                                          ),
                                        ),
                                      ),
                                      DataCell(
                                        IconButton(
                                          icon: const Icon(Icons.assignment_outlined, color: AppTheme.cobalt, size: 20),
                                          tooltip: l10n.tradeAgreementsAuditTooltip,
                                          onPressed: () => setState(() => _selectedItem = it),
                                        ),
                                      ),
                                    ],
                                  );
                                }).toList(),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
