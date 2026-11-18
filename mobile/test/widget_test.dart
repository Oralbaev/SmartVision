import 'package:flutter_test/flutter_test.dart';
import 'package:smartvision_app/app/smart_vision_app.dart';

void main() {
  testWidgets('SmartVision app starts successfully', (tester) async {
    await tester.pumpWidget(const SmartVisionApp());

    expect(find.text('SmartVision'), findsWidgets);
    expect(
      find.text('Помощник для безопасного ориентирования'),
      findsOneWidget,
    );
  });
}
