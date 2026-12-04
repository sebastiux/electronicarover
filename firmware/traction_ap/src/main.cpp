// ESP32-A - TRACCION como MAESTRA (sin Raspberry Pi)
//
//   Celular --WiFi "Rover"--> ESP32-A (esta) --UART--> ESP32-B (servos)
//
// La ESP32-A crea la red WiFi, sirve el control como pagina web (http://192.168.4.1) y atiende el
// WebSocket del control (puerto 8765, mismos mensajes JSON que rover_server.py). Controla los motores
// en lazo cerrado y reenvia los servos a la ESP32-B por el mismo UART que antes iba a la Pi
// (borna J9 de traccion <-> borna J9 de servos, TX y RX cruzados). El firmware de la ESP32-B no cambia.
//
// Seguridad:
//  - MOTOR_EN arranca en LOW (pull-down en la PCB): nada se mueve hasta que el control arma.
//  - Si el control deja de mandar "drive" 250 ms (WiFi caido, app cerrada), todo a cero y MOTOR_EN = LOW.
//  - Rampas de aceleracion y corte por rueda bloqueada.
//  - NO usar Serial (UART0): GPIO1/TX0 maneja IN3 del L298N U4.
#include <Arduino.h>
#include <WiFi.h>
#include <esp_http_server.h>
#define ROVER_ESP32_A
#include "rover_pins.h"
#include "rover_protocol.h"
#include "motor_logic.h"
#include "pwm_compat.h"
#include "web_assets.h"

#ifndef ROVER_SSID
#define ROVER_SSID "Rover"
#endif
#ifndef ROVER_PASS
#define ROVER_PASS "rover12345"          // 8 caracteres o mas (WPA2)
#endif

namespace cfg {
constexpr uint32_t PWM_FREQ = 10000;
constexpr uint8_t PWM_BITS = 10;
constexpr uint32_t DUTY_MAX = (1u << PWM_BITS) - 1;
constexpr uint32_t CONTROL_MS = 10;
constexpr uint32_t STATE_MS = 200;        // estado al control: 5 veces por segundo
constexpr uint32_t DRIVE_TIMEOUT_MS = 250;
constexpr uint32_t BAT_FRESH_MS = 3000;   // la ESP32-B manda su voltaje sola; mas viejo que esto = sin enlace
constexpr int RAMP_STEP = 25;
constexpr int SPEED_WIN = 5;
constexpr uint32_t ENC_MIN_US = 60;
constexpr uint32_t BAUD = 115200;
constexpr uint16_t WS_PORT = 8765;
}

static const uint8_t MOTOR_PINS[6][2] = {PIN_M1, PIN_M2, PIN_M3, PIN_M4, PIN_M5, PIN_M6};
static const uint8_t ENC_PINS[6] = {PIN_ENC1_A, PIN_ENC2_A, PIN_ENC3_A, PIN_ENC4_A, PIN_ENC5_A, PIN_ENC6_A};

static volatile uint32_t enc_pulses[6];
static volatile uint32_t enc_last_us[6];

static void IRAM_ATTR enc_isr(void* arg) {
  int i = (int)(intptr_t)arg;
  uint32_t t = micros();
  if (t - enc_last_us[i] >= cfg::ENC_MIN_US) {
    enc_last_us[i] = t;
    enc_pulses[i] = enc_pulses[i] + 1;
  }
}

// ---------------------------------------------------------------- control de motores (tarea loop)
static int output[6];
static float rpm_ref[6], rpm_meas[6];
static uint16_t win[6][cfg::SPEED_WIN];
static uint8_t win_i;
static motor::SpeedPI pid[6];
static int32_t position[6];
static uint32_t last_pulses[6], pps[6];
static volatile uint8_t stalled_mask;
static volatile bool enabled;
static uint32_t last_ctrl_ms, last_state_ms;
static motor::StallDetector stall[6];
static proto::LineReader reader;

