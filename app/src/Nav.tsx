import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, Pressable, StyleSheet, Text as RNText, type TextProps, useWindowDimensions, View } from 'react-native';
import { Joystick } from './Joystick';
import type { Link, RoverState } from './useRover';

// Para la trayectoria ESTIMADA (odometria con las rpm medidas). Ajusta a tu rover:
const DIAM_RUEDA = 0.12; // m
const ANCHO_VIA = 0.3; // m entre ruedas izquierdas y derechas
const N = '#00e5ff'; // neon
const N2 = '#7c4dff';
const BG = '#03070d';
const MODOS = [
  { id: 'ECO', rpm: 60 },
  { id: 'CRUCERO', rpm: 130 },
  { id: 'TURBO', rpm: 270 },
];

type Props = {
  link: Link;
  diag: string;
  state: RoverState | null;
  armado: boolean;
  limite: number;
  cmd: { l: number; r: number };
  onArma: (on: boolean) => void;
  onParo: () => void;
  onLimite: (rpm: number) => void;
  onStick: (x: number, y: number) => void;
};

type P = { x: number; y: number };

// el tamano de letra del sistema no descuadra el tablero
const Text = (p: TextProps) => <RNText allowFontScaling={false} {...p} />;

export function Nav({ link, diag, state, armado, limite, cmd, onArma, onParo, onLimite, onStick }: Props) {
  const { height: alto, width: ancho } = useWindowDimensions();
  const chico = alto < 720; // pantallas bajas: todo mas compacto para que el joystick siempre quepa
  const [hMando, setHMando] = useState(240);
  const joy = Math.max(120, Math.min(230, hMando - 16, ancho - 170));
  const a = state?.a;
  const rpm = a?.ok ? a.rpm : [0, 0, 0, 0, 0, 0];
  const izq = (rpm[0] + rpm[2] + rpm[4]) / 3;
  const der = (rpm[1] + rpm[3] + rpm[5]) / 3;
  const vel = ((izq + der) / 2 / 60) * Math.PI * DIAM_RUEDA; // m/s
  const volt = state?.b.ok && state.b.mv != null ? state.b.mv / 1000 : null;
  const bat = volt == null ? 0 : Math.max(0, Math.min(1, (volt - 9.6) / (12.6 - 9.6))); // 3S: 9.6..12.6 V

  // ---- animaciones: barrido del radar y pulso del anillo
  const giro = useRef(new Animated.Value(0)).current;
  const pulso = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const g = Animated.loop(Animated.timing(giro, { toValue: 1, duration: 4000, easing: Easing.linear, useNativeDriver: true }));
    const p = Animated.loop(
      Animated.sequence([
        Animated.timing(pulso, { toValue: 1, duration: 900, useNativeDriver: true }),
        Animated.timing(pulso, { toValue: 0, duration: 900, useNativeDriver: true }),
      ]),
    );
    g.start();
    p.start();
    return () => {
      g.stop();
      p.stop();
    };
  }, [giro, pulso]);

  // ---- odometria estimada: se integra cada estado que llega (5 Hz)
  const pose = useRef({ x: 0, y: 0, th: 0, t: 0, dist: 0 });
  const [rastro, setRastro] = useState<P[]>([{ x: 0, y: 0 }]);
  const [, pinta] = useState(0);
  useEffect(() => {
    const p = pose.current;
    const now = Date.now();
    const dt = p.t ? Math.min(0.5, (now - p.t) / 1000) : 0;
    p.t = now;
    if (!a?.ok || dt === 0) return;
    const k = (Math.PI * DIAM_RUEDA) / 60;
    const vl = izq * k;
    const vr = der * k;
    const v = (vl + vr) / 2;
    if (Math.abs(vl) < 0.003 && Math.abs(vr) < 0.003) return;
    p.th += ((vl - vr) / ANCHO_VIA) * dt; // + = giro a la derecha
    p.x += v * Math.sin(p.th) * dt;
    p.y += v * Math.cos(p.th) * dt;
    p.dist += Math.abs(v) * dt;
    setRastro((r) => {
      const u = r[r.length - 1];
      return Math.hypot(p.x - u.x, p.y - u.y) > 0.04 ? [...r.slice(-159), { x: p.x, y: p.y }] : r;
    });
    pinta((n) => n + 1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);
  const reinicia = () => {
    pose.current = { x: 0, y: 0, th: 0, t: 0, dist: 0 };
    setRastro([{ x: 0, y: 0 }]);
  };

  // ---- mapa: escala para que quepa todo el rastro (minimo 1 m de radio)
  const MAPA = chico ? 104 : 190;
  const alcance = Math.max(1, ...rastro.map((q) => Math.max(Math.abs(q.x), Math.abs(q.y))), Math.abs(pose.current.x), Math.abs(pose.current.y)) * 1.15;
  const px = (q: P) => ({ left: MAPA / 2 + (q.x / alcance) * (MAPA / 2), top: MAPA / 2 - (q.y / alcance) * (MAPA / 2) });
  const yo = px(pose.current);
  const rumbo = (((pose.current.th * 180) / Math.PI) % 360 + 360) % 360;

  const col = link === 'conectado' ? (a?.ok ? N : '#ffab00') : '#ff1744';
  return (
    <View style={st.root}>
      {/* rejilla de fondo */}
      {Array.from({ length: 9 }, (_x, i) => (
        <View key={'h' + i} pointerEvents="none" style={[st.rej, { top: `${(i + 1) * 10}%`, left: 0, right: 0, height: 1 }]} />
      ))}
      {Array.from({ length: 5 }, (_x, i) => (
        <View key={'v' + i} pointerEvents="none" style={[st.rej, { left: `${(i + 1) * 16.6}%`, top: 0, bottom: 0, width: 1 }]} />
      ))}

      {/* ---------------- barra superior */}
      <View style={st.top}>
        <View>
          <Text style={[st.mini, { color: col }]}>● {link === 'conectado' ? (a?.ok ? 'ENLACE ACTIVO' : 'SIN ESP32-A') : link.toUpperCase()}</Text>
          <Text style={st.mini}>{state?.sim ? 'SIMULACIÓN' : 'NAVEGACIÓN'}</Text>
        </View>
        <View style={{ flex: 1 }} />
        <View style={{ alignItems: 'flex-end' }}>
          <Text style={st.mini}>BATERÍA {volt == null ? '—' : volt.toFixed(1) + ' V'}</Text>
          <View style={st.batRiel}>
            <View style={[st.batLleno, { width: `${bat * 100}%`, backgroundColor: bat < 0.25 ? '#ff1744' : N }]} />
          </View>
        </View>
      </View>

      {link !== 'conectado' && (
        <View style={st.aviso}>
          <Text style={st.avisoTxt}>BUSCANDO AL ROVER…</Text>
          {!chico && (
            <Text style={[st.mini, { textAlign: 'center', marginTop: 4 }]}>
              Conéctate al WiFi “Rover” y apaga los datos móviles.{'\n'}Se conecta solo, no cierres la app.
            </Text>
          )}
          {!!diag && <Text style={{ color: '#ff8a80', fontSize: 10, textAlign: 'center', marginTop: 6 }}>{diag}</Text>}
        </View>
      )}

      {/* ---------------- velocidad + mapa */}
      <View style={st.medio}>
        <View style={st.velBox}>
          <Text style={[st.velNum, chico && { fontSize: 34 }]}>{Math.abs(vel).toFixed(2)}</Text>
          <Text style={st.mini}>m/s {vel < -0.01 ? '· REVERSA' : ''}</Text>
          <View style={chico ? { flexDirection: 'row', gap: 10, marginTop: 2 } : { marginTop: 10 }}>
            {[
              [Math.abs((izq + der) / 2).toFixed(0), 'rpm'],
              [rumbo.toFixed(0) + '°', 'rumbo'],
              [pose.current.dist.toFixed(1), 'm'],
            ].map(([v, u]) => (
              <Text key={u} style={[st.dato, chico && { fontSize: 14 }]}>
                {v} <Text style={st.mini}>{u}</Text>
              </Text>
            ))}
          </View>
        </View>

        <Pressable onLongPress={reinicia} style={[st.mapa, { width: MAPA, height: MAPA, borderRadius: MAPA / 2 }]}>
          <View style={[st.aro, { width: MAPA * 0.66, height: MAPA * 0.66, borderRadius: MAPA }]} />
          <View style={[st.aro, { width: MAPA * 0.33, height: MAPA * 0.33, borderRadius: MAPA }]} />
          <Animated.View
            pointerEvents="none"
            style={[st.barrido, { height: MAPA / 2, transform: [{ translateY: MAPA / 4 }, { rotate: giro.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] }) }, { translateY: -MAPA / 4 }] }]}
          />
          {rastro.map((q, i) => (
            <View key={i} pointerEvents="none" style={[st.pto, px(q), { opacity: 0.25 + (0.75 * i) / rastro.length }]} />
          ))}
          <View pointerEvents="none" style={[st.yo, { left: yo.left - 7, top: yo.top - 9, transform: [{ rotate: `${rumbo}deg` }] }]} />
          <Text style={st.escala}>{alcance.toFixed(1)} m{chico ? '' : ' · mantén para reiniciar'}</Text>
        </Pressable>
      </View>

      {/* ---------------- ruedas */}
      <View style={[st.ruedas, chico && { marginTop: 4, marginBottom: 2 }]}>
        {[0, 1].map((lado) => (
          <View key={lado} style={{ flex: 1, gap: chico ? 1 : 4 }}>
            {[0, 2, 4].map((f) => {
              const i = f + lado;
              const bloq = !!a && (a.bloq & (1 << i)) !== 0;
              const frac = Math.min(1, Math.abs(rpm[i]) / Math.max(20, limite));
              const c = bloq ? '#ff1744' : rpm[i] < 0 ? N2 : N;
              return (
                <View key={i} style={[st.fila, lado === 0 && { flexDirection: 'row-reverse' }]}>
                  <Text style={[st.mini, { width: 22, textAlign: 'center', color: c }]}>M{i + 1}</Text>
                  <View style={[st.barra, lado === 0 && { alignItems: 'flex-end' }]}>
                    <View style={{ width: `${frac * 100}%`, height: '100%', backgroundColor: c, shadowColor: c, elevation: 4 }} />
                  </View>
                  <Text style={[st.mini, { width: 34, textAlign: lado === 0 ? 'left' : 'right', color: '#cfe9ff' }]}>{bloq ? 'BLOQ' : rpm[i].toFixed(0)}</Text>
                </View>
              );
            })}
          </View>
        ))}
      </View>
      {!chico && <Text style={[st.mini, { textAlign: 'center' }]}>ORDEN  IZQ {cmd.l}  ·  DER {cmd.r}  rpm</Text>}

      {/* ---------------- modos */}
      <View style={[st.fila, { paddingHorizontal: 14, marginTop: chico ? 2 : 8 }]}>
        {MODOS.map((m) => {
          const on = limite === m.rpm;
          return (
            <Pressable key={m.id} onPress={() => onLimite(m.rpm)} style={[st.modo, chico && { paddingVertical: 3 }, on && { borderColor: N, backgroundColor: 'rgba(0,229,255,0.14)' }]}>
              <Text style={[st.modoTxt, on && { color: N }]}>{m.id}</Text>
              {!chico && <Text style={st.mini}>{m.rpm} rpm</Text>}
            </Pressable>
          );
        })}
      </View>

      {/* ---------------- mando */}
      <View style={st.mando} onLayout={(e) => setHMando(e.nativeEvent.layout.height)}>
        <Pressable
          onPress={() => onArma(!armado)}
          disabled={link !== 'conectado' || !a?.ok || !!state?.test}
          style={[st.lat, { borderColor: armado ? '#00e676' : N, opacity: link === 'conectado' && a?.ok ? 1 : 0.35 }]}
        >
          <Text style={[st.latTxt, { color: armado ? '#00e676' : N }]}>{armado ? 'ACTIVO' : 'ARMAR'}</Text>
        </Pressable>
        <View style={{ alignItems: 'center', justifyContent: 'center' }}>
          <Animated.View
            pointerEvents="none"
            style={[st.halo, { width: joy + 18, height: joy + 18, borderRadius: joy }, { opacity: armado ? pulso.interpolate({ inputRange: [0, 1], outputRange: [0.15, 0.6] }) : 0.08, transform: [{ scale: pulso.interpolate({ inputRange: [0, 1], outputRange: [1, 1.08] }) }] }]}
          />
          <Joystick size={joy} disabled={!armado} onMove={onStick} color={N} />
        </View>
        <Pressable onPress={onParo} style={[st.lat, { borderColor: '#ff1744', backgroundColor: 'rgba(255,23,68,0.18)' }]}>
          <Text style={[st.latTxt, { color: '#ff1744' }]}>PARO</Text>
        </Pressable>
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: BG },
  rej: { position: 'absolute', backgroundColor: 'rgba(0,229,255,0.06)' },
  aviso: { marginHorizontal: 14, marginTop: 4, padding: 5, borderWidth: 1, borderColor: '#ffab00', backgroundColor: 'rgba(255,171,0,0.08)' },
  avisoTxt: { color: '#ffab00', fontWeight: '800', letterSpacing: 3, textAlign: 'center' },
  top: { flexDirection: 'row', paddingHorizontal: 14, paddingTop: 6 },
  mini: { color: '#5f8aa3', fontSize: 10, letterSpacing: 1.5, fontWeight: '700' },
  batRiel: { width: 90, height: 6, borderWidth: 1, borderColor: N, marginTop: 4 },
  batLleno: { height: '100%' },
  medio: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, marginTop: 6 },
  velBox: { flex: 1 },
  velNum: { color: N, fontSize: 54, fontWeight: '200', fontVariant: ['tabular-nums'], textShadowColor: N, textShadowRadius: 14 },
  dato: { color: '#cfe9ff', fontSize: 18, fontWeight: '300', fontVariant: ['tabular-nums'] },
  mapa: { borderWidth: 1, borderColor: N, backgroundColor: 'rgba(0,229,255,0.04)', alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  aro: { position: 'absolute', borderWidth: 1, borderColor: 'rgba(0,229,255,0.25)' },
  barrido: { position: 'absolute', top: 0, width: 2, backgroundColor: 'rgba(0,229,255,0.45)' },
  pto: { position: 'absolute', width: 3, height: 3, borderRadius: 2, backgroundColor: N, marginLeft: -1.5, marginTop: -1.5 },
  yo: {
    position: 'absolute',
    width: 0,
    height: 0,
    borderLeftWidth: 7,
    borderRightWidth: 7,
    borderBottomWidth: 18,
    borderLeftColor: 'transparent',
    borderRightColor: 'transparent',
    borderBottomColor: '#ffffff',
  },
  escala: { position: 'absolute', bottom: 10, color: '#5f8aa3', fontSize: 8, letterSpacing: 1 },
  ruedas: { flexDirection: 'row', gap: 10, paddingHorizontal: 14, marginTop: 10, marginBottom: 6 },
  fila: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  barra: { flex: 1, height: 8, backgroundColor: 'rgba(0,229,255,0.08)', borderWidth: 1, borderColor: 'rgba(0,229,255,0.25)' },
  modo: { flex: 1, borderWidth: 1, borderColor: 'rgba(0,229,255,0.25)', paddingVertical: 7, alignItems: 'center', transform: [{ skewX: '-10deg' }] },
  modoTxt: { color: '#5f8aa3', fontWeight: '800', letterSpacing: 2, fontSize: 12 },
  mando: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', paddingHorizontal: 8 },
  lat: { width: 60, height: 60, borderRadius: 30, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  latTxt: { fontWeight: '800', fontSize: 12, letterSpacing: 1.5 },
  halo: { position: 'absolute', borderWidth: 3, borderColor: N },
});
