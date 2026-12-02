import { activateKeepAwakeAsync } from 'expo-keep-awake';
import { StatusBar } from 'expo-status-bar';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Platform,
  Pressable,
  ScrollView,
  StatusBar as RNStatusBar,
  StyleSheet,
  Switch,
  Text,
  View,
} from 'react-native';
import { Joystick } from './src/Joystick';
import { Nav } from './src/Nav';
import { Slider } from './src/Slider';
import { C } from './src/theme';
import { useRover } from './src/useRover';

// La app busca sola a la Raspberry: su direccion fija como punto de acceso WiFi y, de respaldo, su nombre
const HOSTS =
  Platform.OS === 'web' && typeof window !== 'undefined' && window.location?.hostname
    ? [`${window.location.hostname}:8765`] // pagina servida por la propia Raspberry
    : ['10.42.0.1:8765', '10.42.0.1:8765', 'marico-rasp.local:8765'];
const RPM_MAX = 270;
type Tab = 'nav' | 'control' | 'servos' | 'pruebas';

const PRUEBAS: { id: string; titulo: string; nota: string; mueve: boolean }[] = [
  { id: 'com', titulo: '1 · Comunicación', nota: 'Pregunta a las 2 ESP32. No mueve nada.', mueve: false },
  { id: 'servos', titulo: '2 · Servos', nota: 'Cada servo: 90°, 45°, 135°, 90°.', mueve: true },
  { id: 'motores', titulo: '3 · Motores uno por uno', nota: 'Con las RUEDAS AL AIRE. 60 rpm adelante y atrás.', mueve: true },
  { id: 'avanza', titulo: '4 · Avanzar', nota: '80 rpm durante 3 s. Deja espacio libre.', mueve: true },
  { id: 'gira', titulo: '5 · Girar', nota: 'Gira sobre su eje a 60 rpm durante 2 s.', mueve: true },
];

