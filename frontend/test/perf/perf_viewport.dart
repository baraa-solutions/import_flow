import 'dart:ui';
import 'package:flutter_test/flutter_test.dart';

void setDesktopViewport(WidgetTester tester,
    {Size size = const Size(1920, 1080)}) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}
