/// Standard UOM items for Master Items catalog
const List<Map<String, String>> kStandardUoms = [
  {'code': 'PCS', 'nameAr': 'قطعة', 'nameEn': 'Piece (PCS)'},
  {'code': 'KG', 'nameAr': 'كيلوجرام', 'nameEn': 'Kilogram (KG)'},
  {'code': 'TON', 'nameAr': 'طن', 'nameEn': 'Ton (TON)'},
  {'code': 'MTR', 'nameAr': 'متر طولي', 'nameEn': 'Meter (MTR)'},
  {'code': 'M2', 'nameAr': 'متر مربع', 'nameEn': 'Square Meter (M2)'},
  {'code': 'M3', 'nameAr': 'متر مكعب', 'nameEn': 'Cubic Meter (M3)'},
  {'code': 'SET', 'nameAr': 'طقم', 'nameEn': 'Set (SET)'},
  {'code': 'ROLL', 'nameAr': 'رول', 'nameEn': 'Roll (ROLL)'},
  {'code': 'BOX', 'nameAr': 'صندوق', 'nameEn': 'Box (BOX)'},
  {'code': 'CARTON', 'nameAr': 'كرتونة', 'nameEn': 'Carton (CTN)'},
  {'code': 'PALLET', 'nameAr': 'بالتة', 'nameEn': 'Pallet (PLT)'},
  {'code': 'LTR', 'nameAr': 'لتر', 'nameEn': 'Liter (LTR)'},
];

/// Standard Packaging Types
const List<Map<String, String>> kStandardPkgTypes = [
  {'code': 'Carton', 'nameAr': 'كرتونة', 'nameEn': 'Carton'},
  {'code': 'Pallet', 'nameAr': 'بالتة', 'nameEn': 'Pallet'},
  {'code': 'Wooden Box', 'nameAr': 'صندوق خشب', 'nameEn': 'Wooden Box'},
  {'code': 'Bag', 'nameAr': 'شيكارة', 'nameEn': 'Bag'},
  {'code': 'Drum', 'nameAr': 'برميل', 'nameEn': 'Drum'},
  {'code': 'Bundle', 'nameAr': 'حزمة', 'nameEn': 'Bundle'},
  {'code': 'Steel Cage', 'nameAr': 'قفص حديدي', 'nameEn': 'Steel Cage'},
  {'code': 'Bulk', 'nameAr': 'شحنة صب', 'nameEn': 'Bulk'},
];

/// Standard Product Categories
const List<String> kStandardCategories = [
  'Raw Materials',
  'Spare Parts',
  'Finished Goods',
  'Machinery & Equipment',
  'Chemicals',
  'Electronics',
  'Packaging',
  'General Cargo',
];

String getCategoryAr(String cat) {
  switch (cat) {
    case 'Raw Materials':
      return 'مواد خام';
    case 'Spare Parts':
      return 'قطع غيار';
    case 'Finished Goods':
      return 'بضائع تامة الصنع';
    case 'Machinery & Equipment':
      return 'آلات ومعدات';
    case 'Chemicals':
      return 'كيماويات';
    case 'Electronics':
      return 'إلكترونيات';
    case 'Packaging':
      return 'مواد تغليف';
    case 'General Cargo':
      return 'بضائع عامة';
    default:
      return cat;
  }
}
