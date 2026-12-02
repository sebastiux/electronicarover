import { registerRootComponent } from 'expo';

import App from './App';

// registerRootComponent calls AppRegistry.registerComponent('main', () => App);
// It also ensures that whether you load the app in Expo Go or in a native build,
// the environment is set up appropriately
registerRootComponent(App);

// En el navegador del celular: sin desplazamiento, sin "jalar para recargar" y sin seleccionar texto al manejar
if (typeof document !== 'undefined') {
  const css = document.createElement('style');
  css.textContent =
    'html,body,#root{height:100%;overflow:hidden;overscroll-behavior:none;touch-action:none;background:#03070d;' +
    'user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}';
  document.head.appendChild(css);
}
