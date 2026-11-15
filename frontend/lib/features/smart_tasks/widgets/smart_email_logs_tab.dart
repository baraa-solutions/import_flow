import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';

/// Tab 2: Logs Tab for Smart Email Listener
class SmartEmailLogsTab extends ConsumerStatefulWidget {
  final bool isDark;

  const SmartEmailLogsTab({super.key, required this.isDark});

  @override
  ConsumerState<SmartEmailLogsTab> createState() => SmartEmailLogsTabState();
}

class SmartEmailLogsTabState extends ConsumerState<SmartEmailLogsTab> {
  bool _isLoadingLogs = false;
  List<dynamic> _logs = [];

  @override
  void initState() {
    super.initState();
    fetchLogs();
  }

  Future<void> fetchLogs() async {
    setState(() {
      _isLoadingLogs = true;
    });

    try {
      final dio = ref.read(dioProvider);
      final response = await dio.get('/smart-email/logs?limit=50');
      if (mounted) {
        setState(() {
          _logs = response.data is List ? response.data : [];
          _isLoadingLogs = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _isLoadingLogs = false;
        });
      }
    }
  }

  void _exportLogsTsv() {
    final l = context.l10n;
    final buffer = StringBuffer();
    buffer.writeln(
      '${l.smartEmailListenerBlNumberLabel}\t'
      '${l.smartEmailListenerEtaLabel}\t'
      '${l.smartEmailListenerVesselLabel}\t'
      '${l.smartEmailListenerSenderLabel}\t'
      '${l.smartEmailListenerSubjectLabel}',
    );

    for (final log in _logs) {
      final m = log is Map<String, dynamic> ? log : {};
      buffer.writeln(
        '${m['extracted_bl_number'] ?? '-'}\t'
        '${m['extracted_eta'] ?? '-'}\t'
        '${m['extracted_vessel'] ?? '-'}\t'
        '${m['sender_email'] ?? '-'}\t'
        '${(m['subject'] ?? '').toString().replaceAll('\t', ' ')}',
      );
    }

    CopyHelper.copy(
      context,
      buffer.toString().trimRight(),
      customMessage: l.smartTasksExportTsvSuccess,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;

    return Column(
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              l.smartEmailListenerLogsTabTitle,
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
            ),
            Row(
              children: [
                AppButton(
                  label: l.smartTasksExportTsvBtn,
                  icon: Icons.copy_all,
                  variant: AppButtonVariant.secondary,
                  size: AppButtonSize.small,
                  onPressed: _logs.isEmpty ? null : _exportLogsTsv,
                ),
                const SizedBox(width: 8),
                IconButton(
                  icon: const Icon(Icons.refresh),
                  tooltip: l.smartEmailListenerLogsTabTitle,
                  onPressed: fetchLogs,
                ),
              ],
            ),
          ],
        ),
        const SizedBox(height: 10),
        Expanded(
          child: _isLoadingLogs
              ? const Center(child: CircularProgressIndicator())
              : _logs.isEmpty
                  ? Center(
                      child: Text(
                        l.smartTasksEmptyMessage,
                        style: TextStyle(color: widget.isDark ? AppTheme.darkTextMuted : AppTheme.textMuted),
                      ),
                    )
                  : ListView.separated(
                      itemCount: _logs.length,
                      separatorBuilder: (ctx, i) => const Divider(height: 1),
                      itemBuilder: (ctx, i) {
                        final item = _logs[i] as Map<String, dynamic>;
                        final bl = item['extracted_bl_number'] ?? '-';
                        final eta = item['extracted_eta'] ?? '-';
                        final vessel = item['extracted_vessel'] ?? '-';
                        final status = item['processing_status'] ?? '-';

                        return ListTile(
                          leading: const CircleAvatar(
                            backgroundColor: AppTheme.cobalt,
                            foregroundColor: AppTheme.cloudWhite,
                            radius: 16,
                            child: Icon(Icons.email_outlined, size: 16),
                          ),
                          title: Text(
                            '${l.smartEmailListenerBlNumberLabel}: $bl | $vessel',
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: widget.isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal),
                          ),
                          subtitle: Text(
                            '${l.smartEmailListenerEtaLabel}: $eta | ${item['sender_email'] ?? ''}',
                            style: TextStyle(fontSize: 12, color: widget.isDark ? AppTheme.darkTextSecondary : AppTheme.textSecondary),
                          ),
                          trailing: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                decoration: BoxDecoration(
                                  color: status.toString().contains('Matched') || status.toString().contains('Task')
                                      ? AppTheme.emerald.withValues(alpha: 0.15)
                                      : (widget.isDark ? AppTheme.darkBorder : AppTheme.surfaceAlt),
                                  borderRadius: BorderRadius.circular(6),
                                ),
                                child: Text(
                                  status.toString(),
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.bold,
                                    color: status.toString().contains('Matched') || status.toString().contains('Task')
                                        ? AppTheme.emerald
                                        : (widget.isDark ? AppTheme.darkTextPrimary : AppTheme.textPrimary),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              IconButton(
                                icon: Icon(Icons.copy, size: 16, color: widget.isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted),
                                tooltip: bl,
                                onPressed: () => CopyHelper.copy(context, bl.toString()),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }
}
