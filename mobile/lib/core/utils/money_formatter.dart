import 'package:decimal/decimal.dart';
import 'package:intl/intl.dart';

class MoneyFormatter {
  const MoneyFormatter._();

  static final RegExp _pattern = RegExp(r'^-?\d+(?:\.\d{1,2})?$');

  static bool isValidMoneyString(String raw) => _pattern.hasMatch(raw.trim());

  static Decimal parse(String raw) => Decimal.parse(raw.trim());

  static bool isNegative(String raw) {
    final cleaned = Decimal.tryParse(raw.trim());
    return cleaned != null && cleaned < Decimal.zero;
  }

  static String format(
    String raw, {
    String currency = 'ETB',
    String locale = 'en',
  }) {
    final parsed = Decimal.tryParse(raw.trim());
    if (parsed == null) return raw;
    final numVal = double.parse(parsed.toStringAsFixed(2));
    final formatter = NumberFormat('#,##0.00', locale == 'am' ? 'en_US' : 'en_US');
    final formattedNum = formatter.format(numVal.abs());
    final sign = numVal < 0 ? '-' : '';
    final unit = locale == 'am' && currency == 'ETB' ? 'ብር' : currency;
    return locale == 'am' ? '$sign$unit $formattedNum' : '$sign$currency $formattedNum';
  }
}
