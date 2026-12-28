import { Environment, Lightformer } from '@react-three/drei'
import { Bloom, EffectComposer, SSAO } from '@react-three/postprocessing'
import * as THREE from 'three'
import type { LightingMode } from '../types'

interface LightingRigProps {
  mode: LightingMode
  studioBg: string
}

export function getColorLuminance(hex: string): number {
  const c = new THREE.Color(hex)
  return 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b
}

export function LightingRig({ mode, studioBg }: LightingRigProps) {
  if (mode === 'studio') {
    const lum = getColorLuminance(studioBg)
    const isDarkStudio = lum < 0.25
    const floorBounceColor = isDarkStudio ? '#3b4454' : studioBg
    const hemiGroundColor = isDarkStudio ? '#4b5563' : studioBg

    return (
      <>
        <color attach="background" args={[studioBg]} />
        <fog attach="fog" args={[studioBg, 11, 26]} />

        {/* Automotive/Industrial product-studio softbox dome with mid-slate surround for bright titanium/gunmetal gradients */}
        <Environment resolution={256} frames={1}>
          {/* Mid-slate surround dome so brushed titanium & bright gunmetal reflect smooth silver-gray gradients */}
          <mesh scale={30}>
            <sphereGeometry args={[1, 24, 16]} />
            <meshBasicMaterial side={THREE.BackSide} color="#3c485c" />
          </mesh>
          {/* Overhead key strip softbox */}
          <Lightformer
            form="rect"
            intensity={3.4}
            color="#ffffff"
            scale={[16, 4.2, 1]}
            position={[0, 7, 0.8]}
            rotation={[Math.PI / 2, 0, 0]}
          />
          {/* Left cool vertical rim strip */}
          <Lightformer
            form="rect"
            intensity={3.0}
            color="#e7f1ff"
            scale={[3.6, 10, 1]}
            position={[-6.8, 2.6, 1.8]}
            target={[0, 1, 0]}
          />
          {/* Right warm-neutral vertical rim strip */}
          <Lightformer
            form="rect"
            intensity={2.7}
            color="#fff8ee"
            scale={[3.6, 10, 1]}
            position={[6.8, 2.4, 2.0]}
            target={[0, 1, 0]}
          />
          {/* Controlled soft front fill strip */}
          <Lightformer
            form="rect"
            intensity={1.6}
            color="#eef3fa"
            scale={[14, 5.5, 1]}
            position={[0, 2.2, 8.2]}
            target={[0, 1, 0]}
          />
          {/* Crisp rear separation strip */}
          <Lightformer
            form="rect"
            intensity={isDarkStudio ? 3.2 : 2.2}
            color="#f0f6ff"
            scale={[14, 4.0, 1]}
            position={[0, 3.6, -7]}
            target={[0, 1, 0]}
          />
          {/* Controlled floor bounce */}
          <Lightformer
            form="rect"
            intensity={0.58}
            color={floorBounceColor}
            scale={[18, 18, 1]}
            position={[0, -3.5, 0]}
            rotation={[-Math.PI / 2, 0, 0]}
          />
        </Environment>

        <hemisphereLight args={['#f4f8ff', hemiGroundColor, isDarkStudio ? 0.72 : 0.82]} />
        <directionalLight
          position={[4, 7, 5]}
          intensity={isDarkStudio ? 1.72 : 1.52}
          color="#fffdf9"
        />
        <directionalLight
          position={[-4, 3.5, -4]}
          intensity={isDarkStudio ? 1.15 : 0.85}
          color="#d6e8ff"
        />

        <EffectComposer multisampling={4} enableNormalPass>
          <SSAO
            samples={16}
            rings={4}
            distanceThreshold={0.8}
            distanceFalloff={0.3}
            rangeThreshold={0.05}
            rangeFalloff={0.02}
            worldDistanceThreshold={20}
            worldDistanceFalloff={5}
            worldProximityThreshold={0.4}
            worldProximityFalloff={0.1}
            luminanceInfluence={0.55}
            radius={0.10}
            intensity={1.15}
            color={new THREE.Color('#0c1222')}
          />
        </EffectComposer>
      </>
    )
  }

  return (
    <>
      <color attach="background" args={['#060912']} />
      <fog attach="fog" args={['#060912', 7.5, 19]} />

      <Environment resolution={256} frames={1}>
        <Lightformer
          form="rect"
          intensity={3.6}
          color="#00d8ff"
          scale={[4.5, 8, 1]}
          position={[-5.8, 2.8, 1.5]}
          target={[0, 1, 0]}
        />
        <Lightformer
          form="rect"
          intensity={3.4}
          color="#d938ff"
          scale={[4.5, 8, 1]}
          position={[5.8, 2.6, 1.0]}
          target={[0, 1, 0]}
        />
        <Lightformer
          form="rect"
          intensity={1.55}
          color="#8ab4f8"
          scale={[10, 4.5, 1]}
          position={[0, 6.2, 1.5]}
          rotation={[Math.PI / 2, 0, 0]}
        />
        <Lightformer
          form="ring"
          intensity={0.95}
          color="#4b6b94"
          scale={12}
          position={[0, 5, -3]}
          rotation={[Math.PI / 2.2, 0, 0]}
        />
        <Lightformer
          form="rect"
          intensity={1.15}
          color="#ff8a3d"
          scale={[7, 2.2, 1]}
          position={[0, 0.7, -5.8]}
          target={[0, 0.8, 0]}
        />
        <Lightformer
          form="rect"
          intensity={1.35}
          color="#e0f2fe"
          scale={[6.5, 1.8, 1]}
          position={[0, 3.2, 6.5]}
          target={[0, 1.2, 0]}
        />
      </Environment>

      <hemisphereLight args={['#3b5998', '#0f172a', 0.55]} />
      <directionalLight
        position={[2.5, 6.5, 4.5]}
        intensity={1.4}
        color="#d4e8ff"
      />
      <spotLight
        position={[-4.5, 3.4, -1.8]}
        angle={0.62}
        penumbra={0.9}
        intensity={24}
        distance={14}
        color="#18dcff"
      />
      <spotLight
        position={[4.5, 3.2, -1.8]}
        angle={0.62}
        penumbra={0.9}
        intensity={22}
        distance={14}
        color="#e040fb"
      />

      <EffectComposer multisampling={4}>
        <Bloom
          mipmapBlur
          luminanceThreshold={1.05}
          intensity={0.68}
          radius={0.65}
        />
      </EffectComposer>
    </>
  )
}
