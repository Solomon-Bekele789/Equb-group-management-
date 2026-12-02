import 'dart:convert';
import 'dart:io';

import 'package:equb_app/core/utils/ethiopian_calendar.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('EthiopianCalendar matches shared contract test vectors', () {
    final file = File('../packages/contracts/test-vectors/calendar.json');
    final decoded = jsonDecode(file.readAsStringSync()) as Map<String, Object?>;
    final vectors = decoded['vectors'] as List<Object?>? ?? const [];
    expect(vectors, isNotEmpty);

    for (final raw in vectors) {
      final item = raw as Map<String, Object?>;
      final greg = item['gregorian'] as String;
      final ethMap = item['ethiopian'] as Map<String, Object?>;
      final expectedEth = EthiopianDate(
        year: ethMap['year'] as int,
        month: ethMap['month'] as int,
        day: ethMap['day'] as int,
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
