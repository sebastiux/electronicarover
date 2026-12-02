import { useMemo, useRef, useState } from 'react';
import { PanResponder, StyleSheet, View } from 'react-native';
import { C } from './theme';

type Props = {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
};

/** Deslizador sin dependencias nativas. */
export function Slider({ value, min, max, step = 1, onChange }: Props) {
  const [w, setW] = useState(1);
  const ref = useRef({ w, min, max, step, onChange });
  ref.current = { w, min, max, step, onChange };

  const pan = useMemo(() => {
    const pon = (x: number) => {
      const r = ref.current;
      const f = Math.max(0, Math.min(1, x / r.w));
      r.onChange(Math.round((r.min + f * (r.max - r.min)) / r.step) * r.step);
    };
    return PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderTerminationRequest: () => false,
      onPanResponderGrant: (e) => pon(e.nativeEvent.locationX),
      onPanResponderMove: (e) => pon(e.nativeEvent.locationX),
    });
  }, []);

  const f = (value - min) / (max - min);
  return (
    <View style={st.zona} onLayout={(e) => setW(e.nativeEvent.layout.width)} {...pan.panHandlers}>
      <View pointerEvents="none" style={st.riel}>
        <View style={[st.lleno, { width: `${f * 100}%` }]} />
      </View>
      <View pointerEvents="none" style={[st.perilla, { left: f * (w - 22) }]} />
    </View>
  );
}

const st = StyleSheet.create({
  zona: { height: 40, justifyContent: 'center' },
  riel: { height: 6, borderRadius: 3, backgroundColor: C.line, overflow: 'hidden' },
  lleno: { height: 6, backgroundColor: C.accent },
  perilla: { position: 'absolute', width: 22, height: 22, borderRadius: 11, backgroundColor: C.text, top: 9 },
});
