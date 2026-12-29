// Стенд касаний: три провода на тач-входах, уровень каждого — строкой JSON в Serial.
// Провод припаивается прямо к пину, второй конец висит в воздухе. Резисторы не нужны.
#include <Arduino.h>

#if CONFIG_IDF_TARGET_ESP32
// Через два пина друг от друга на одной стороне платы, чтобы провода меньше влияли друг на друга.
static const uint8_t PINS[] = {33, 27, 13};
static const int DIR = -1;  // у ESP32 число при касании падает
static const char *CHIP = "ESP32";
#elif CONFIG_IDF_TARGET_ESP32S3
static const uint8_t PINS[] = {2, 4, 6};
static const int DIR = +1;  // у ESP32-S3 растёт
static const char *CHIP = "ESP32-S3";
#else
#error "Нужен чип с тач-входами: ESP32 или ESP32-S3"
#endif

static const int N = sizeof(PINS) / sizeof(PINS[0]);
static const uint32_t PERIOD_MS = 20;           // 50 отсчётов в секунду
static const float ON_PCT = 5.0f;               // касание: сигнал ушёл от покоя на 5 %
static const float OFF_PCT = 2.5f;              // отпустили: вернулся ниже 2.5 %
static const float DRIFT = 0.002f;              // покой ползёт за температурой, ~10 с
static const uint32_t STUCK_MS = 60000;         // минута «касания» подряд = изменился сам провод

static float base[N];
static bool on[N];
static uint32_t onSince[N];

static void calibrate() {
  float sum[N] = {0};
  const int samples = 50;
  for (int i = 0; i < N; i++) touchRead(PINS[i]);
  delay(300);
  for (int s = 0; s < samples; s++) {
    for (int i = 0; i < N; i++) sum[i] += touchRead(PINS[i]);
    delay(PERIOD_MS);
  }
  for (int i = 0; i < N; i++) {
    base[i] = max(1.0f, sum[i] / samples);
    on[i] = false;
  }
}

static void sendHello() {
  Serial.printf("{\"chip\":\"%s\",\"on\":%.1f,\"off\":%.1f,\"pins\":[", CHIP, ON_PCT, OFF_PCT);
  for (int i = 0; i < N; i++) Serial.printf("%s%u", i ? "," : "", PINS[i]);
  Serial.println("]}");
}

// Встроенный светодиод повторяет касание, чтобы стенд работал и без компьютера.
static void showLed(const float *pct) {
#if CONFIG_IDF_TARGET_ESP32
  bool any = false;
  for (int i = 0; i < N; i++) any |= on[i];
  digitalWrite(2, any);
#else
  uint8_t c[3];
  for (int i = 0; i < 3; i++) c[i] = on[i] ? constrain((int)pct[i], 4, 60) : 0;
  rgbLedWrite(21, c[0], c[1], c[2]);
#endif
}

void setup() {
  Serial.begin(115200);
#if CONFIG_IDF_TARGET_ESP32
  pinMode(2, OUTPUT);
#endif
  delay(200);
  calibrate();
  sendHello();
}

void loop() {
  static uint32_t next = millis(), lastHello = 0;
  uint32_t now = millis();
  if ((int32_t)(now - next) < 0) {
    delay(1);
    return;
  }
  next = now + PERIOD_MS;

  while (Serial.available())
    if (Serial.read() == 'c') calibrate();

  if (now - lastHello > 2000) {
    lastHello = now;
    sendHello();
  }

  uint32_t raw[N];
  float pct[N];
  for (int i = 0; i < N; i++) {
    raw[i] = touchRead(PINS[i]);
    pct[i] = DIR * ((float)raw[i] - base[i]) / base[i] * 100.0f;

    if (!on[i] && pct[i] > ON_PCT) {
      on[i] = true;
      onSince[i] = now;
    } else if (on[i] && pct[i] < OFF_PCT) {
      on[i] = false;
    }

    if (on[i]) {
      if (now - onSince[i] > STUCK_MS) {
        base[i] = max(1.0f, (float)raw[i]);
        on[i] = false;
      }
    } else {
      // Сигнал ушёл «в минус» — провод держали при старте: догоняем покой быстро.
      float k = pct[i] < -OFF_PCT ? 0.1f : DRIFT;
      base[i] = max(1.0f, base[i] + k * ((float)raw[i] - base[i]));
    }
  }
  showLed(pct);

  Serial.printf("{\"t\":%lu,\"ch\":[", (unsigned long)now);
  for (int i = 0; i < N; i++)
    Serial.printf("%s[%lu,%.0f,%.2f,%d]", i ? "," : "", (unsigned long)raw[i], base[i], pct[i], on[i]);
  Serial.println("]}");
}
