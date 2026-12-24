"use client";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { useLayoutEffect, useRef } from "react";
import { Color, InstancedMesh, Object3D } from "three";
import { simulate } from "../lib/planning";
type Bin = ReturnType<typeof simulate>;
function Structure({
  bins,
  selected,
  pick,
}: {
  bins: Bin[];
  selected: number;
  pick: (i: number) => void;
}) {
  const mesh = useRef<InstancedMesh>(null!);
  const keys = useRef<number[]>([]);
  const { invalidate } = useThree();
  useLayoutEffect(() => {
    const obj = new Object3D(),
      g = mesh.current;
    keys.current = [];
    function box(
      x: number,
      y: number,
      z: number,
      w: number,
      h: number,
      d: number,
      color: string,
      id = 0,
    ) {
      obj.position.set(x, y, z);
      obj.scale.set(w, h, d);
      obj.updateMatrix();
      let n = keys.current.length;
      g.setMatrixAt(n, obj.matrix);
      g.setColorAt(n, new Color(color));
      keys.current.push(id);
    }
    box(0, -0.24, 0, 13, 0.45, 10, "#495284");
    box(0, -0.02, 0, 12.9, 0.08, 9.9, "#aebbe0");
    for (let i = -5; i <= 5; i++) box(i, 0.03, 0, 0.014, 0.014, 9.9, "#7c8bae");
    for (let i = -4; i <= 4; i++)
      box(0, 0.03, i, 12.9, 0.014, 0.014, "#7c8bae");
    for (let i = -11; i <= 11; i++) {
      box(i * 0.5, 0.06, 3.75, 0.3, 0.02, 0.045, "#fff5ae");
    }
    const cols = Math.max(4, Math.ceil(Math.sqrt(bins.length * 1.3)));
    const rows = Math.max(3, Math.ceil(bins.length / cols));
    for (const [idx, a] of bins.entries()) {
      const start = keys.current.length;
      const x = ((idx % cols) - (cols - 1) / 2) * 2.95,
        z = (Math.floor(idx / cols) - (rows - 1) / 2) * 2.85,
        id = a.id;
      const state =
        selected === id
          ? "#93f8ff"
          : a.qty === 0
            ? "#ff5672"
            : a.order
              ? "#ffb139"
              : "#26e2bb";
      box(
        x,
        0.1,
        z,
        2.76,
        0.08,
        1.67,
        selected === id ? "#5fe8ff" : "#6374af",
        id,
      );
      for (const dx of [-1.24, 1.24])
        for (const dz of [-0.58, 0.58])
          box(x + dx, 1.34, z + dz, 0.085, 2.6, 0.085, "#243675", id);
      for (let j = 0; j < 4; j++) {
        const y = 0.24 + j * 0.76;
        box(x, y, z, 2.64, 0.095, 1.33, "#334ca5", id);
        box(x, y, z + 0.66, 2.6, 0.086, 0.05, "#ffa44c", id);
        if (j === 3) break;
        for (let k = 0; k < 3; k++) {
          if (
            j * 3 + k >=
            Math.min(
              9,
              Math.ceil(
                (a.qty /
                  Math.max(
                    1,
                    a.demand.reduce((p, v) => p + v),
                  )) *
                  8,
              ),
            )
          )
            continue;
          const pos = x + (k - 1) * 0.77,
            h = 0.42 + ((idx + j + k) % 3) * 0.075;
          box(
            pos,
            y + 0.06 + h / 2,
            z,
            0.71,
            h,
            1.06,
            ["#fff3cf", "#dd964d", "#91a6ff", "#ffd398"][(idx + j) % 4],
            id,
          );
          box(pos, y + 0.064 + h / 2, z, 0.078, h + 0.012, 1.07, "#fff9e6", id);
        }
      }
      box(x, 2.65, z, 2.56, 0.14, 1.23, state, id);
      box(x, 2.75, z, 0.88, 0.08, 0.45, "#f7fbff", id);
      for (let n = start; n < keys.current.length; n++) {
        g.getMatrixAt(n, obj.matrix);
        obj.matrix.decompose(obj.position, obj.quaternion, obj.scale);
        obj.scale.x *= 4 / cols;
        obj.scale.z *= 3 / rows;
        obj.position.x *= 4 / cols;
        obj.position.z = (obj.position.z * 3) / rows - 0.7;
        obj.updateMatrix();
        g.setMatrixAt(n, obj.matrix);
      }
    }
    // Dispatch bay, pallet and forklift
    box(-3.5, 0.22, 4, 1.6, 0.25, 1.2, "#7d513d");
    for (let i = 0; i < 3; i++)
      box(-4 + i * 0.51, 0.62, 4, 0.47, 0.6, 1, "#f5b367");
    box(2.6, 0.52, 3.94, 1.45, 0.67, 1.06, "#f5a51b");
    for (const d of [-0.45, 0.45]) {
      box(2.12, 1.24, 3.94 + d, 0.1, 1.8, 0.1, "#202648");
      box(3.12, 1.24, 3.94 + d, 0.1, 1.8, 0.1, "#202648");
      box(1.8, 0.98, 3.94 + d, 0.1, 1.92, 0.08, "#38426b");
      box(1.28, 0.18, 3.94 + d, 1.1, 0.1, 0.1, "#38426b");
      for (let i = 0; i < 2; i++)
        box(2.18 + i * 0.9, 0.26, 3.94 + d, 0.44, 0.47, 0.3, "#131c44");
    }
    box(2.6, 2.12, 3.94, 1.33, 0.13, 1.12, "#ffb429");
    g.count = keys.current.length;
    g.instanceMatrix.needsUpdate = true;
    if (g.instanceColor) g.instanceColor.needsUpdate = true;
    g.computeBoundingSphere();
    invalidate();
  }, [bins, selected, invalidate]);
  return (
    <instancedMesh
      ref={mesh}
      args={[undefined, undefined, 4500]}
      onClick={(e) => {
        const i = keys.current[e.instanceId ?? 0];
        if (i) {
          e.stopPropagation();
          pick(i);
        }
      }}
    >
      <boxGeometry />
      <meshStandardMaterial roughness={0.68} />
    </instancedMesh>
  );
}
export default function Twin({
  bins,
  selected,
  pick,
  small = false,
}: {
  bins: Bin[];
  selected: number;
  pick: (i: number) => void;
  small?: boolean;
}) {
  return (
    <Canvas
      frameloop="demand"
      dpr={[1, 1.6]}
      orthographic
      camera={{
        position: [10, 10.6, 14],
        zoom: small ? 16 : 31,
        near: 0.1,
        far: 120,
      }}
      gl={{ antialias: true, alpha: true }}
    >
      <ambientLight intensity={1.35} />
      <directionalLight position={[4, 11, 5]} intensity={2.2} />
      <directionalLight position={[-8, 6, -5]} intensity={2} color="#b3c6ff" />
      <Structure bins={bins} selected={selected} pick={pick} />
      <OrbitControls
        enablePan={false}
        enableZoom={!small}
        minZoom={9}
        maxZoom={80}
        target={[0, 0.8, 0]}
        maxPolarAngle={1.42}
      />
    </Canvas>
  );
}