// ---------------------------------------------------------------- ordenes (las escriben el WebSocket y las pruebas)
static volatile bool armado;               // el control pidio motores habilitados
static volatile int cmd_rpm[6];            // consigna por rueda
static volatile uint32_t cmd_ms;           // cuando llego la ultima orden de manejo
static volatile bool cmd_valida;           // hay una orden vigente
static volatile uint32_t bat_mv, bat_ms;   // ultimo voltaje que mando la ESP32-B
static volatile bool bat_ok_once;
static volatile int test_id;               // 0 = ninguna
static volatile bool test_cancel;
static const char* const TEST_NAMES[] = {"", "com", "servos", "motores", "avanza", "gira"};
static httpd_handle_t ws_srv, web_srv;
static SemaphoreHandle_t uart_mx;

static void apply_outputs() {
  for (int i = 0; i < 6; ++i) {
    motor::Drive d = motor::drive(enabled ? output[i] : 0, cfg::DUTY_MAX);
    pwm_write(MOTOR_PINS[i][0], 2 * i, d.duty_a);
    pwm_write(MOTOR_PINS[i][1], 2 * i + 1, d.duty_b);
  }
  digitalWrite(PIN_MOTOR_EN, enabled ? HIGH : LOW);
}

static void disable_all() {
  enabled = false;
  for (int i = 0; i < 6; ++i) {
    output[i] = 0;
    rpm_ref[i] = 0;
    pid[i].reset();
  }
  apply_outputs();
}

static void enable_all(uint32_t now) {
  stalled_mask = 0;
  for (int i = 0; i < 6; ++i) {
    stall[i].reset(now);
    pid[i].reset();
    rpm_ref[i] = 0;
  }
  enabled = true;
}

static void set_tank(int izq, int der) {      // izquierda: M1 M3 M5 · derecha: M2 M4 M6
  for (int i = 0; i < 6; ++i) cmd_rpm[i] = motor::clamp_rpm(i % 2 == 0 ? izq : der);
  cmd_ms = millis();
  cmd_valida = true;
}

static void paro() {
  armado = false;
  cmd_valida = false;
  for (int i = 0; i < 6; ++i) cmd_rpm[i] = 0;
}

// ---------------------------------------------------------------- enlace con la ESP32-B
static void to_b(const char* line) {
  char buf[proto::MAX_LINE + 8];
  size_t n = strnlen(line, proto::MAX_LINE);
  memcpy(buf, line, n);
  n = proto::finish(buf, n, sizeof(buf));
  xSemaphoreTake(uart_mx, portMAX_DELAY);
  Serial2.write((const uint8_t*)buf, n);
  xSemaphoreGive(uart_mx);
}

static void servo(int n, int deg) {
  char line[24];
  snprintf(line, sizeof(line), "A %d %d", n, constrain(deg, 0, 180));
  to_b(line);
}

static bool b_ok() { return bat_ok_once && millis() - bat_ms < cfg::BAT_FRESH_MS; }

// ---------------------------------------------------------------- WebSocket: difusion a todos los clientes
struct Envio {
  size_t len;
  char txt[1];
};

static void difunde_work(void* arg) {
  Envio* e = (Envio*)arg;
  size_t n = 8;
  int fds[8];
  if (httpd_get_client_list(ws_srv, &n, fds) == ESP_OK) {
    httpd_ws_frame_t f = {};
    f.type = HTTPD_WS_TYPE_TEXT;
    f.payload = (uint8_t*)e->txt;
    f.len = e->len;
    for (size_t i = 0; i < n; ++i) {
      if (httpd_ws_get_fd_info(ws_srv, fds[i]) == HTTPD_WS_CLIENT_WEBSOCKET) httpd_ws_send_frame_async(ws_srv, fds[i], &f);
    }
  }
  free(e);
}

