import 'package:flutter/foundation.dart';

@immutable
class EthiopianDate {
  const EthiopianDate({
    required this.year,
    required this.month,
    required this.day,
  });

  final int year;
  final int month;
  final int day;

  @override
  bool operator ==(Object other) =>
      other is EthiopianDate &&
      other.year == year &&
      other.month == month &&
      other.day == day;

  @override
  int get hashCode => Object.hash(year, month, day);

  @override
  String toString() =>
      '${year.toString().padLeft(4, '0')}-${month.toString().padLeft(2, '0')}-${day.toString().padLeft(2, '0')}';
}

/// Pure Julian-Day Gregorian <-> Ethiopian converter matching `packages/contracts/test-vectors/calendar.json`.
class EthiopianCalendar {
  const EthiopianCalendar._();

  static const int _ethiopianEpochOffset = 1723856;

  static const List<String> _monthsEn = [
    'Meskerem',
    'Tikimt',
    'Hidar',
    'Tahsas',
    'Tir',
    'Yekatit',
    'Megabit',
    'Miazia',
    'Ginbot',
    'Sene',
    'Hamle',
    'Nehase',
    'Pagume',
  ];

  static const List<String> _monthsAm = [
    'መስከረም',
    'ጥቅምት',
    'ኅዳር',
    'ታኅሣሥ',
    'ጥር',
    'የካቲት',
    'መጋቢት',
    'ሚያዝያ',
    'ግንቦት',
    'ሰኔ',
    'ሐምሌ',
    'ነሐሴ',
    'ጳጉሜ',
  ];

  static bool isEthiopianLeapYear(int year) => year % 4 == 3;

  static int maxDayInEthiopianMonth(int year, int month) {
    if (month < 1 || month > 13) {
      throw ArgumentError.value(month, 'month', 'Ethiopian month must be 1..13');
    }
    if (month <= 12) return 30;
    return isEthiopianLeapYear(year) ? 6 : 5;
  }

  static bool isValidEthiopianDate(int year, int month, int day) {
    if (year < 1 || month < 1 || month > 13 || day < 1) return false;
    return day <= maxDayInEthiopianMonth(year, month);
  }

  static int _gregorianToJdn(int year, int month, int day) {
    final a = (14 - month) ~/ 12;
    final y = year + 4800 - a;
    final m = month + 12 * a - 3;
    return day +
        (153 * m + 2) ~/ 5 +
        365 * y +
        y ~/ 4 -
        y ~/ 100 +
        y ~/ 400 -
        32045;
  }

  static DateTime _jdnToGregorian(int jdn) {
    final a = jdn + 32044;
    final b = (4 * a + 3) ~/ 146097;
    final c = a - (146097 * b) ~/ 4;
    final d = (4 * c + 3) ~/ 1461;
    final e = c - (1461 * d) ~/ 4;
    final m = (5 * e + 2) ~/ 153;
    final day = e - (153 * m + 2) ~/ 5 + 1;
    final month = m + 3 - 12 * (m ~/ 10);
    final year = 100 * b + d - 4800 + m ~/ 10;
    return DateTime.utc(year, month, day);
  }

  static EthiopianDate fromGregorianIso(String isoDate) {
    final parsed = DateTime.parse(isoDate.substring(0, 10));
    final jdn = _gregorianToJdn(parsed.year, parsed.month, parsed.day);
    final r = (jdn - _ethiopianEpochOffset) % 1461;
    final n = (r % 365) + 365 * (r ~/ 1460);
    final year =
        4 * ((jdn - _ethiopianEpochOffset) ~/ 1461) + (r ~/ 365) - (r ~/ 1460);
    final month = (n ~/ 30) + 1;
    final day = (n % 30) + 1;
    return EthiopianDate(year: year, month: month, day: day);
  }

  static String toGregorianIso(EthiopianDate eth) {
    if (!isValidEthiopianDate(eth.year, eth.month, eth.day)) {
      throw ArgumentError('Invalid Ethiopian date: $eth');
    }
    final jdn = _ethiopianEpochOffset +
        365 * eth.year +
        (eth.year ~/ 4) +
        30 * (eth.month - 1) +
        (eth.day - 1);
    final dt = _jdnToGregorian(jdn);
    final y = dt.year.toString().padLeft(4, '0');
    final m = dt.month.toString().padLeft(2, '0');
    final d = dt.day.toString().padLeft(2, '0');
    return '$y-$m-$d';
  }

  static String format(
    String isoDate, {
    required String calendar,
    required String locale,
  }) {
    if (isoDate.isEmpty) return '—';
    if (calendar == 'ethiopian') {
      final eth = fromGregorianIso(isoDate);
      final names = locale == 'am' ? _monthsAm : _monthsEn;
      return '${eth.day} ${names[eth.month - 1]} ${eth.year}';
    }
    return isoDate.substring(0, 10);
  }
}
