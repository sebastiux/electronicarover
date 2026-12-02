// Prueba en PC del control de velocidad (motor_logic.h) contra un modelo simple del Pololu 37D 30:1.
#include <cstdio>
#include <cmath>
#include "motor_logic.h"

// Motor: velocidad de equilibrio proporcional al comando menos una zona muerta, constante de tiempo de 60 ms.
struct Modelo {
  float rpm = 0, ganancia, zona, carga;
  Modelo(float g, float z, float c) : ganancia(g), zona(z), carga(c) {}
  void paso(int cmd, float dt) {
    float a = std::fabs((float)cmd) - zona;
    float eq = a > 0 ? a * ganancia : 0;
    eq = (cmd < 0 ? -eq : eq) - (rpm > 0 ? carga : rpm < 0 ? -carga : 0);
    rpm += (eq - rpm) * dt / 0.06f;
  }
};

static int fallas = 0;
static void check(bool ok, const char* txt) {
  printf("  [%s] %s\n", ok ? "OK" : "FALLA", txt);
  if (!ok) ++fallas;
}

int main() {
  printf("== Control de velocidad (PI + adelanto)\n");
  const float dt = 0.01f;
  // 3 motores distintos: nominal, flojo con mas zona muerta y con carga
  Modelo m[3] = {Modelo(0.30f, 60, 0), Modelo(0.24f, 140, 0), Modelo(0.30f, 60, 40)};
  for (int k = 0; k < 3; ++k) {
    motor::SpeedPI pi;
    float pico = 0;
    int u = 0;
    for (int n = 0; n < 300; ++n) {
      float medida = std::round(m[k].rpm / 2.5f) * 2.5f;      // cuantizacion de la medida
      u = pi.update(150, medida, dt);
      m[k].paso(u, dt);
      if (m[k].rpm > pico) pico = m[k].rpm;
    }
    char t[96];
    snprintf(t, sizeof t, "motor %d llega a 150 rpm en 3 s (queda en %.1f)", k + 1, m[k].rpm);
    check(std::fabs(m[k].rpm - 150) < 4, t);
    snprintf(t, sizeof t, "motor %d sin sobrepaso de mas del 15 %% (pico %.1f)", k + 1, pico);
    check(pico < 172.5f, t);
  }
  {
    motor::SpeedPI pi;
    Modelo mm(0.30f, 60, 0);
    for (int n = 0; n < 200; ++n) mm.paso(pi.update(-120, mm.rpm, dt), dt);
    check(std::fabs(mm.rpm + 120) < 4, "tambien regula en reversa (-120 rpm)");
    check(pi.update(0, mm.rpm, dt) == 0, "consigna 0 = salida 0 de inmediato");
  }
  {
    motor::SpeedPI pi;                    // rueda bloqueada: satura sin desbordarse
    int u = 0;
    for (int n = 0; n < 500; ++n) u = pi.update(200, 0, dt);
    check(u == 1000, "bloqueado: la salida satura en 1000");
    Modelo mm(0.30f, 60, 0);
    float pico = 0;
    for (int n = 0; n < 300; ++n) { mm.paso(pi.update(100, mm.rpm, dt), dt); if (mm.rpm > pico) pico = mm.rpm; }
    check(std::fabs(mm.rpm - 100) < 4 && pico < 330, "al liberarse vuelve a 100 rpm (anti-windup)");
  }
  check(motor::clamp_rpm(999) == motor::RPM_MAX && motor::clamp_rpm(-999) == -motor::RPM_MAX, "la consigna se limita a +-RPM_MAX");
  check(std::fabs(motor::pps_to_rpm(480) - 60) < 0.01f, "480 pulsos/s = 60 rpm de la rueda (30:1)");
  printf("\nRESULTADO PID: %d FALLAS\n", fallas);
  return fallas ? 1 : 0;
}