static void difunde(const char* txt) {
  if (!ws_srv) return;
  size_t len = strlen(txt);
  Envio* e = (Envio*)malloc(sizeof(Envio) + len);
  if (!e) return;
  e->len = len;
  memcpy(e->txt, txt, len + 1);
  if (httpd_queue_work(ws_srv, difunde_work, e) != ESP_OK) free(e);
}

static void rlog(const char* fmt, ...) {      // linea de registro de las pruebas (sin comillas ni barras)
  char msg[120], js[160];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(msg, sizeof(msg), fmt, ap);
  va_end(ap);
  snprintf(js, sizeof(js), "{\"t\":\"log\",\"msg\":\"%s\"}", msg);
  difunde(js);
}

static void send_state() {
  char js[420];
  int k = snprintf(js, sizeof(js), "{\"t\":\"state\",\"a\":{\"ok\":true,\"rpm\":[");
  for (int i = 0; i < 6; ++i) k += snprintf(js + k, sizeof(js) - k, "%s%.1f", i ? "," : "", rpm_meas[i]);
  k += snprintf(js + k, sizeof(js) - k, "],\"cuentas\":[");
  for (int i = 0; i < 6; ++i) k += snprintf(js + k, sizeof(js) - k, "%s%ld", i ? "," : "", (long)position[i]);
  k += snprintf(js + k, sizeof(js) - k, "],\"bloq\":%u,\"en\":%s,\"err\":null},\"b\":{\"ok\":%s,\"mv\":", (unsigned)stalled_mask,
                enabled ? "true" : "false", b_ok() ? "true" : "false");
  if (b_ok()) k += snprintf(js + k, sizeof(js) - k, "%lu", (unsigned long)bat_mv);
  else k += snprintf(js + k, sizeof(js) - k, "null");
  k += snprintf(js + k, sizeof(js) - k, ",\"err\":%s},\"test\":", b_ok() ? "null" : "\"sin respuesta por UART\"");
  if (test_id) k += snprintf(js + k, sizeof(js) - k, "\"%s\"", TEST_NAMES[test_id]);
  else k += snprintf(js + k, sizeof(js) - k, "null");
  snprintf(js + k, sizeof(js) - k, ",\"sim\":false}");
  difunde(js);
}

// ---------------------------------------------------------------- pruebas de arranque (tarea aparte)
static bool espera(uint32_t ms) {             // false si se cancelo
  uint32_t fin = millis() + ms;
  while ((int32_t)(fin - millis()) > 0) {
    if (test_cancel) return false;
    vTaskDelay(pdMS_TO_TICKS(20));
  }
  return !test_cancel;
}

static bool mueve(const int rpm[6], uint32_t ms) {   // mantiene la consigna viva durante ms
  uint32_t fin = millis() + ms;
  while ((int32_t)(fin - millis()) > 0) {
    if (test_cancel) return false;
    for (int i = 0; i < 6; ++i) cmd_rpm[i] = rpm[i];
    cmd_ms = millis();
    cmd_valida = true;
    vTaskDelay(pdMS_TO_TICKS(50));
  }
  return true;
}

