import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../providers/smart_tasks_provider.dart';

/// Tab 1: Email parsing simulation & result card
class SmartEmailParseTab extends ConsumerStatefulWidget {
  final bool isDark;

  const SmartEmailParseTab({super.key, required this.isDark});

  @override
  ConsumerState<SmartEmailParseTab> createState() => _SmartEmailParseTabState();
}

class _SmartEmailParseTabState extends ConsumerState<SmartEmailParseTab> {
  final TextEditingController _senderController = TextEditingController();
  final TextEditingController _subjectController = TextEditingController();
  final TextEditingController _bodyController = TextEditingController();

  bool _isProcessing = false;
  String? _errorMessage;
  Map<String, dynamic>? _parseResult;

  @override
  void dispose() {
    _senderController.dispose();
    _subjectController.dispose();
    _bodyController.dispose();
    super.dispose();
  }

  void _loadSampleNotice() {
    setState(() {
      _senderController.text = 'arrival.notices@msc.com';
      _subjectController.text = 'ARRIVAL NOTICE - B/L: MEDU123456789 - MSC OSCAR';
      _bodyController.text = '''DEAR CUSTOMER,
PLEASE BE ADVISED THAT VESSEL MSC OSCAR VOYAGE 2401W IS SCHEDULED TO ARRIVE AT ALEXANDRIA PORT.
BILL OF LADING: MEDU123456789
ESTIMATED TIME OF ARRIVAL (ETA): 2026-09-28
CONTAINERS:
MSCU1234567
MSCU7654321
KINDLY ARRANGE PAYMENT OF DELIVERY ORDER CHARGES PRIOR TO DISCHARGE.''';
      _parseResult = null;
      _errorMessage = null;
    });
  }

  Future<void> _previewParse() async {
    setState(() {
      _isProcessing = true;
      _errorMessage = null;
      _parseResult = null;
    });

    try {
      final dio = ref.read(dioProvider);
      final response = await dio.post(
        '/smart-email/parse-preview',
        data: {
          'subject': _subjectController.text.trim(),
          'body_text': _bodyController.text.trim(),
        },
      );

      if (mounted) {
        setState(() {
          _parseResult = response.data is Map<String, dynamic> ? response.data : null;
          _isProcessing = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
          _isProcessing = false;
        });
      }
    }
  }

  Future<void> _processIncomingEmail() async {
    setState(() {
      _isProcessing = true;
      _errorMessage = null;
      _parseResult = null;
    });

    try {
      final dio = ref.read(dioProvider);
      final response = await dio.post(
        '/smart-email/incoming',
        data: {
          'sender_email': _senderController.text.trim(),
          'subject': _subjectController.text.trim(),
          'body_text': _bodyController.text.trim(),
          'email_type': 'Arrival Notice',
        },
      );

      if (mounted) {
        setState(() {
          _parseResult = response.data is Map<String, dynamic> ? response.data : null;
          _isProcessing = false;
        });

        ref.read(smartTasksProvider.notifier).fetchTasks();

        ScaffoldMessenger.of(context).showSnackBar(
          AppTheme.snackBar(
            context,
            _parseResult?['summary_message']?.toString() ?? 'تمت المعالجة بنجاح',
            severity: AppSeverity.success,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
          _isProcessing = false;
        });
      }
    }
  }

