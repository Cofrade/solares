import '@fontsource-variable/instrument-sans';
import 'maplibre-gl/dist/maplibre-gl.css';
import './estilos.css';
import { createRoot } from 'react-dom/client';
import { App } from './App.tsx';

createRoot(document.getElementById('app')!).render(<App />);
