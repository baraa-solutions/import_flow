/// 72-Hour Periodic Review SLA Status
enum TrackingSlaStatus {
  upToDate,
  dueToday,
  overdue;

  String label(bool isArabic) => switch (this) {
        TrackingSlaStatus.upToDate => isArabic ? 'محدثة' : 'Up to Date',
        TrackingSlaStatus.dueToday => isArabic ? 'تستحق اليوم' : 'Due Today',
        TrackingSlaStatus.overdue =>
          isArabic ? 'متأخرة المتابعة' : 'Overdue Follow-up',
      };
}
