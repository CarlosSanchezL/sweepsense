// pins.h  (ESP32 del robot)
// Un solo lugar para todos los pines. El numero es el GPIO;
// a la derecha, como viene impreso en la placa.

// Bus I2C (PCF8574, INA219, MPU6050 y 3 ToF)
#define PIN_SDA      21   // D21
#define PIN_SCL      22   // D22

// Motores (TB6612)
#define PIN_PWMA     25   // D25  velocidad del motor izquierdo
#define PIN_AIN1     26   // D26
#define PIN_AIN2     27   // D27
#define PIN_PWMB     32   // D32  velocidad del motor derecho
#define PIN_BIN1      4   // D4
#define PIN_BIN2     23   // D23

// Encoders (cada pin con su resistencia de 10 k a 3V3)
#define PIN_ENC_I_A  34   // D34
#define PIN_ENC_I_B  35   // D35
#define PIN_ENC_D_A  36   // VP
#define PIN_ENC_D_B  39   // VN

// Sensores de piso TCRT5000 (salida DO)
#define PIN_PISO_1   16   // RX2  (-65 grados)
#define PIN_PISO_2   17   // TX2  (-20 grados)
#define PIN_PISO_3   18   // D18  (+20 grados)
#define PIN_PISO_4   19   // D19  (+65 grados)

// Bumper, receptor IR y sensor de fuga
#define PIN_BUMP_I   13   // D13
#define PIN_BUMP_D   14   // D14
#define PIN_IR       15   // D15
#define PIN_FUGA     33   // D33  (analogico)

// Actuadores (modulos MOSFET)
#define PIN_TURBINA   2   // D2   MOSFET 1: turbina + cepillo
#define PIN_BOMBA    12   // D12  MOSFET 2: bomba (con 10 k a GND)

// Direcciones I2C
#define DIR_PCF      0x20  // si el escaner lo ve en 0x38 es un PCF8574A: cambia solo este numero
#define DIR_INA      0x40
#define DIR_IMU      0x68
#define DIR_TOF_IZQ  0x30  // XSHUT en P0 del PCF8574
#define DIR_TOF_CEN  0x31  // XSHUT en P1
#define DIR_TOF_DER  0x32  // XSHUT en P2