  Widget _buildResultRow(String label, String? value) {
    final display = value?.trim().isNotEmpty == true ? value! : '-';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 170,
            child: Text(
              label,
              style: TextStyle(fontWeight: FontWeight.w600, color: widget.isDark ? AppTheme.darkTextSecondary : AppTheme.charcoal),
            ),
          ),
          Expanded(
            child: Text(
              display,
              style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.cobalt),
            ),
          ),
          if (display != '-')
            IconButton(
              icon: Icon(Icons.copy, size: 16, color: widget.isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted),
              tooltip: label,
              onPressed: () => CopyHelper.copy(context, display, customMessage: label),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                l.smartEmailListenerBodyLabel,
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
              ),
              AppButton(
                label: l.smartEmailListenerLoadSampleBtn,
                icon: Icons.replay,
                variant: AppButtonVariant.ghost,
                size: AppButtonSize.small,
                onPressed: _loadSampleNotice,
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                flex: 1,
                child: TextField(
                  controller: _senderController,
                  decoration: InputDecoration(
                    labelText: l.smartEmailListenerSenderLabel,
                    isDense: true,
                    border: const OutlineInputBorder(),
                    prefixIcon: const Icon(Icons.alternate_email, size: 18),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 2,
                child: TextField(
                  controller: _subjectController,
                  decoration: InputDecoration(
                    labelText: l.smartEmailListenerSubjectLabel,
                    isDense: true,
                    border: const OutlineInputBorder(),
                    prefixIcon: const Icon(Icons.subject, size: 18),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _bodyController,
            maxLines: 5,
            decoration: InputDecoration(
              labelText: l.smartEmailListenerBodyLabel,
              alignLabelWithHint: true,
              border: const OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 14),

          // Action Buttons
          Row(
            children: [
              AppButton(
                label: l.smartEmailListenerPreviewBtn,
                icon: Icons.search,
                variant: AppButtonVariant.secondary,
                size: AppButtonSize.medium,
                isLoading: _isProcessing,
                onPressed: _isProcessing ? null : _previewParse,
              ),
              const SizedBox(width: 12),
              AppButton(
                label: l.smartEmailListenerProcessBtn,
                icon: Icons.done_all,
                variant: AppButtonVariant.primary,
                size: AppButtonSize.medium,
                isLoading: _isProcessing,
                onPressed: _isProcessing ? null : _processIncomingEmail,
              ),
            ],
          ),
          const SizedBox(height: 16),

          if (_errorMessage != null)
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppTheme.crimson.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.crimson.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline, color: AppTheme.crimson),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _errorMessage!,
                      style: const TextStyle(color: AppTheme.crimson),
                    ),
                  ),
                ],
              ),
            ),

          if (_parseResult != null) ...[
            Card(
              color: widget.isDark ? AppTheme.darkCardBackground : AppTheme.surface,
              elevation: 1,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(10),
                side: BorderSide(color: widget.isDark ? AppTheme.darkBorder : AppTheme.border),
              ),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const Icon(Icons.verified, color: AppTheme.emerald, size: 20),
                        const SizedBox(width: 8),
                        Text(
                          l.smartEmailListenerParsedCardTitle,
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: widget.isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                        ),
                        const Spacer(),
                        if (_parseResult!['is_matched_file'] == true)
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            decoration: BoxDecoration(
                              color: AppTheme.emerald.withValues(alpha: 0.15),
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Text(
                              '${l.smartEmailListenerMatchedFileLabel}: ${_parseResult!['import_file_code']}',
                              style: const TextStyle(
                                color: AppTheme.emerald,
                                fontWeight: FontWeight.bold,
                                fontSize: 12,
                              ),
                            ),
                          ),
                      ],
                    ),
                    const Divider(height: 20),
                    _buildResultRow(
                      l.smartEmailListenerBlNumberLabel,
                      _parseResult!['extracted_bl_number']?.toString(),
                    ),
                    _buildResultRow(
                      l.smartEmailListenerEtaLabel,
                      _parseResult!['extracted_eta']?.toString(),
                    ),
                    _buildResultRow(
                      l.smartEmailListenerVesselLabel,
                      _parseResult!['extracted_vessel']?.toString(),
                    ),
                    _buildResultRow(
                      l.smartEmailListenerVoyageLabel,
                      _parseResult!['extracted_voyage']?.toString(),
                    ),
                    _buildResultRow(
                      l.smartEmailListenerContainersLabel,
                      (_parseResult!['extracted_containers'] as List?)?.join(', '),
                    ),
                    if (_parseResult!['payment_task_created'] == true)
                      _buildResultRow(
                        l.smartEmailListenerTaskCreatedLabel,
                        '#${_parseResult!['task_id']}',
                      ),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
