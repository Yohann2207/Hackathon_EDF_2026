import { mount } from 'svelte';
import App from './App.svelte';
import './styles/global.css';
import '@fontsource/opendyslexic/400.css';

const cible = document.getElementById('app');
if (!cible) {
  throw new Error('Élément #app introuvable dans index.html');
}

export default mount(App, { target: cible });