export default function App() {
  useEffect(() => {
    // la pantalla no se apaga mientras manejas (en el navegador no siempre se puede: se ignora)
    activateKeepAwakeAsync().catch(() => {});
  }, []);
  const [tab, setTab] = useState<Tab>('nav');
  const { link, state, logs, send, clearLogs, diag } = useRover(HOSTS);

  // ---- conduccion: mientras "Motores" esta encendido se manda drive 10 veces por segundo
  const [armado, setArmado] = useState(false);
  const [limite, setLimite] = useState(130);
  const [arrastrando, setArrastrando] = useState(false);
  const stick = useRef({ x: 0, y: 0 });
  const limRef = useRef(limite);
  limRef.current = limite;
  const [cmd, setCmd] = useState({ l: 0, r: 0 });

  useEffect(() => {
    if (link !== 'conectado') setArmado(false);
  }, [link]);

  useEffect(() => {
    if (!armado) return;
    const id = setInterval(() => {
      const { x, y } = stick.current;
      const g = x * 0.6; // giro mas suave que el avance
      const m = Math.max(1, Math.abs(y) + Math.abs(g));
      const l = Math.round(((y + g) / m) * limRef.current);
      const r = Math.round(((y - g) / m) * limRef.current);
      send({ t: 'drive', l, r });
      setCmd((c) => (c.l === l && c.r === r ? c : { l, r }));
    }, 100);
    return () => clearInterval(id);
  }, [armado, send]);

  const arma = useCallback(
    (on: boolean) => {
      stick.current = { x: 0, y: 0 };
      setCmd({ l: 0, r: 0 });
      setArmado(on);
      send({ t: 'enable', on });
    },
    [send],
  );

  const paro = useCallback(() => {
    stick.current = { x: 0, y: 0 };
    setArmado(false);
    setCmd({ l: 0, r: 0 });
    send({ t: 'stop' });
  }, [send]);

  // ---- servos
  const [ang, setAng] = useState<number[]>(Array(8).fill(90));
  const tServo = useRef(0);
  const ponServo = (i: number, deg: number, forzar = false) => {
    setAng((a) => a.map((v, k) => (k === i ? deg : v)));
    const now = Date.now();
    if (forzar || now - tServo.current > 80) {
      tServo.current = now;
      send({ t: 'servo', n: i + 1, deg });
    }
  };

  // ---- pruebas
  const logRef = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const enPrueba = state?.test ?? null;

  const a = state?.a;
  const b = state?.b;
  const volt = b?.ok && b.mv != null ? (b.mv / 1000).toFixed(2) + ' V' : '—';
  const colLink = link === 'conectado' ? C.ok : link === 'conectando' ? C.warn : C.bad;

  return (
    <View style={st.root}>
      <StatusBar style="light" />

      {tab === 'nav' ? (
        <Nav
          link={link}
          diag={diag}
          state={state}
          armado={armado}
          limite={limite}
          cmd={cmd}
          onArma={arma}
          onParo={paro}
          onLimite={setLimite}
          onStick={(x, y) => {
            stick.current = { x, y };
          }}
        />
      ) : (
        <>
      {/* ------------------------------------------------ encabezado */}
      <View style={st.head}>
        <View style={st.fila}>
          <View style={[st.punto, { backgroundColor: colLink }]} />
          <Text style={st.titulo}>Rover</Text>
          <Text style={st.dim}> {link}{state?.sim ? ' · SIMULADO' : ''}</Text>
          <View style={{ flex: 1 }} />
          <Chip txt="ESP32-A" ok={!!a?.ok} />
          <Chip txt="ESP32-B" ok={!!b?.ok} />
          <Text style={[st.volt, { color: b?.ok ? C.text : C.dim }]}>{volt}</Text>
        </View>
        {link !== 'conectado' && (
          <Text style={[st.dim, { marginTop: 6 }]}>Conecta el celular al WiFi “Rover” y apaga los datos móviles; la app se conecta sola.</Text>
        )}
      </View>

      {/* ------------------------------------------------ paro siempre visible */}
      <Pressable style={({ pressed }) => [st.paro, pressed && { opacity: 0.7 }]} onPress={paro}>
        <Text style={st.paroTxt}>PARO</Text>
      </Pressable>

        </>
      )}

      {/* ------------------------------------------------ contenido */}
      {tab === 'control' && (
        <ScrollView contentContainerStyle={st.cont} scrollEnabled={!arrastrando}>
          <View style={[st.card, st.fila]}>
            <View style={{ flex: 1 }}>
              <Text style={st.h2}>Motores</Text>
              <Text style={st.dim}>
                {enPrueba ? 'Prueba en curso…' : a?.en ? 'Habilitados' : armado ? 'Habilitando…' : 'Deshabilitados'}
              </Text>
            </View>
            <Switch
              value={armado}
              onValueChange={arma}
              disabled={link !== 'conectado' || !a?.ok || !!enPrueba}
              trackColor={{ true: C.ok, false: C.line }}
            />
          </View>

          <View style={st.card}>
            <View style={st.fila}>
              <Text style={st.h2}>Velocidad máxima</Text>
              <View style={{ flex: 1 }} />
              <Text style={st.num}>{limite} rpm</Text>
            </View>
            <Slider value={limite} min={20} max={RPM_MAX} step={10} onChange={setLimite} />
          </View>

          <Joystick
            disabled={!armado}
            onActive={setArrastrando}
            onMove={(x, y) => {
              stick.current = { x, y };
            }}
          />
          <Text style={[st.dim, { textAlign: 'center', marginVertical: 8 }]}>
            orden: izq {cmd.l} rpm · der {cmd.r} rpm
          </Text>

          <View style={st.card}>
            <Text style={st.h2}>Ruedas (rpm medidas)</Text>
            <View style={st.ruedas}>
              {[0, 2, 4].map((i) => (
                <View key={i} style={st.fila}>
                  <Rueda n={i + 1} rpm={a?.rpm[i]} bloq={!!a && (a.bloq & (1 << i)) !== 0} />
                  <Rueda n={i + 2} rpm={a?.rpm[i + 1]} bloq={!!a && (a.bloq & (1 << (i + 1))) !== 0} />
                </View>
              ))}
            </View>
            <Text style={st.dim}>Izquierda: M1 M3 M5 · Derecha: M2 M4 M6</Text>
            {!!a?.err && <Text style={st.err}>{a.err}</Text>}
          </View>
        </ScrollView>
      )}

      {tab === 'servos' && (
        <ScrollView contentContainerStyle={st.cont}>
          {!b?.ok && <Text style={st.err}>Sin respuesta de la ESP32-B{b?.err ? ': ' + b.err : ''}</Text>}
          {ang.map((v, i) => (
            <View key={i} style={st.card}>
              <View style={st.fila}>
                <Text style={st.h2}>Servo {i + 1}</Text>
                <View style={{ flex: 1 }} />
                <Text style={st.num}>{v}°</Text>
              </View>
              <Slider value={v} min={0} max={180} onChange={(d) => ponServo(i, d)} />
              <View style={st.fila}>
                {[0, 45, 90, 135, 180].map((d) => (
                  <Pressable key={d} style={st.mini} onPress={() => ponServo(i, d, true)}>
                    <Text style={st.miniTxt}>{d}°</Text>
                  </Pressable>
                ))}
              </View>
            </View>
          ))}
          <Boton txt="Todos a 90°" onPress={() => ang.forEach((_v, i) => ponServo(i, 90, true))} />
        </ScrollView>
      )}

      {tab === 'pruebas' && (
        <View style={[st.cont, { flex: 1 }]}>
          <ScrollView style={{ flexGrow: 0, maxHeight: '55%' }}>
            {PRUEBAS.map((p) => (
              <View key={p.id} style={[st.card, st.fila]}>
                <View style={{ flex: 1 }}>
                  <Text style={st.h2}>{p.titulo}</Text>
                  <Text style={[st.dim, p.mueve && { color: C.warn }]}>{p.nota}</Text>
                </View>
                {enPrueba === p.id ? (
                  <Boton txt="Cancelar" color={C.bad} onPress={() => send({ t: 'cancel' })} />
                ) : (
                  <Boton
                    txt="Iniciar"
                    disabled={link !== 'conectado' || !!enPrueba}
                    onPress={() => {
                      setArmado(false);
                      send({ t: 'test', name: p.id });
                    }}
                  />
                )}
              </View>
            ))}
          </ScrollView>
          <View style={[st.fila, { marginTop: 4 }]}>
            <Text style={st.h2}>Registro</Text>
            <View style={{ flex: 1 }} />
            <Pressable onPress={clearLogs}>
              <Text style={{ color: C.accent }}>Limpiar</Text>
            </Pressable>
          </View>
          <ScrollView
            ref={logRef}
            style={st.log}
            onContentSizeChange={() => logRef.current?.scrollToEnd({ animated: false })}
          >
            {logs.length === 0 && <Text style={st.dim}>Aquí aparece el resultado de cada prueba.</Text>}
            {logs.map((l, i) => (
              <Text
                key={i}
                style={[st.logTxt, /NO responde|REVISAR|Sin enlace|cancelada/.test(l) && { color: C.bad }, /RESPONDE|OK$/.test(l) && !/NO /.test(l) && { color: C.ok }]}
              >
                {l}
              </Text>
            ))}
          </ScrollView>
        </View>
      )}

      {/* ------------------------------------------------ pestañas */}
      <View style={st.tabs}>
        {(['nav', 'control', 'servos', 'pruebas'] as Tab[]).map((t) => (
          <Pressable key={t} style={st.tab} onPress={() => setTab(t)}>
            <Text style={[st.tabTxt, tab === t && { color: C.accent }]}>
              {t === 'nav' ? 'Navegar' : t === 'control' ? 'Control' : t === 'servos' ? 'Servos' : 'Pruebas'}
            </Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

function Chip({ txt, ok }: { txt: string; ok: boolean }) {
  return (
    <View style={[st.chip, { borderColor: ok ? C.ok : C.bad }]}>
      <Text style={{ color: ok ? C.ok : C.bad, fontSize: 11 }}>{txt}</Text>
    </View>
  );
}

function Boton(p: { txt: string; onPress: () => void; disabled?: boolean; color?: string }) {
  return (
    <Pressable
      disabled={p.disabled}
      onPress={p.onPress}
      style={({ pressed }) => [st.boton, { backgroundColor: p.color ?? C.accent, opacity: p.disabled ? 0.35 : pressed ? 0.7 : 1 }]}
    >
      <Text style={st.botonTxt}>{p.txt}</Text>
    </Pressable>
  );
}

function Rueda({ n, rpm, bloq }: { n: number; rpm?: number; bloq: boolean }) {
  return (
    <View style={[st.rueda, bloq && { borderColor: C.bad }]}>
      <Text style={st.dim}>M{n}</Text>
      <Text style={[st.num, bloq && { color: C.bad }]}>{rpm == null ? '—' : rpm.toFixed(0)}</Text>
      {bloq && <Text style={{ color: C.bad, fontSize: 10 }}>BLOQ</Text>}
    </View>
  );
}

const st = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: C.bg,
    paddingTop: Platform.OS === 'android' ? (RNStatusBar.currentHeight ?? 24) : Platform.OS === 'web' ? 0 : 44,
  },
  head: { paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 1, borderColor: C.line },
  fila: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  punto: { width: 10, height: 10, borderRadius: 5 },
  titulo: { color: C.text, fontSize: 18, fontWeight: '700' },
  dim: { color: C.dim, fontSize: 12 },
  volt: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
  chip: { borderWidth: 1, borderRadius: 10, paddingHorizontal: 6, paddingVertical: 2 },
  input: {
    flex: 1,
    color: C.text,
    backgroundColor: C.card,
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  paro: { backgroundColor: C.bad, margin: 12, marginBottom: 0, borderRadius: 12, paddingVertical: 14, alignItems: 'center' },
  paroTxt: { color: '#fff', fontSize: 20, fontWeight: '800', letterSpacing: 3 },
  cont: { padding: 12, gap: 10 },
  card: { backgroundColor: C.card, borderRadius: 12, borderWidth: 1, borderColor: C.line, padding: 12, gap: 6 },
  h2: { color: C.text, fontSize: 15, fontWeight: '600' },
  num: { color: C.text, fontSize: 16, fontWeight: '700', fontVariant: ['tabular-nums'] },
  ruedas: { gap: 6, marginVertical: 4 },
  rueda: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  err: { color: C.bad, fontSize: 12 },
  mini: { flex: 1, borderWidth: 1, borderColor: C.line, borderRadius: 8, paddingVertical: 6, alignItems: 'center' },
  miniTxt: { color: C.dim, fontSize: 12 },
  boton: { borderRadius: 10, paddingHorizontal: 16, paddingVertical: 10, alignItems: 'center' },
  botonTxt: { color: '#fff', fontWeight: '700' },
  log: { flex: 1, backgroundColor: '#010409', borderRadius: 10, borderWidth: 1, borderColor: C.line, padding: 10 },
  logTxt: { color: C.text, fontFamily: Platform.OS === 'android' ? 'monospace' : 'Menlo', fontSize: 12, lineHeight: 18 },
  tabs: { flexDirection: 'row', borderTopWidth: 1, borderColor: C.line, paddingBottom: Platform.OS === 'web' ? 0 : 14, backgroundColor: C.card },
  tab: { flex: 1, paddingVertical: 11, alignItems: 'center' },
  tabTxt: { color: C.dim, fontWeight: '700' },
});
