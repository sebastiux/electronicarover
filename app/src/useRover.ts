import { useCallback, useEffect, useRef, useState } from 'react';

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

  useEffect(() => {
    let vivo = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let i = 0; // direccion que toca probar
    const lista = clave.split(',');
    const abre = () => {
      if (!vivo) return;
      setLink('conectando');
      const s = new WebSocket(`ws://${lista[i % lista.length]}`);
      let abrio = false;
      const corte = setTimeout(() => !abrio && s.close(), 2500); // no esperar de mas a una direccion muerta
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
      s.onerror = () => {};
      s.onclose = () => {
        clearTimeout(corte);
        if (!vivo) return;
        if (!abrio) i += 1; // esa no contesto: la siguiente
        setLink('sin conexión');
        setState(null);
        timer = setTimeout(abre, abrio ? 500 : 1000);
      };
    };
    abre();
    return () => {
      vivo = false;
      if (timer) clearTimeout(timer);
      ws.current?.close();
    };
  }, [clave]);

  const send = useCallback((msg: Record<string, unknown>) => {
    const s = ws.current;
    if (s && s.readyState === WebSocket.OPEN) s.send(JSON.stringify(msg));
  }, []);

  const clearLogs = useCallback(() => setLogs([]), []);
  return { link, state, logs, send, clearLogs };
}
