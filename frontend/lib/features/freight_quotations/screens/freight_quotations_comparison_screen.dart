import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/density_provider.dart';
import '../../../core/widgets/widgets.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../widgets/freight_quotations_comparison_table.dart';
import '../widgets/freight_quotations_toolbar.dart';

/// Freight Quotations Comparison Screen (Type C Inspection Dossier)
/// Compares freight forwarder quotes side-by-side, benchmarks cost and transit time,
/// and allows awarding quotes directly. Strictly complies with the 400-line ceiling.
class FreightQuotationsComparisonScreen extends ConsumerStatefulWidget {
  const FreightQuotationsComparisonScreen({super.key});

  @override
  ConsumerState<FreightQuotationsComparisonScreen> createState() => _FreightQuotationsComparisonScreenState();
}

class _FreightQuotationsComparisonScreenState extends ConsumerState<FreightQuotationsComparisonScreen> {
  bool _isLoading = false;
  String? _error;
  List<dynamic> _quotations = [];
  int? _selectedImportFileId;
  int? _selectedQuotationId;

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      ref.read(importFilesProvider.notifier).fetchImportFiles();
    });
  }

  Future<void> _fetchQuotations(int importFileId) async {
    final l10n = context.l10n;
    setState(() {
      _isLoading = true;
      _error = null;
      _selectedImportFileId = importFileId;
    });

    try {
      final dio = ref.read(dioProvider);
      final res = await dio.get('${ApiConstants.baseUrl}/freight-quotations', queryParameters: {'import_file_id': importFileId});
      
      final data = res.data;
      List<dynamic> allQuotes = [];
      if (data is List) {
        for (var rfq in data) {
          if (rfq['quotations'] is List) {
            for (var q in rfq['quotations']) {
              q['rfq_id'] = rfq['rfq_id'];
              allQuotes.add(q);
            }
          } else {
            allQuotes.add(rfq);
          }
        }
      }
      _quotations = allQuotes.take(4).toList(); // Max 4
      
      final selected = _quotations.where((q) => q['is_awarded'] == true).toList();
      if (selected.isNotEmpty) {
        _selectedQuotationId = selected.first['quotation_id'];
      } else {
        _selectedQuotationId = null;
      }
    } catch (e) {
      _error = l10n.freightQuotesLoadError(e.toString());
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _selectQuotation(int quotationId) async {
    final l10n = context.l10n;
    final quote = _quotations.where((q) => q['quotation_id'] == quotationId).firstOrNull;
    final rfqId = quote?['rfq_id'];

    setState(() {
      _selectedQuotationId = quotationId;
    });

    if (rfqId == null) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.freightQuoteSelectedSuccess,
          severity: AppSeverity.success,
        );
      }
      return;
    }

    try {
      final dio = ref.read(dioProvider);
      await dio.post('${ApiConstants.baseUrl}/freight-quotations/$rfqId/award/$quotationId');
      if (_selectedImportFileId != null) {
        await _fetchQuotations(_selectedImportFileId!);
      }
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.freightQuoteAwardedSuccess,
          severity: AppSeverity.success,
        );
      }
    } catch (e) {
      if (mounted) {
        AppTheme.snackBar(
          context,
          l10n.freightQuoteAwardError(e.toString()),
          severity: AppSeverity.danger,
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = context.l10n;
    final density = ref.watch(displayDensityProvider);
    final importFiles = ref.watch(importFilesProvider).valueOrNull ?? [];
    final selectedFile = importFiles.where((f) => f.importFileId == _selectedImportFileId).firstOrNull;
    final fileCode = selectedFile?.primaryNameWithCode ?? selectedFile?.importFileCode ?? '';
    final supplierName = selectedFile?.supplierName ?? '';

    return Scaffold(
      appBar: PageHeader(
        icon: Icons.compare_arrows_rounded,
        title: l10n.freightQuotationsComparisonTitle,
        actions: const [
          BackToDashboardButton(),
          SizedBox(width: 10),
        ],
      ),
      body: SelectionArea(
        child: Padding(
          padding: density.contentPadding,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              FreightQuotationsToolbar(
                importFiles: importFiles,
                selectedImportFileId: _selectedImportFileId,
                fileCode: fileCode,
                supplierName: supplierName,
                quotations: _quotations,
                onFileSelected: (fileId) {
                  if (fileId != null) {
                    _fetchQuotations(fileId);
                  } else {
                    setState(() {
                      _selectedImportFileId = null;
                      _quotations = [];
                    });
                  }
                },
              ),
              const SizedBox(height: 16),
              if (_isLoading)
                const Expanded(child: AppLoadingState())
              else if (_error != null)
                Expanded(
                  child: AppErrorState(
                    error: _error!,
                    onRetry: _selectedImportFileId != null
                        ? () => _fetchQuotations(_selectedImportFileId!)
                        : null,
                  ),
                )
              else if (_selectedImportFileId == null)
                Expanded(
                  child: AppEmptyState(
                    icon: Icons.folder_open_outlined,
                    message: l10n.selectImportFilePrompt,
                  ),
                )
              else if (_quotations.isEmpty)
                Expanded(
                  child: AppEmptyState(
                    icon: Icons.request_quote_outlined,
                    message: l10n.noFreightQuotesForFile,
                  ),
                )
              else
                Expanded(
                  child: Column(
                    children: [
                      _buildMetricsBar(),
                      SizedBox(height: density.byDensity(16.0, 12.0, 8.0)),
                      Expanded(
                        child: FreightQuotationsComparisonTable(
                          quotations: _quotations,
                          selectedQuotationId: _selectedQuotationId,
                          onSelectQuotation: _selectQuotation,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildMetricsBar() {
    final l10n = context.l10n;
    if (_quotations.isEmpty) return const SizedBox.shrink();

    // Find cheapest (comparing in EGP equivalent if present)
    var cheapest = _quotations.first;
    for (var q in _quotations) {
      final qCost = (q['total_cost_egp'] as num?)?.toDouble() ?? (q['total_cost'] as num?)?.toDouble() ?? 0.0;
      final cheapestCost = (cheapest['total_cost_egp'] as num?)?.toDouble() ?? (cheapest['total_cost'] as num?)?.toDouble() ?? 0.0;
      if (qCost < cheapestCost) cheapest = q;
    }

    var fastest = _quotations.first;
    for (var q in _quotations) {
      if ((q['transit_days'] ?? 999) < (fastest['transit_days'] ?? 999)) fastest = q;
    }

    final selected = _quotations.where((q) => q['quotation_id'] == _selectedQuotationId).toList();
    final selectedName = selected.isNotEmpty ? selected.first['provider_name'] : l10n.notSelectedYet;

    return Container(
      padding: const EdgeInsetsDirectional.all(12),
      decoration: BoxDecoration(
        color: AppTheme.charcoal.withValues(alpha: 0.05),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          Expanded(
            child: MetricCard(
              data: MetricCardData(
                title: l10n.metricCheapestQuote,
                value: '${cheapest['provider_name']} (${cheapest['total_cost']} ${cheapest['currency_code']})',
                icon: Icons.attach_money,
                color: AppTheme.emerald,
              ),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: MetricCard(
              data: MetricCardData(
                title: l10n.metricFastestQuote,
                value: '${fastest['provider_name']} (${l10n.transitDaysCount(fastest['transit_days'])})',
                icon: Icons.speed,
                color: AppTheme.cobalt,
              ),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: MetricCard(
              data: MetricCardData(
                title: l10n.metricCurrentlySelected,
                value: selectedName,
                icon: Icons.check_circle,
                color: AppTheme.charcoal,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
