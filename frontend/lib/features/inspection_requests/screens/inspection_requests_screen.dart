import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/app_localizations.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/searchable_dropdown_field.dart';
import '../../import_files/providers/import_files_provider.dart';
import '../models/inspection_request_model.dart';
import '../providers/inspection_requests_provider.dart';
import '../widgets/inspection_request_card.dart';
import '../widgets/inspection_request_form_dialog.dart';

class InspectionRequestsScreen extends ConsumerStatefulWidget {
  final int? initialImportFileId;

  const InspectionRequestsScreen({super.key, this.initialImportFileId});

  @override
  ConsumerState<InspectionRequestsScreen> createState() => _InspectionRequestsScreenState();
}

class _InspectionRequestsScreenState extends ConsumerState<InspectionRequestsScreen> {
  int? _selectedFileId;
  String? _selectedStatus;

  @override
  void initState() {
    super.initState();
    _selectedFileId = widget.initialImportFileId;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!ref.read(importFilesProvider).isLoading) {
        ref.read(importFilesProvider.notifier).fetchImportFiles();
      }
      ref.read(inspectionRequestsProvider.notifier).fetchRequests(
            importFileId: _selectedFileId,
            status: _selectedStatus,
          );
    });
  }

  void _refresh() {
    ref.read(inspectionRequestsProvider.notifier).fetchRequests(
          importFileId: _selectedFileId,
          status: _selectedStatus,
        );
  }

  Future<void> _handleGenerateLetter(InspectionRequestModel req) async {
    try {
      final letter = await ref.read(inspectionRequestsProvider.notifier).generateFormalLetter(req.requestId);
      if (mounted) {
        showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: Row(
              children: [
                const Icon(Icons.description, color: AppTheme.cobalt),
                const SizedBox(width: 8),
                Text('تم إصدار الخطاب الرسمي [${letter['letter_code']}]'),
              ],
            ),
            content: SizedBox(
              width: 600,
              child: SingleChildScrollView(
                child: SelectionArea(
                  child: Text(
                    letter['letter_body'] as String? ?? '',
                    style: const TextStyle(height: 1.5, fontSize: 13),
                  ),
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () {
                  Clipboard.setData(ClipboardData(text: letter['letter_body'] as String? ?? ''));
                  Navigator.of(ctx).pop();
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('تم نسخ نص الخطاب الرسمي')),
                  );
                },
                child: const Text('نسخ النص'),
              ),
              AppButton(
                label: 'إغلاق',
                variant: AppButtonVariant.primary,
                onPressed: () => Navigator.of(ctx).pop(),
              ),
            ],
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('خطأ أثناء إنشاء الخطاب: $e'), backgroundColor: AppTheme.crimson),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final requestsAsync = ref.watch(inspectionRequestsProvider);
    final filesAsync = ref.watch(importFilesProvider);

    final fileItems = (filesAsync.valueOrNull ?? [])
        .map((f) => SearchableDropdownItem(
              value: f.importFileId,
              label: '${f.importFileCode} - ${f.companyName}',
            ))
        .toList();

    return Scaffold(
      backgroundColor: AppTheme.surfaceAlt,
      appBar: AppBar(
        title: const Text('طلبات فحص ما قبل الشحن وشهادات المطابقة (COC / PSI)'),
        backgroundColor: AppTheme.cobalt,
        foregroundColor: AppTheme.cloudWhite,
        actions: [
          IconButton(icon: const Icon(Icons.refresh), tooltip: l.refresh, onPressed: _refresh),
          const SizedBox(width: 8),
        ],
      ),
      body: SelectionArea(
        child: Padding(
          padding: const EdgeInsets.all(16.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Card(
                elevation: 1,
                child: Padding(
                  padding: const EdgeInsets.all(12.0),
                  child: Row(
                    children: [
                      Expanded(
                        flex: 2,
                        child: SearchableDropdownField<int?>(
                          labelText: 'تصفية حسب ملف الشحنة',
                          value: _selectedFileId,
                          items: [
                            const SearchableDropdownItem(value: null, label: 'جميع الملفات'),
                            ...fileItems,
                          ],
                          onChanged: (val) {
                            setState(() => _selectedFileId = val);
                            _refresh();
                          },
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: SearchableDropdownField<String?>(
                          labelText: 'تصفية حسب الحالة',
                          value: _selectedStatus,
                          items: const [
                            SearchableDropdownItem(value: null, label: 'جميع الحالات'),
                            SearchableDropdownItem(value: 'Draft', label: 'مسودة (Draft)'),
                            SearchableDropdownItem(value: 'Submitted', label: 'تم التقديم (Submitted)'),
                            SearchableDropdownItem(value: 'Accepted by inspection body', label: 'مقبول من جهة الفحص'),
                            SearchableDropdownItem(value: 'Inspection scheduled', label: 'مجدول (Scheduled)'),
                            SearchableDropdownItem(value: 'Inspection completed', label: 'تم الفحص (Completed)'),
                            SearchableDropdownItem(value: 'Certificate issued', label: 'صدرت الشهادة (COC Issued)'),
                            SearchableDropdownItem(value: 'Rejected', label: 'مرفوض (Rejected)'),
                            SearchableDropdownItem(value: 'Cancelled', label: 'ملغي (Cancelled)'),
                          ],
                          onChanged: (val) {
                            setState(() => _selectedStatus = val);
                            _refresh();
                          },
                        ),
                      ),
                      const SizedBox(width: 16),
                      AppButton(
                        label: 'طلب فحص جديد',
                        icon: Icons.add,
                        variant: AppButtonVariant.primary,
                        onPressed: _selectedFileId == null
                            ? null
                            : () => InspectionRequestFormDialog.show(context, importFileId: _selectedFileId!),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Expanded(
                child: requestsAsync.when(
                  loading: () => const Center(child: CircularProgressIndicator()),
                  error: (err, _) => Center(child: Text('خطأ في تحميل طلبات الفحص: $err')),
                  data: (requests) {
                    if (requests.isEmpty) {
                      return Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            const Icon(Icons.fact_check_outlined, size: 64, color: AppTheme.textSecondary),
                            const SizedBox(height: 12),
                            const Text('لا توجد طلبات فحص مسجلة لهذا المعيار'),
                            const SizedBox(height: 12),
                            if (_selectedFileId != null)
                              AppButton(
                                label: 'إصدار طلب فحص لهذه الشحنة',
                                icon: Icons.add,
                                variant: AppButtonVariant.primary,
                                onPressed: () => InspectionRequestFormDialog.show(context, importFileId: _selectedFileId!),
                              ),
                          ],
                        ),
                      );
                    }

                    return ListView.separated(
                      itemCount: requests.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (context, idx) {
                        return InspectionRequestCard(
                          request: requests[idx],
                          onRefresh: _refresh,
                          onGenerateLetter: _handleGenerateLetter,
                        );
                      },
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