static void test_task(void*) {
  int id = test_id;
  if (id == 1) {
    rlog("Prueba de comunicación (no mueve nada)");
    rlog("ESP32-A (tracción): RESPONDE");
    for (int k = 0; k < 8 && !test_cancel; ++k) {
      to_b("?");
      vTaskDelay(pdMS_TO_TICKS(250));
    }
    if (b_ok()) rlog("ESP32-B (servos): RESPONDE · batería %.2f V", bat_mv / 1000.0f);
    else {
      rlog("ESP32-B (servos): NO responde");
      rlog("Revisa el cable entre los J9: RXD2 con TXD4, TXD2 con RXD4, GND con GND, y 5 V en servos.");
    }
  } else if (id == 2) {
    static const int ANG[4] = {90, 45, 135, 90};
    rlog("Servos uno por uno: 90°, 45°, 135°, 90°");
    for (int n = 1; n <= 8 && !test_cancel; ++n) {
      for (int a = 0; a < 4; ++a) {
        servo(n, ANG[a]);
        if (!espera(400)) break;
      }
      if (!test_cancel) rlog("S%d listo", n);
    }
    if (b_ok()) rlog("Batería: %.2f V", bat_mv / 1000.0f);
  } else {
    armado = true;
    vTaskDelay(pdMS_TO_TICKS(100));
    if (id == 3) {
      rlog("Motores uno por uno a 60 rpm (ruedas al aire)");
      for (int i = 0; i < 6 && !test_cancel; ++i) {
        for (int s = 1; s >= -1 && !test_cancel; s -= 2) {
          int rpm[6] = {0, 0, 0, 0, 0, 0};
          rpm[i] = 60 * s;
          if (!mueve(rpm, 1500)) break;
          float r = rpm_meas[i];
          bool bien = fabsf(fabsf(r) - 60.0f) < 15.0f;
          rlog("M%d %s: %5.1f rpm  %s%s", i + 1, s > 0 ? "adelante" : "atrás  ", r, bien ? "OK" : "REVISAR",
               (stalled_mask & (1 << i)) ? "  (bloqueado)" : "");
        }
        int cero[6] = {0, 0, 0, 0, 0, 0};
        mueve(cero, 300);
      }
    } else {
      int v = id == 4 ? 80 : 60;
      int der = id == 4 ? v : -v;
      rlog(id == 4 ? "Avanza a %d rpm durante 3 s" : "Gira a %d rpm durante 2 s", v);
      int rpm[6] = {v, der, v, der, v, der};
      for (int k = 0; k < (id == 4 ? 6 : 4) && !test_cancel; ++k) {
        if (!mueve(rpm, 500)) break;
        rlog("rpm: %5.0f %5.0f %5.0f %5.0f %5.0f %5.0f", rpm_meas[0], rpm_meas[1], rpm_meas[2], rpm_meas[3], rpm_meas[4], rpm_meas[5]);
      }
    }
    paro();
  }
  rlog(test_cancel ? "Prueba cancelada" : "Fin de la prueba");
  test_cancel = false;
  test_id = 0;
  vTaskDelete(nullptr);
}

// ---------------------------------------------------------------- WebSocket: mensajes del control
static bool jstr(const char* js, const char* key, char* out, size_t cap) {
  char pat[16];
  snprintf(pat, sizeof(pat), "\"%s\"", key);
  const char* p = strstr(js, pat);
  if (!p) return false;
  p = strchr(p + strlen(pat), ':');
  if (!p) return false;
  p = strchr(p, '"');
  if (!p) return false;
  const char* q = strchr(++p, '"');
  if (!q || (size_t)(q - p) >= cap) return false;
  memcpy(out, p, q - p);
  out[q - p] = 0;
  return true;
}

static bool jnum(const char* js, const char* key, float* out) {
  char pat[16];
  snprintf(pat, sizeof(pat), "\"%s\"", key);
  const char* p = strstr(js, pat);
  if (!p) return false;
  p = strchr(p + strlen(pat), ':');
  if (!p) return false;
  ++p;
  while (*p == ' ') ++p;
  if (!strncmp(p, "true", 4)) { *out = 1; return true; }
  if (!strncmp(p, "false", 5)) { *out = 0; return true; }
  char* end = nullptr;
  float v = strtof(p, &end);
  if (end == p) return false;
  *out = v;
  return true;
}

