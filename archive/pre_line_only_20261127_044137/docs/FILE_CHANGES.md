# Danh sách thay đổi

Tạo dự án độc lập PBL6_Autonomous_Car với các file bên dưới. Source production
nằm trong include/src; fixture gốc chỉ dùng kiểm thử.

Sửa ngoài dự án:

- tests/esp32_avoid/test.cpp: dùng fixture/adapter mới.
- tests/esp32_avoid/prototype_order.cpp: dùng types/adapter mới.
- esp32_line_3sensor_ultrasonic_avoid/README.md: hướng dẫn chuyển dự án.

Gỡ entry point .ino cũ và RobotTypes.h cũ sau khi đối chiếu snapshot đầy đủ.
Không có logic bị bỏ; nguồn tham chiếu nằm trong test/fixtures.

Các file dự án mới:

- PBL6_Autonomous_Car/docs/FILE_CHANGES.md
- PBL6_Autonomous_Car\.gitignore
- PBL6_Autonomous_Car\docs\ARCHITECTURE.md
- PBL6_Autonomous_Car\docs\FUNCTION_MAP.md
- PBL6_Autonomous_Car\docs\HARDWARE.md
- PBL6_Autonomous_Car\docs\SERIAL_PROTOCOL.md
- PBL6_Autonomous_Car\docs\STATE_MACHINE.md
- PBL6_Autonomous_Car\docs\VALIDATION.md
- PBL6_Autonomous_Car\include\Config.h
- PBL6_Autonomous_Car\include\PinConfig.h
- PBL6_Autonomous_Car\include\RobotTypes.h
- PBL6_Autonomous_Car\platformio.ini
- PBL6_Autonomous_Car\README.md
- PBL6_Autonomous_Car\src\app\RobotApp.cpp
- PBL6_Autonomous_Car\src\app\RobotApp.h
- PBL6_Autonomous_Car\src\app\RobotStateMachine.cpp
- PBL6_Autonomous_Car\src\app\RobotStateMachine.h
- PBL6_Autonomous_Car\src\communication\Logger.cpp
- PBL6_Autonomous_Car\src\communication\Logger.h
- PBL6_Autonomous_Car\src\communication\SerialCommand.cpp
- PBL6_Autonomous_Car\src\communication\SerialCommand.h
- PBL6_Autonomous_Car\src\communication\Telemetry.cpp
- PBL6_Autonomous_Car\src\communication\Telemetry.h
- PBL6_Autonomous_Car\src\control\LineController.cpp
- PBL6_Autonomous_Car\src\control\LineController.h
- PBL6_Autonomous_Car\src\control\MotionController.cpp
- PBL6_Autonomous_Car\src\control\MotionController.h
- PBL6_Autonomous_Car\src\control\ObstacleAvoidance.cpp
- PBL6_Autonomous_Car\src\control\ObstacleAvoidance.h
- PBL6_Autonomous_Car\src\core\RobotContext.cpp
- PBL6_Autonomous_Car\src\core\RobotContext.h
- PBL6_Autonomous_Car\src\core\Scheduler.cpp
- PBL6_Autonomous_Car\src\core\Scheduler.h
- PBL6_Autonomous_Car\src\drivers\EncoderDriver.cpp
- PBL6_Autonomous_Car\src\drivers\EncoderDriver.h
- PBL6_Autonomous_Car\src\drivers\LineSensor.cpp
- PBL6_Autonomous_Car\src\drivers\LineSensor.h
- PBL6_Autonomous_Car\src\drivers\MotorDriver.cpp
- PBL6_Autonomous_Car\src\drivers\MotorDriver.h
- PBL6_Autonomous_Car\src\drivers\UltrasonicSensor.cpp
- PBL6_Autonomous_Car\src\drivers\UltrasonicSensor.h
- PBL6_Autonomous_Car\src\main.cpp
- PBL6_Autonomous_Car\src\safety\EncoderMonitor.cpp
- PBL6_Autonomous_Car\src\safety\EncoderMonitor.h
- PBL6_Autonomous_Car\src\safety\SafetyManager.cpp
- PBL6_Autonomous_Car\src\safety\SafetyManager.h
- PBL6_Autonomous_Car\test\fixtures\OriginalFirmware.h
- PBL6_Autonomous_Car\test\fixtures\RobotTypes.h
- PBL6_Autonomous_Car\test\run_host_tests.ps1
- PBL6_Autonomous_Car\test\support\Arduino.h
- PBL6_Autonomous_Car\test\support\ControllerRegression.cpp
- PBL6_Autonomous_Car\test\support\EncoderRegression.cpp
- PBL6_Autonomous_Car\test\support\firmware_link.cpp
- PBL6_Autonomous_Car\test\support\LegacyAdapter.h
- PBL6_Autonomous_Car\test\support\parity_trace.cpp
- PBL6_Autonomous_Car\test\support\refactor-manifest.json
- PBL6_Autonomous_Car\test\support\TraceFixture.cpp
- PBL6_Autonomous_Car\test\test_encoder\test_main.cpp
- PBL6_Autonomous_Car\test\test_line\test_main.cpp
- PBL6_Autonomous_Car\test\test_safety\test_main.cpp
- PBL6_Autonomous_Car\test\test_sonar\test_main.cpp