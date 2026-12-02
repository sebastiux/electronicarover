import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';

export type RoverState = {
  a: { ok: boolean; rpm: number[]; cuentas: number[]; bloq: number; en: boolean; err: string | null };
  b: { ok: boolean; mv: number | null; err: string | null };
  test: string | null;
  sim: boolean;
};

export type Link = 'conectando' | 'conectado' | 'sin conexión';

/** Enlace WebSocket con rover_server.py (se reconecta solo cada 2 s). */
export function useRover(hosts: string[]) {
  const clave = hosts.join(',');
  const ws = useRef<WebSocket | null>(null);
  const [link, setLink] = useState<Link>('conectando');
  const [state, setState] = useState<RoverState | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [diag, setDiag] = useState(''); // ultimo intento y su error, para saber por que no conecta

  useEffect(() => {
    let vivo = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let i = 0; // direccion que toca probar
    const lista = clave.split(',');
    const abre = () => {
      if (!vivo) return;
      setLink('conectando');
      const url = `ws://${lista[i % lista.length]}`;
      let err = '';
      const s = new WebSocket(url);
      let abrio = false;
      const corte = setTimeout(() => !abrio && s.close(), 1500); // no esperar de mas a una direccion muerta
      ws.current = s;
      s.onopen = () => {
        abrio = true;
        if (vivo) setLink('conectado');
      };
      s.onmessage = (ev) => {
        try {
          const m = JSON.parse(String(ev.data));
          if (m.t === 'state') setState(m as RoverState);
          else if (m.t === 'log') setLogs((l) => [...l.slice(-199), m.msg as string]);
        } catch {
          /* linea que no es JSON: se ignora */
        }
      };
      s.onerror = (e) => {
        err = String((e as { message?: string }).message ?? 'error');
      };
      s.onclose = () => {
        clearTimeout(corte);
        if (!vivo) return;
        if (!abrio) {
          i += 1; // esa no contesto: la siguiente
          setDiag(`${url} → ${err || 'sin respuesta en 1.5 s'}`);
        }
        setLink('sin conexión');
        setState(null);
        timer = setTimeout(abre, 400);
      };
    };
    abre();
    // al volver a la app (p. ej. despues de cambiar de WiFi en Ajustes) se reintenta de inmediato
    const sub = AppState.addEventListener('change', (e) => {
      const s = ws.current;
      if (e === 'active' && vivo && (!s || s.readyState !== WebSocket.OPEN)) {
        if (timer) clearTimeout(timer);
        if (s && s.readyState === WebSocket.CONNECTING) s.close();
        else abre();
      }
    });
    return () => {
      vivo = false;
      sub.remove();
      if (timer) clearTimeout(timer);
      ws.current?.close();
    };
  }, [clave]);

  const send = useCallback((msg: Record<string, unknown>) => {
    const s = ws.current;
    if (s && s.readyState === WebSocket.OPEN) s.send(JSON.stringify(msg));
  }, []);

  const clearLogs = useCallback(() => setLogs([]), []);
  return { link, state, logs, send, clearLogs, diag };
}