static void mensaje(const char* js) {
  char t[12];
  if (!jstr(js, "t", t, sizeof(t))) return;
  float a = 0, b = 0;
  if (!strcmp(t, "drive")) {
    if (test_id || !armado) return;
    jnum(js, "l", &a);
    jnum(js, "r", &b);
    set_tank((int)lroundf(a), (int)lroundf(b));
  } else if (!strcmp(t, "enable")) {
    if (test_id) return;
    jnum(js, "on", &a);
    if (a != 0) {
      armado = true;
      set_tank(0, 0);
    } else {
      paro();
    }
  } else if (!strcmp(t, "stop")) {
    if (test_id) test_cancel = true;
    paro();
  } else if (!strcmp(t, "servo")) {
    if (jnum(js, "n", &a) && jnum(js, "deg", &b) && a >= 1 && a <= 8) servo((int)a, (int)b);
  } else if (!strcmp(t, "test")) {
    char name[12];
    if (test_id || !jstr(js, "name", name, sizeof(name))) return;
    for (int i = 1; i <= 5; ++i) {
      if (!strcmp(name, TEST_NAMES[i])) {
        paro();
        test_cancel = false;
        test_id = i;
        xTaskCreatePinnedToCore(test_task, "prueba", 4096, nullptr, 1, nullptr, 0);
        return;
      }
    }
    rlog("Prueba desconocida");
  } else if (!strcmp(t, "cancel")) {
    if (test_id) test_cancel = true;
  }
}

static esp_err_t ws_handler(httpd_req_t* req) {
  if (req->method == HTTP_GET) return ESP_OK;          // saludo del WebSocket
  uint8_t buf[200];
  httpd_ws_frame_t f = {};
  f.payload = buf;
  esp_err_t r = httpd_ws_recv_frame(req, &f, sizeof(buf) - 1);
  if (r != ESP_OK) return r;
  if (f.type == HTTPD_WS_TYPE_TEXT) {
    buf[f.len] = 0;
    mensaje((const char*)buf);
  }
  return ESP_OK;
}

// ---------------------------------------------------------------- pagina web del control
static esp_err_t web_index(httpd_req_t* req) {
  httpd_resp_set_type(req, "text/html; charset=utf-8");
  httpd_resp_set_hdr(req, "Content-Encoding", "gzip");
  httpd_resp_set_hdr(req, "Cache-Control", "no-cache");
  return httpd_resp_send(req, (const char*)index_html_gz, index_html_gz_len);
}

static esp_err_t web_js(httpd_req_t* req) {
  httpd_resp_set_type(req, "application/javascript");
  httpd_resp_set_hdr(req, "Content-Encoding", "gzip");
  httpd_resp_set_hdr(req, "Cache-Control", "max-age=86400");
  return httpd_resp_send(req, (const char*)app_js_gz, app_js_gz_len);
}

static esp_err_t web_404(httpd_req_t* req) {
  httpd_resp_set_status(req, "404 Not Found");
  return httpd_resp_send(req, "", 0);
}

static void servidores() {
  httpd_config_t c = HTTPD_DEFAULT_CONFIG();
  c.server_port = 80;
  c.ctrl_port = 32768;
  c.stack_size = 8192;
  c.uri_match_fn = httpd_uri_match_wildcard;
  c.max_open_sockets = 4;
  c.lru_purge_enable = true;
  if (httpd_start(&web_srv, &c) == ESP_OK) {
    httpd_uri_t u1 = {"/", HTTP_GET, web_index, nullptr, false, false, nullptr};
    httpd_uri_t u2 = {"/_expo/*", HTTP_GET, web_js, nullptr, false, false, nullptr};
    httpd_uri_t u3 = {"/*", HTTP_GET, web_404, nullptr, false, false, nullptr};
    httpd_register_uri_handler(web_srv, &u1);
    httpd_register_uri_handler(web_srv, &u2);
    httpd_register_uri_handler(web_srv, &u3);
  }
  httpd_config_t w = HTTPD_DEFAULT_CONFIG();
  w.server_port = cfg::WS_PORT;
  w.ctrl_port = 32769;
  w.stack_size = 8192;
  w.max_open_sockets = 4;
  w.lru_purge_enable = true;
  if (httpd_start(&ws_srv, &w) == ESP_OK) {
    httpd_uri_t u = {"/", HTTP_GET, ws_handler, nullptr, true, false, nullptr};
    httpd_register_uri_handler(ws_srv, &u);
  }
}

