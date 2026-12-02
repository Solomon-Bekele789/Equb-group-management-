import 'dart:convert';
import 'dart:io';

import 'package:equb_app/core/utils/ethiopian_calendar.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('EthiopianCalendar matches shared contract test vectors', () {
    final file = File('../packages/contracts/test-vectors/calendar.json');
    final decoded = jsonDecode(file.readAsStringSync()) as Map<String, Object?>;
    final vectors = (decoded['vectors'] as List<Object?>?)
            ?.whereType<Map<String, Object?>>()
            .toList(growable: false) ??
        const <Map<String, Object?>>[];
    expect(vectors, isNotEmpty);

    for (final item in vectors) {
      final greg = item['gregorian']?.toString() ?? '';
      final rawEth = item['ethiopian'];
      if (rawEth is! Map<String, Object?>) {
        fail('Invalid ethiopian map in $item');
      }
      final year = rawEth['year'];
      final month = rawEth['month'];
      final day = rawEth['day'];
      if (year is! int || month is! int || day is! int) {
        fail('Invalid ethiopian date fields in $item');
      }
      final expectedEth = EthiopianDate(
        year: year,
        month: month,
        day: day,
      );
      expect(EthiopianCalendar.fromGregorianIso(greg), expectedEth);
      expect(EthiopianCalendar.toGregorianIso(expectedEth), greg);
    }
  });

  test('EthiopianCalendar validates Pagume 5 vs 6 days accurately', () {
    expect(EthiopianCalendar.isValidEthiopianDate(2015, 13, 6), isTrue);
    expect(EthiopianCalendar.isValidEthiopianDate(2016, 13, 6), isFalse);
    expect(EthiopianCalendar.isValidEthiopianDate(2016, 13, 5), isTrue);
  });
}
