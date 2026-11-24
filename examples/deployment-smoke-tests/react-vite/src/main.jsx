import React from 'react';
import { createRoot } from 'react-dom/client';

function App() {
  return (
    <main style={{ fontFamily: 'system-ui', margin: '12vh auto', maxWidth: 640, padding: 24 }}>
      <h1>React + Vite upload is live</h1>
      <p>Deployment check: <strong>REACT_VITE_OK</strong></p>
      <p>This build should be served as static files by Nginx.</p>
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
