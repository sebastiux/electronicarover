// motor_logic.h - Logica de control independiente del hardware (testeable en PC)
#pragma once
#include <stdint.h>

namespace motor {

constexpr int CMD_MAX = 1000;

// Rampa de aceleracion: limita el cambio por paso para no exigir picos de
// corriente al L298N (el Pololu 37D pide hasta 5.5 A al arrancar).
inline int ramp(int current, int target, int max_step) {
  if (target > current + max_step) return current + max_step;
  if (target < current - max_step) return current - max_step;
  return target;
}

inline int clamp_cmd(long v) {
  if (v > CMD_MAX) return CMD_MAX;
  if (v < -CMD_MAX) return -CMD_MAX;
  return (int)v;
}

// Deteccion de bloqueo: PWM alto sin pulsos de encoder durante stall_ms.
class StallDetector {
 public:
  StallDetector(int min_cmd = 350, uint32_t stall_ms = 600, uint32_t min_pps = 20)
      : min_cmd_(min_cmd), stall_ms_(stall_ms), min_pps_(min_pps) {}
  // Devuelve true si el motor esta bloqueado.
  bool update(int cmd, uint32_t pps, uint32_t now_ms) {
    int a = cmd < 0 ? -cmd : cmd;
    if (a < min_cmd_ || pps >= min_pps_) {
      since_ = now_ms;
      return false;
    }
    return (now_ms - since_) >= stall_ms_;
  }
  void reset(uint32_t now_ms) { since_ = now_ms; }

 private:
  int min_cmd_;
  uint32_t stall_ms_, min_pps_;
  uint32_t since_ = 0;
};

// ---------------------------------------------------------------------------
// Control de velocidad en lazo cerrado (un controlador por motor).
//
// Pololu 37D 30:1 con encoder de 64 CPR: aqui solo se cuenta el flanco de subida del canal A,
// es decir 16 pulsos por vuelta del motor y 16 x 30 = 480 pulsos por vuelta de la rueda.
// Sin carga a 12 V da ~330 rpm; tras la caida del L298N (~2 V) quedan ~270 rpm utiles.
//
// Ley de control: adelanto (feed-forward) + PI con anti-windup.
//   cmd = KFF * ref + KP * e + KI * integral(e)        e = ref - medida   (rpm)
// El adelanto pone de inmediato el PWM que corresponde a esa velocidad; el PI solo corrige la
// diferencia entre motores, la carga y la bateria. No lleva termino derivativo: con un solo canal
// la velocidad medida viene cuantizada y la derivada solo meteria ruido.
constexpr int PULSES_PER_REV = 480;      // por vuelta de la rueda (30:1, canal A, flanco de subida)
constexpr int RPM_MAX = 270;             // consigna maxima aceptada
constexpr int RPM_ACCEL_PER_S = 500;     // rampa de la consigna

inline int clamp_rpm(long v) {
  if (v > RPM_MAX) return RPM_MAX;
  if (v < -RPM_MAX) return -RPM_MAX;
  return (int)v;
}

// pulsos/s -> rpm de la rueda
inline float pps_to_rpm(float pps) { return pps * 60.0f / PULSES_PER_REV; }

class SpeedPI {
 public:
  SpeedPI(float kff = 3.3f, float kp = 2.0f, float ki = 12.0f) : kff_(kff), kp_(kp), ki_(ki) {}
  void reset() { integ_ = 0; }
  // ref y medida en rpm con signo; dt en segundos. Devuelve el comando -1000..1000.
  int update(float ref, float meas, float dt) {
    if (ref == 0.0f) {                    // parado: sin PWM y sin memoria
      integ_ = 0;
      return 0;
    }
    float e = ref - meas;
    float u = kff_ * ref + kp_ * e + integ_;
    float du = ki_ * e * dt;
    // anti-windup: solo integra si la salida no esta saturada o si el error la saca de ahi
    if ((u < CMD_MAX && u > -CMD_MAX) || (u >= CMD_MAX && du < 0) || (u <= -CMD_MAX && du > 0)) {
      integ_ += du;
      u += du;
    }
    // nunca empuja en contra del sentido pedido: con un solo canal no se conoce el sentido real
    if (ref > 0 && u < 0) u = 0;
    if (ref < 0 && u > 0) u = 0;
    return clamp_cmd((long)u);
  }

 private:
  float kff_, kp_, ki_;
  float integ_ = 0;
};

// Salida hacia el L298N (modo "sign-magnitude" con EN fijo en HIGH):
//   v > 0 : IN_A = PWM, IN_B = 0      v < 0 : IN_A = 0, IN_B = PWM
//   v = 0 : IN_A = IN_B = 0  (freno rapido del L298N)
struct Drive {
  uint32_t duty_a;
  uint32_t duty_b;
};
inline Drive drive(int v, uint32_t duty_max) {
  uint32_t mag = (uint32_t)(v < 0 ? -v : v) * duty_max / CMD_MAX;
  if (v > 0) return {mag, 0};
  if (v < 0) return {0, mag};
  return {0, 0};
}

}  // namespace motor