// ---------------------------------------------------------------- arranque y lazo
void setup() {
  pinMode(PIN_MOTOR_EN, OUTPUT);
  digitalWrite(PIN_MOTOR_EN, LOW);
  for (int i = 0; i < 6; ++i) {
    pwm_attach(MOTOR_PINS[i][0], 2 * i, cfg::PWM_FREQ, cfg::PWM_BITS);
    pwm_attach(MOTOR_PINS[i][1], 2 * i + 1, cfg::PWM_FREQ, cfg::PWM_BITS);
    pinMode(ENC_PINS[i], INPUT);
    attachInterruptArg(digitalPinToInterrupt(ENC_PINS[i]), enc_isr, (void*)(intptr_t)i, RISING);
  }
  apply_outputs();
  uart_mx = xSemaphoreCreateMutex();
  Serial2.begin(cfg::BAUD, SERIAL_8N1, PIN_UART_RX, PIN_UART_TX);
  WiFi.mode(WIFI_AP);
  WiFi.softAP(ROVER_SSID, ROVER_PASS, 6, 0, 4);
  WiFi.setSleep(false);
  servidores();
  last_ctrl_ms = last_state_ms = millis();
}

void loop() {
  uint32_t now = millis();
  // voltaje de bateria que manda la ESP32-B: "B mv bandera"
  while (Serial2.available()) {
    if (reader.feed((char)Serial2.read())) {
      proto::Message m;
      if (proto::parse(reader.line(), m) && !strcmp(m.cmd, "B") && m.nargs >= 1) {
        bat_mv = (uint32_t)m.args[0];
        bat_ms = now;
        bat_ok_once = true;
      }
    }
  }
  // orden vigente -> habilitado; orden caducada -> todo a cero
  bool vigente = armado && cmd_valida && (now - cmd_ms) < cfg::DRIVE_TIMEOUT_MS;
  if (vigente && !enabled) enable_all(now);
  if (!vigente && enabled) {
    disable_all();
    cmd_valida = false;
  }
  if (now - last_ctrl_ms >= cfg::CONTROL_MS) {
    uint32_t dt = now - last_ctrl_ms;
    last_ctrl_ms = now;
    for (int i = 0; i < 6; ++i) {
      noInterrupts();
      uint32_t p = enc_pulses[i];
      interrupts();
      uint32_t d = p - last_pulses[i];
      last_pulses[i] = p;
      position[i] += (output[i] < 0) ? -(int32_t)d : (int32_t)d;
      pps[i] = d * 1000u / (dt ? dt : 1);
      win[i][win_i] = (uint16_t)d;
      uint32_t sum = 0;
      for (int k = 0; k < cfg::SPEED_WIN; ++k) sum += win[i][k];
      float mag = motor::pps_to_rpm(sum * 1000.0f / (cfg::SPEED_WIN * (dt ? dt : 1)));
      rpm_meas[i] = output[i] < 0 ? -mag : mag;
      bool blocked = stalled_mask & (1 << i);
      if (!enabled) {
        output[i] = 0;
      } else {
        float tgt = blocked ? 0.0f : (float)cmd_rpm[i];
        float step = motor::RPM_ACCEL_PER_S * dt / 1000.0f;
        if (tgt > rpm_ref[i] + step) rpm_ref[i] += step;
        else if (tgt < rpm_ref[i] - step) rpm_ref[i] -= step;
        else rpm_ref[i] = tgt;
        int u = pid[i].update(rpm_ref[i], rpm_meas[i], dt / 1000.0f);
        output[i] = motor::ramp(output[i], u, 4 * cfg::RAMP_STEP);
        if (stall[i].update(output[i], pps[i], now)) {
          stalled_mask |= (1 << i);
          output[i] = 0;
        }
      }
    }
    win_i = (win_i + 1) % cfg::SPEED_WIN;
    apply_outputs();
  }
  if (now - last_state_ms >= cfg::STATE_MS) {
    last_state_ms = now;
    send_state();
  }
  delay(1);
}
