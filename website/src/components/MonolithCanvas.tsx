'use client';

import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

// Self-contained fast 3D Simplex noise implementation
class SimplexNoise {
  private p: Uint8Array;
  private perm: Uint8Array;
  private permMod12: Uint8Array;

  constructor() {
    this.p = new Uint8Array([
      151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,
      21,10,23,190,6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,
      88,237,149,56,87,174,20,125,136,171,168,68,175,74,165,71,134,139,48,27,166,77,146,158,
      231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54,65,25,63,
      161,1,216,80,73,209,76,132,187,208,89,18,169,200,196,135,130,116,188,159,86,164,100,109,
      198,173,186,3,64,52,217,220,119,202,38,186,224,183,212,9,91,180,126,80,54,77,160,32,
      69,171,92,41,53,156,128,201,97,115,140,252,103,154,58,17,255,201,171,16,100,109,198,173,
      186,3,64,52,217,220,119,202,38,186,224,183,212,9,91,180,126,80,54,77,160,32,69,171,
      92,41,53,156,128,201,97,115,140,252,103,154,58,17,255,188,159,86,164,100,109,198,173,
    ]);
    this.perm = new Uint8Array(512);
    this.permMod12 = new Uint8Array(512);
    for (let i = 0; i < 512; i++) {
      this.perm[i] = this.p[i & 255];
      this.permMod12[i] = this.perm[i] % 12;
    }
  }

  noise3D(xin: number, yin: number, zin: number): number {
    const F3 = 1.0 / 3.0;
    const G3 = 1.0 / 6.0;

    let n0 = 0, n1 = 0, n2 = 0, n3 = 0;
    const s = (xin + yin + zin) * F3;
    const i = Math.floor(xin + s);
    const j = Math.floor(yin + s);
    const k = Math.floor(zin + s);
    const t = (i + j + k) * G3;

    const X0 = i - t;
    const Y0 = j - t;
    const Z0 = k - t;
    const x0 = xin - X0;
    const y0 = yin - Y0;
    const z0 = zin - Z0;

    let i1: number, j1: number, k1: number;
    let i2: number, j2: number, k2: number;

    if (x0 >= y0) {
      if (y0 >= z0) {
        i1 = 1; j1 = 0; k1 = 0; i2 = 1; j2 = 1; k2 = 0;
      } else if (x0 >= z0) {
        i1 = 1; j1 = 0; k1 = 0; i2 = 1; j2 = 0; k2 = 1;
      } else {
        i1 = 0; j1 = 0; k1 = 1; i2 = 1; j2 = 0; k2 = 1;
      }
    } else {
      if (y0 < z0) {
        i1 = 0; j1 = 0; k1 = 1; i2 = 0; j2 = 1; k2 = 1;
      } else if (x0 < z0) {
        i1 = 0; j1 = 1; k1 = 0; i2 = 0; j2 = 1; k2 = 1;
      } else {
        i1 = 0; j1 = 1; k1 = 0; i2 = 1; j2 = 1; k2 = 0;
      }
    }

    const x1 = x0 - i1 + G3;
    const y1 = y0 - j1 + G3;
    const z1 = z0 - k1 + G3;
    const x2 = x0 - i2 + 2.0 * G3;
    const y2 = y0 - j2 + 2.0 * G3;
    const z2 = z0 - k2 + 2.0 * G3;
    const x3 = x0 - 1.0 + 3.0 * G3;
    const y3 = y0 - 1.0 + 3.0 * G3;
    const z3 = z0 - 1.0 + 3.0 * G3;

    const ii = i & 255;
    const jj = j & 255;
    const kk = k & 255;

    const grad3 = [
      [1, 1, 0], [-1, 1, 0], [1, -1, 0], [-1, -1, 0],
      [1, 0, 1], [-1, 0, 1], [1, 0, -1], [-1, 0, -1],
      [0, 1, 1], [0, -1, 1], [0, 1, -1], [0, -1, -1],
    ];

    let t0 = 0.6 - x0 * x0 - y0 * y0 - z0 * z0;
    if (t0 > 0) {
      const gi0 = this.permMod12[ii + this.perm[jj + this.perm[kk]]];
      t0 *= t0;
      n0 = t0 * t0 * (grad3[gi0][0] * x0 + grad3[gi0][1] * y0 + grad3[gi0][2] * z0);
    }

    let t1 = 0.6 - x1 * x1 - y1 * y1 - z1 * z1;
    if (t1 > 0) {
      const gi1 = this.permMod12[ii + i1 + this.perm[jj + j1 + this.perm[kk + k1]]];
      t1 *= t1;
      n1 = t1 * t1 * (grad3[gi1][0] * x1 + grad3[gi1][1] * y1 + grad3[gi1][2] * z1);
    }

    let t2 = 0.6 - x2 * x2 - y2 * y2 - z2 * z2;
    if (t2 > 0) {
      const gi2 = this.permMod12[ii + i2 + this.perm[jj + j2 + this.perm[kk + k2]]];
      t2 *= t2;
      n2 = t2 * t2 * (grad3[gi2][0] * x2 + grad3[gi2][1] * y2 + grad3[gi2][2] * z2);
    }

    let t3 = 0.6 - x3 * x3 - y3 * y3 - z3 * z3;
    if (t3 > 0) {
      const gi3 = this.permMod12[ii + 1 + this.perm[jj + 1 + this.perm[kk + 1]]];
      t3 *= t3;
      n3 = t3 * t3 * (grad3[gi3][0] * x3 + grad3[gi3][1] * y3 + grad3[gi3][2] * z3);
    }

    return 32.0 * (n0 + n1 + n2 + n3);
  }
}

