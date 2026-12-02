import { useMemo, useRef, useState } from 'react';
import { PanResponder, StyleSheet, View } from 'react-native';
import { C } from './theme';

type Props = {
  size?: number;
  disabled?: boolean;
  /** x: -1 (izquierda) .. 1 (derecha); y: -1 (atras) .. 1 (adelante) */
  onMove: (x: number, y: number) => void;
  onActive?: (activo: boolean) => void;
  /** color neon (ventana de navegacion) */
  color?: string;
};

export function Joystick({ size = 240, disabled, onMove, onActive, color }: Props) {
  const R = size / 2;
  const knob = size * 0.36;
  const max = R - knob / 2;
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const cb = useRef({ onMove, onActive, disabled });
  cb.current = { onMove, onActive, disabled };

  const pan = useMemo(() => {
    const mueve = (dx: number, dy: number) => {
      const d = Math.hypot(dx, dy);
      const k = d > max ? max / d : 1;
      const x = dx * k;
      const y = dy * k;
      setPos({ x, y });
      cb.current.onMove(x / max, -y / max);
    };
    const suelta = () => {
      setPos({ x: 0, y: 0 });
      cb.current.onMove(0, 0);
      cb.current.onActive?.(false);
    };
    return PanResponder.create({
      onStartShouldSetPanResponder: () => !cb.current.disabled,
      onMoveShouldSetPanResponder: () => !cb.current.disabled,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: () => cb.current.onActive?.(true),
      onPanResponderMove: (_e, g) => mueve(g.dx, g.dy),
      onPanResponderRelease: suelta,
      onPanResponderTerminate: suelta,
    });
  }, [max]);

  return (
    <View
      {...pan.panHandlers}
      style={[st.base, { width: size, height: size, borderRadius: R, opacity: disabled ? 0.35 : 1 },
        !!color && { backgroundColor: 'rgba(0,229,255,0.05)', borderColor: color }]}
    >
      <View style={st.cruzH} />
      <View style={st.cruzV} />
      <View
        style={[
          st.knob,
          { width: knob, height: knob, borderRadius: knob / 2 },
          !!color && { backgroundColor: color, shadowColor: color, elevation: 12 },
          { transform: [{ translateX: pos.x }, { translateY: pos.y }] },
        ]}
      />
    </View>
  );
}

const st = StyleSheet.create({
  base: {
    backgroundColor: C.card,
    borderWidth: 2,
    borderColor: C.line,
    alignItems: 'center',
    justifyContent: 'center',
    alignSelf: 'center',
  },
  cruzH: { position: 'absolute', left: 16, right: 16, height: 1, backgroundColor: C.line },
  cruzV: { position: 'absolute', top: 16, bottom: 16, width: 1, backgroundColor: C.line },
  knob: { backgroundColor: C.accent, elevation: 6 },
});
