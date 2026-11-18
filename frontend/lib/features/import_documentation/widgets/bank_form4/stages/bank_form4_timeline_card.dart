import 'package:flutter/material.dart';

import '../../../../../core/theme/app_theme.dart';
import '../../../models/import_documentation_model.dart';
import '../bank_form4_localizer.dart';

/// Read-only Timeline for Bank Form 4 sequence:
/// Step 1: Final shipping documents approved (docs_customs_approval)
/// Step 2: Submitted to commercial bank
/// Step 3: Form 4 officially issued
/// Reference: Shipped On-Board date (context milestone only, normal for Form 4 to follow on-board).
class BankForm4TimelineCard extends StatelessWidget {
  final BankingDocumentModel? doc;
  final bool isDark;
  final bool isMobile;
  final String? docsApprovalDate;
  final String? onBoardDate;
  final String? requestDate;
  final String? form4IssueDate;

  const BankForm4TimelineCard({
    super.key,
    required this.doc,
    required this.isDark,
    this.isMobile = false,
    this.docsApprovalDate,
    this.onBoardDate,
    this.requestDate,
    this.form4IssueDate,
  });

  @override
  Widget build(BuildContext context) {
    // Resolve dates from doc model or explicit overrides
    final resolvedDocsApproval = docsApprovalDate;
    final resolvedRequestDate = requestDate ?? doc?.requestDate;
    final resolvedForm4Date = form4IssueDate ?? doc?.receivedDate ?? (doc?.status == 'Received' ? doc?.issueDate : null);
    final resolvedOnBoard = onBoardDate;

    // Evaluate sequence anomaly: Form 4 date earlier than docs approval date
    bool hasSequenceAnomaly = false;
    if (resolvedForm4Date != null && resolvedDocsApproval != null) {
      try {
        final f4 = DateTime.tryParse(resolvedForm4Date.substring(0, 10));
        final docs = DateTime.tryParse(resolvedDocsApproval.substring(0, 10));
        if (f4 != null && docs != null && f4.isBefore(docs)) {
          hasSequenceAnomaly = true;
        }
      } catch (_) {}
    }

    final isDocsApproved = resolvedDocsApproval != null && resolvedDocsApproval.isNotEmpty;
    final isSubmitted = resolvedRequestDate != null && resolvedRequestDate.isNotEmpty;
    final isForm4Issued = (resolvedForm4Date != null && resolvedForm4Date.isNotEmpty) ||
        (doc != null && doc!.docReferenceNumber.isNotEmpty && doc!.docReferenceNumber.toUpperCase() != 'PENDING');

    final surfaceColor = isDark ? AppTheme.darkSurface : AppTheme.surfaceAlt;
    final borderColor = isDark ? AppTheme.darkBorder : AppTheme.border;

    return Container(
      margin: const EdgeInsets.only(top: 14),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surfaceColor,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: hasSequenceAnomaly ? AppTheme.orange : borderColor,
          width: hasSequenceAnomaly ? 1.5 : 1.0,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: AppTheme.wcagCobalt.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: const Icon(
                  Icons.linear_scale,
                  size: 16,
                  color: AppTheme.wcagCobalt,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      BankForm4Localizer.timelineTitle(context),
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      BankForm4Localizer.timelineSubtitle(context),
                      style: TextStyle(
                        fontSize: 11,
                        color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted,
                      ),
                    ),
                  ],
                ),
              ),
              // Reference On-Board Pill
              if (resolvedOnBoard != null && resolvedOnBoard.isNotEmpty)
                _buildReferenceBadge(context, resolvedOnBoard),
            ],
          ),

          const SizedBox(height: 14),

          // Milestone Steps
          if (isMobile)
            Column(
              children: [
                _buildMilestoneRow(
                  context,
                  stepNumber: 1,
                  title: BankForm4Localizer.timelineStep1(context),
                  dateStr: resolvedDocsApproval,
                  isDone: isDocsApproved,
                ),
                const SizedBox(height: 8),
                _buildMilestoneRow(
                  context,
                  stepNumber: 2,
                  title: BankForm4Localizer.timelineStep2(context),
                  dateStr: resolvedRequestDate,
                  isDone: isSubmitted,
                ),
                const SizedBox(height: 8),
                _buildMilestoneRow(
                  context,
                  stepNumber: 3,
                  title: BankForm4Localizer.timelineStep3(context),
                  dateStr: resolvedForm4Date,
                  isDone: isForm4Issued,
                ),
              ],
            )
          else
            Row(
              children: [
                Expanded(
                  child: _buildMilestoneBox(
                    context,
                    stepNumber: 1,
                    title: BankForm4Localizer.timelineStep1(context),
                    dateStr: resolvedDocsApproval,
                    isDone: isDocsApproved,
                  ),
                ),
                _buildArrowDivider(),
                Expanded(
                  child: _buildMilestoneBox(
                    context,
                    stepNumber: 2,
                    title: BankForm4Localizer.timelineStep2(context),
                    dateStr: resolvedRequestDate,
                    isDone: isSubmitted,
                  ),
                ),
                _buildArrowDivider(),
                Expanded(
                  child: _buildMilestoneBox(
                    context,
                    stepNumber: 3,
                    title: BankForm4Localizer.timelineStep3(context),
                    dateStr: resolvedForm4Date,
                    isDone: isForm4Issued,
                  ),
                ),
              ],
            ),

          // Sequence Anomaly Warning Banner
          if (hasSequenceAnomaly) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: AppTheme.warningBackground,
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: AppTheme.orange.withValues(alpha: 0.4)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.warning_amber_rounded, size: 16, color: AppTheme.orange),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      BankForm4Localizer.timelineWarningBeforeDocs(context),
                      style: TextStyle(
                        fontSize: 11.5,
                        fontWeight: FontWeight.w600,
                        color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],

          // Footer Notice regarding on-board date
          const SizedBox(height: 10),
          Text(
            BankForm4Localizer.timelineRefNotice(context),
            style: TextStyle(
              fontSize: 10.5,
              fontStyle: FontStyle.italic,
              color: isDark ? AppTheme.darkTextSecondary : AppTheme.textMuted,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildReferenceBadge(BuildContext context, String dateStr) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: AppTheme.wcagCobalt.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppTheme.wcagCobalt.withValues(alpha: 0.25)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.directions_boat_outlined, size: 13, color: AppTheme.wcagCobalt),
          const SizedBox(width: 4),
          Text(
            '${BankForm4Localizer.timelineRefOnBoard(context)}: $dateStr',
            style: const TextStyle(
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
              color: AppTheme.wcagCobalt,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildArrowDivider() {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 6),
      child: Icon(
        Icons.arrow_forward_ios,
        size: 12,
        color: isDark ? AppTheme.darkBorder : AppTheme.textMuted,
      ),
    );
  }

  Widget _buildMilestoneBox(
    BuildContext context, {
    required int stepNumber,
    required String title,
    required String? dateStr,
    required bool isDone,
  }) {
    final statusColor = isDone ? AppTheme.wcagEmerald : AppTheme.textMuted;
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: (isDone ? AppTheme.wcagEmerald : AppTheme.textMuted).withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
          color: isDone ? AppTheme.wcagEmerald.withValues(alpha: 0.3) : (isDark ? AppTheme.darkBorder : AppTheme.border),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                isDone ? Icons.check_circle : Icons.radio_button_unchecked,
                size: 14,
                color: statusColor,
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  title,
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            (dateStr != null && dateStr.isNotEmpty) ? dateStr : BankForm4Localizer.statusPending(context),
            style: TextStyle(
              fontSize: 10.5,
              fontWeight: (dateStr != null && dateStr.isNotEmpty) ? FontWeight.w600 : FontWeight.normal,
              color: isDone ? (isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal) : AppTheme.textMuted,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMilestoneRow(
    BuildContext context, {
    required int stepNumber,
    required String title,
    required String? dateStr,
    required bool isDone,
  }) {
    final statusColor = isDone ? AppTheme.wcagEmerald : AppTheme.textMuted;
    return Row(
      children: [
        Icon(
          isDone ? Icons.check_circle : Icons.radio_button_unchecked,
          size: 15,
          color: statusColor,
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            title,
            style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold),
          ),
        ),
        Text(
          (dateStr != null && dateStr.isNotEmpty) ? dateStr : BankForm4Localizer.statusPending(context),
          style: TextStyle(
            fontSize: 10.5,
            color: isDone ? AppTheme.wcagEmerald : AppTheme.textMuted,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }
}