export default function MonolithCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fallbackRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let animId: number;
    const simplex = new SimplexNoise();

    // Scene setup
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(
      42,
      window.innerWidth / window.innerHeight,
      0.1,
      100
    );
    camera.position.set(0, 0, 7.2);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        antialias: true,
        powerPreference: 'high-performance',
      });
    } catch {
      canvas.hidden = true;
      if (fallbackRef.current) fallbackRef.current.hidden = false;
      return;
    }
    canvas.hidden = false;
    if (fallbackRef.current) fallbackRef.current.hidden = true;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;

    // Monolith Geometry: A high-density faceted organic monolith
    // Box-like aspect ratio with organic distortion
    const baseRadius = 2.1;
    const geometry = new THREE.IcosahedronGeometry(baseRadius, 38);
    const posAttr = geometry.attributes.position;
    const vertexCount = posAttr.count;

    // Clone original vertices for non-destructive noise displacement
    const origPositions = new Float32Array(posAttr.array);

    // Monolith Material according to prompt specifications:
    // MeshStandardMaterial, roughness: 0.38, metalness: 0.75, color #141414
    const material = new THREE.MeshStandardMaterial({
      color: new THREE.Color('#141414'),
      roughness: 0.38,
      metalness: 0.75,
      flatShading: false,
    });

    const monolith = new THREE.Mesh(geometry, material);
    // Scale slightly on Y to give it an architectural monolith presence
    monolith.scale.set(0.9, 1.45, 0.75);
    scene.add(monolith);

    // Subtle rim and key lights
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.35);
    scene.add(ambientLight);

    // Top-Right crisp specular key
    const keyLight = new THREE.DirectionalLight(0xf3f3ef, 2.4);
    keyLight.position.set(5, 6, 4);
    scene.add(keyLight);

    // Bottom-Left counter rim
    const rimLight = new THREE.DirectionalLight(0xf3f3ef, 1.6);
    rimLight.position.set(-6, -4, -3);
    scene.add(rimLight);

    // Industrial Vermilion (#E63900) accent light casting subtle warm embers on the edge
    const vermilionLight = new THREE.PointLight(0xe63900, 4.2, 14);
    vermilionLight.position.set(3, -2.5, 2.5);
    scene.add(vermilionLight);

    // Secondary cool titanium fill
    const fillLight = new THREE.DirectionalLight(0x6e6e6a, 0.8);
    fillLight.position.set(0, -6, 5);
    scene.add(fillLight);

    // Interaction state: mouse and scroll
    const mouse = { x: 0, y: 0, targetX: 0, targetY: 0 };
    let scrollY = window.scrollY;
    let targetScrollY = window.scrollY;

    const onMouseMove = (e: MouseEvent) => {
      mouse.targetX = (e.clientX / window.innerWidth) * 2 - 1;
      mouse.targetY = -(e.clientY / window.innerHeight) * 2 + 1;
    };

    const onScroll = () => {
      targetScrollY = window.scrollY;
    };

    const onResize = () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    };

    const onContextLost = (event: Event) => {
      event.preventDefault();
      cancelAnimationFrame(animId);
      canvas.hidden = true;
      if (fallbackRef.current) fallbackRef.current.hidden = false;
    };

    window.addEventListener('mousemove', onMouseMove, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onResize);
    canvas.addEventListener('webglcontextlost', onContextLost);

    // Animation Loop
    let clock = new THREE.Clock();

    const animate = () => {
      animId = requestAnimationFrame(animate);

      const elapsedTime = clock.getElapsedTime();
      const time = elapsedTime * 0.45;

      // Smooth mouse interpolation
      mouse.x += (mouse.targetX - mouse.x) * 0.05;
      mouse.y += (mouse.targetY - mouse.y) * 0.05;

      // Smooth scroll interpolation
      scrollY += (targetScrollY - scrollY) * 0.08;
      const docHeight = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const scrollRatio = scrollY / docHeight;

      // Vertex displacement using Simplex noise
      const positions = geometry.attributes.position.array as Float32Array;
      const noiseFreq = 0.65;
      const noiseAmp = 0.32;

      for (let i = 0; i < vertexCount; i++) {
        const i3 = i * 3;
        const ox = origPositions[i3];
        const oy = origPositions[i3 + 1];
        const oz = origPositions[i3 + 2];

        // Length of original vector
        const len = Math.sqrt(ox * ox + oy * oy + oz * oz);
        const nx = ox / len;
        const ny = oy / len;
        const nz = oz / len;

        // 3D simplex noise sampling with progressive harmonic displacement
        const n1 = simplex.noise3D(
          ox * noiseFreq + time * 0.6,
          oy * noiseFreq - time * 0.4,
          oz * noiseFreq + time * 0.3
        );
        const n2 = 0.5 * simplex.noise3D(
          ox * noiseFreq * 2.0 - time * 0.8,
          oy * noiseFreq * 2.0 + time * 0.5,
          oz * noiseFreq * 2.0
        );

        const displacement = (n1 + n2) * noiseAmp;
        const currentRadius = baseRadius + displacement;

        positions[i3] = nx * currentRadius;
        positions[i3 + 1] = ny * currentRadius;
        positions[i3 + 2] = nz * currentRadius;
      }

      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();

      // Responsive monolith rotations
      monolith.rotation.x = scrollRatio * Math.PI * 1.8 + mouse.y * 0.35 + Math.sin(time * 0.4) * 0.05;
      monolith.rotation.y = scrollRatio * Math.PI * 2.2 + mouse.x * 0.55 + time * 0.25;
      monolith.rotation.z = Math.cos(time * 0.3) * 0.08;

      // Vertical translation tracking scroll
      monolith.position.y = -scrollRatio * 1.6 + Math.sin(time * 0.8) * 0.08;
      monolith.position.x = mouse.x * 0.25;

      renderer.render(scene, camera);
    };

    animate();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onResize);
      canvas.removeEventListener('webglcontextlost', onContextLost);
      geometry.dispose();
      material.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.hidden = false;
    };
  }, []);

  return (
    <>
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-10 select-none h-full w-full"
      />
      <div
        ref={fallbackRef}
        aria-hidden="true"
        hidden
        className="liquid-fallback pointer-events-none fixed inset-0 z-10 overflow-hidden"
      >
        <div className="liquid-monolith">
          <span className="liquid-monolith__fold" />
          <span className="liquid-monolith__ribbon" />
          <span className="liquid-monolith__ember" />
        </div>
      </div>
    </>
  );
}
