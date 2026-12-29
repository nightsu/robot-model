import type { LightingMode } from '../types'

interface ChordSpec {
  bass: number
  pad: number[]
  arp: number[]
  shimmer: number[]
}

// 80 BPM -> eighthNote = 0.375s -> 16 steps = 6.0s per chord -> 24.0s full cycle matching DuoShow!
const EIGHTH_NOTE_SEC = 0.375
const STEPS_PER_CHORD = 16
const SCHEDULER_INTERVAL_MS = 180
const LOOKAHEAD_SEC = 0.45
const MASTER_TARGET_GAIN = 0.34

const CHORDS: ChordSpec[] = [
  {
    // Cm9
    bass: 65.41, // C2
    pad: [196.0, 233.08, 293.66, 311.13], // G3, Bb3, D4, Eb4
    arp: [392.0, 466.16, 523.25, 587.33, 622.25, 783.99], // G4, Bb4, C5, D5, Eb5, G5
    shimmer: [783.99, 1046.5], // G5, C6
  },
  {
    // Abmaj9#11
    bass: 51.91, // Ab1
    pad: [155.56, 196.0, 233.08, 261.63, 293.66], // Eb3, G3, Bb3, C4, D4
    arp: [392.0, 466.16, 523.25, 587.33, 622.25, 783.99],
    shimmer: [783.99, 1174.66], // G5, D6
  },
  {
    // Fm11
    bass: 43.65, // F1
    pad: [130.81, 155.56, 196.0, 207.65, 233.08], // C3, Eb3, G3, Ab3, Bb3
    arp: [349.23, 415.3, 466.16, 523.25, 622.25, 783.99], // F4, Ab4, Bb4, C5, Eb5, G5
    shimmer: [783.99, 1046.5], // G5, C6
  },
  {
    // G7sus4
    bass: 49.0, // G1
    pad: [146.83, 174.61, 196.0, 261.63], // D3, F3, G3, C4
    arp: [392.0, 523.25, 587.33, 698.46, 783.99], // G4, C5, D5, F5, G5
    shimmer: [783.99, 1174.66], // G5, D6
  },
]

// Sparse crystalline droplet step patterns per bar (cycled deterministically)
const ARP_STEPS = new Set([0, 3, 6, 8, 11, 14])
const ARP_INDICES = [0, 2, 4, 1, 5, 3, 2, 4, 0, 3, 5, 1]

type WebAudioWindow = Window & {
  webkitAudioContext?: typeof AudioContext
}

function createStereoHallImpulse(ctx: AudioContext, durationSec = 3.8): AudioBuffer {
  const sampleRate = ctx.sampleRate
  const length = Math.floor(sampleRate * durationSec)
  const impulse = ctx.createBuffer(2, length, sampleRate)
  const earlyTapsSec = [0.019, 0.037, 0.061]

  for (let ch = 0; ch < 2; ch++) {
    const data = impulse.getChannelData(ch)
    let lpState = 0
    for (let i = 0; i < length; i++) {
      const t = i / sampleRate
      const env = Math.pow(1 - t / durationSec, 2.4)
      const white = Math.random() * 2 - 1
      // Gentle one-pole lowpass damping so tail feels lush and expansive
      const alpha = ch === 0 ? 0.24 : 0.21
      lpState += alpha * (white - lpState)
      data[i] = lpState * env * 0.65
    }
    for (let k = 0; k < earlyTapsSec.length; k++) {
      const jitter = ch === 0 ? 0 : 0.004
      const tapIdx = Math.floor((earlyTapsSec[k] + jitter) * sampleRate)
      if (tapIdx < length) {
        data[tapIdx] += (0.45 - k * 0.1) * (ch === 0 ? 1 : -1)
      }
    }
  }
  return impulse
}

function createPinkNoiseBuffer(ctx: AudioContext, durationSec = 4.0): AudioBuffer {
  const length = Math.floor(ctx.sampleRate * durationSec)
  const buffer = ctx.createBuffer(2, length, ctx.sampleRate)
  for (let ch = 0; ch < 2; ch++) {
    const out = buffer.getChannelData(ch)
    let b0 = 0
    let b1 = 0
    let b2 = 0
    let b3 = 0
    let b4 = 0
    let b5 = 0
    let b6 = 0
    for (let i = 0; i < length; i++) {
      const white = Math.random() * 2 - 1
      b0 = 0.99886 * b0 + white * 0.0555179
      b1 = 0.99332 * b1 + white * 0.0750759
      b2 = 0.969 * b2 + white * 0.153852
      b3 = 0.8665 * b3 + white * 0.3104856
      b4 = 0.55 * b4 + white * 0.5329522
      b5 = -0.7616 * b5 - white * 0.016898
      out[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.04
      b6 = white * 0.115926
    }
    // Crossfade start & end over 2048 samples for click-free loop
    const fade = Math.min(2048, Math.floor(length * 0.08))
    for (let i = 0; i < fade; i++) {
      const w = i / fade
      const tail = out[length - fade + i]
      out[i] = out[i] * w + tail * (1 - w)
    }
  }
  return buffer
}

/**
 * Zero-dependency Web Audio procedural sci-fi spatial ambient synthesizer:
 *   - 3.8s stereo hall ConvolverNode reverb
 *   - Stereo ping-pong dotted-8th delay (0.375s / 0.5625s, damped lowpass)
 *   - Warm filtered detuned polyphonic pads + pure sine sub-bass (24s 4-chord cycle)
 *   - Sparse glassy stereo-panned FM bell droplets
 *   - Subtle LFO-swept pink-noise sub-orbital air bed
 *   - Scene mood adaptation (cyber vs studio vs DuoShow shimmer lift)
 */
export class SpatialBgmEngine {
  private ctx: AudioContext | null = null
  private masterGain: GainNode | null = null
  private padFilter: BiquadFilterNode | null = null
  private dryBus: GainNode | null = null
  private reverbInput: GainNode | null = null
  private delayInput: GainNode | null = null
  private airSource: AudioBufferSourceNode | null = null
  private schedulerId: number | null = null
  private suspendTimerId: number | null = null
  private disposed = false

  private nextStepTime = 0
  private stepCount = 0
  private muted = false
  private lightingMode: LightingMode = 'cyber'
  private duoActive = false

  private ensureContext(): AudioContext | null {
    if (this.disposed) return null
    if (this.ctx) return this.ctx

    const AudioCtx = window.AudioContext || (window as WebAudioWindow).webkitAudioContext
    if (!AudioCtx) return null

    const ctx = new AudioCtx()
    this.ctx = ctx

    // Master chain: DynamicsCompressor -> masterGain -> destination
    const compressor = ctx.createDynamicsCompressor()
    compressor.threshold.value = -16
    compressor.knee.value = 18
    compressor.ratio.value = 3.2
    compressor.attack.value = 0.025
    compressor.release.value = 0.28

    const masterGain = ctx.createGain()
    masterGain.gain.value = 0.0
    compressor.connect(masterGain)
    masterGain.connect(ctx.destination)
    this.masterGain = masterGain

    const dryBus = ctx.createGain()
    dryBus.gain.value = 0.72
    dryBus.connect(compressor)
    this.dryBus = dryBus

    // 3.8s Stereo Hall Reverb
    const reverbInput = ctx.createGain()
    reverbInput.gain.value = 1.0
    const convolver = ctx.createConvolver()
    convolver.buffer = createStereoHallImpulse(ctx, 3.8)
    const reverbGain = ctx.createGain()
    reverbGain.gain.value = 0.62
    reverbInput.connect(convolver)
    convolver.connect(reverbGain)
    reverbGain.connect(compressor)
    this.reverbInput = reverbInput

    // Stereo Ping-Pong Dotted-8th Delay
    const delayInput = ctx.createGain()
    delayInput.gain.value = 0.52
    const delayL = ctx.createDelay(1.0)
    delayL.delayTime.value = 0.375
    const delayR = ctx.createDelay(1.0)
    delayR.delayTime.value = 0.5625
    const panL = ctx.createStereoPanner()
    panL.pan.value = -0.65
    const panR = ctx.createStereoPanner()
    panR.pan.value = 0.65
    const delayDamp = ctx.createBiquadFilter()
    delayDamp.type = 'lowpass'
    delayDamp.frequency.value = 2100
    const delayFeedback = ctx.createGain()
    delayFeedback.gain.value = 0.35

    delayInput.connect(delayL)
    delayL.connect(panL)
    panL.connect(dryBus)
    panL.connect(reverbInput)
    delayL.connect(delayR)
    delayR.connect(panR)
    panR.connect(dryBus)
    panR.connect(reverbInput)
    delayR.connect(delayDamp)
    delayDamp.connect(delayFeedback)
    delayFeedback.connect(delayL)
    this.delayInput = delayInput

    // Warm LFO-modulated Pad Filter
    const padFilter = ctx.createBiquadFilter()
    padFilter.type = 'lowpass'
    padFilter.frequency.value = this.lightingMode === 'cyber' ? 620 : 860
    padFilter.Q.value = 0.85
    padFilter.connect(dryBus)
    padFilter.connect(reverbInput)
    this.padFilter = padFilter

    const padLfo = ctx.createOscillator()
    padLfo.type = 'sine'
    padLfo.frequency.value = 0.07
    const padLfoGain = ctx.createGain()
    padLfoGain.gain.value = 160
    padLfo.connect(padLfoGain)
    padLfoGain.connect(padFilter.frequency)
    padLfo.start()

    // Sub-Orbital Pink-Noise Air Bed
    const airSource = ctx.createBufferSource()
    airSource.buffer = createPinkNoiseBuffer(ctx, 4.0)
    airSource.loop = true
    const airFilter = ctx.createBiquadFilter()
    airFilter.type = 'bandpass'
    airFilter.frequency.value = 785
    airFilter.Q.value = 1.8
    const airLfo = ctx.createOscillator()
    airLfo.type = 'sine'
    airLfo.frequency.value = 0.045
    const airLfoGain = ctx.createGain()
    airLfoGain.gain.value = 265
    airLfo.connect(airLfoGain)
    airLfoGain.connect(airFilter.frequency)
    const airGain = ctx.createGain()
    airGain.gain.value = 0.012
    airSource.connect(airFilter)
    airFilter.connect(airGain)
    airGain.connect(reverbInput)
    airSource.start()
    airLfo.start()
    this.airSource = airSource

    return ctx
  }

  private startScheduler() {
    if (this.schedulerId !== null || !this.ctx) return
    if (this.nextStepTime < this.ctx.currentTime) {
      this.nextStepTime = this.ctx.currentTime + 0.08
    }
    this.schedulerId = window.setInterval(() => {
      if (!this.ctx || this.ctx.state !== 'running' || this.muted || this.disposed) return
      const now = this.ctx.currentTime
      if (this.nextStepTime < now - 0.5) {
        this.nextStepTime = now + 0.06
      }
      while (this.nextStepTime < now + LOOKAHEAD_SEC) {
        this.scheduleStep(this.stepCount, this.nextStepTime)
        this.nextStepTime += EIGHTH_NOTE_SEC
        this.stepCount += 1
      }
    }, SCHEDULER_INTERVAL_MS)
  }

  private stopScheduler() {
    if (this.schedulerId !== null) {
      window.clearInterval(this.schedulerId)
      this.schedulerId = null
    }
  }

  private scheduleStep(step: number, time: number) {
    const chordIdx = Math.floor(step / STEPS_PER_CHORD) % CHORDS.length
    const localStep = step % STEPS_PER_CHORD
    const chord = CHORDS[chordIdx]

    if (localStep === 0) {
      this.triggerPadChord(chord, time, STEPS_PER_CHORD * EIGHTH_NOTE_SEC)
    }

    if (ARP_STEPS.has(localStep)) {
      const bar = Math.floor(step / STEPS_PER_CHORD)
      const noteIdx = ARP_INDICES[(localStep + bar * 3) % ARP_INDICES.length] % chord.arp.length
      const freq = chord.arp[noteIdx]
      const pan = Math.sin(step * 0.85) * 0.65
      this.triggerGlassDroplet(freq, time, pan, this.duoActive ? 0.095 : 0.07)
    }
  }

  private triggerPadChord(chord: ChordSpec, time: number, barDur: number) {
    const ctx = this.ctx
    const padFilter = this.padFilter
    const reverbInput = this.reverbInput
    if (!ctx || !padFilter || !reverbInput) return

    const totalDur = barDur + 1.6
    const env = ctx.createGain()
    env.gain.setValueAtTime(0.0001, time)
    env.gain.linearRampToValueAtTime(0.11, time + 2.0)
    env.gain.setValueAtTime(0.105, time + barDur - 0.8)
    env.gain.exponentialRampToValueAtTime(0.0001, time + totalDur)
    env.connect(padFilter)

    // Detuned sawtooth + triangle voices per chord tone
    const voiceScale = 1 / Math.max(1, chord.pad.length)
    for (const freq of chord.pad) {
      const vGain = ctx.createGain()
      vGain.gain.value = voiceScale * 0.52
      vGain.connect(env)

      const oscA = ctx.createOscillator()
      oscA.type = 'sawtooth'
      oscA.frequency.setValueAtTime(freq, time)
      oscA.detune.setValueAtTime(-6, time)
      oscA.connect(vGain)
      oscA.start(time)
      oscA.stop(time + totalDur + 0.1)

      const oscB = ctx.createOscillator()
      oscB.type = 'triangle'
      oscB.frequency.setValueAtTime(freq, time)
      oscB.detune.setValueAtTime(6, time)
      oscB.connect(vGain)
      oscB.start(time)
      oscB.stop(time + totalDur + 0.1)
    }

    // Pure sine sub-bass anchor
    const subOsc = ctx.createOscillator()
    subOsc.type = 'sine'
    subOsc.frequency.setValueAtTime(chord.bass, time)
    const subGain = ctx.createGain()
    subGain.gain.setValueAtTime(0.0001, time)
    subGain.gain.linearRampToValueAtTime(0.18, time + 1.2)
    subGain.gain.setValueAtTime(0.16, time + barDur - 0.6)
    subGain.gain.exponentialRampToValueAtTime(0.0001, time + barDur + 0.8)
    subOsc.connect(subGain)
    subGain.connect(padFilter)
    subOsc.start(time)
    subOsc.stop(time + barDur + 0.9)

    // Ethereal high sine harmonic shimmer swell (boosted gently during DuoShow)
    const shimmerPeak = this.duoActive ? 0.042 : 0.018
    for (const freq of chord.shimmer) {
      const sOsc = ctx.createOscillator()
      sOsc.type = 'sine'
      sOsc.frequency.setValueAtTime(freq, time)
      const sGain = ctx.createGain()
      sGain.gain.setValueAtTime(0.0001, time)
      sGain.gain.linearRampToValueAtTime(shimmerPeak, time + 2.2)
      sGain.gain.exponentialRampToValueAtTime(0.0001, time + totalDur + 0.6)
      sOsc.connect(sGain)
      sGain.connect(reverbInput)
      sOsc.start(time)
      sOsc.stop(time + totalDur + 0.7)
    }
  }

  private triggerGlassDroplet(freq: number, time: number, panValue: number, peak: number) {
    const ctx = this.ctx
    const dryBus = this.dryBus
    const reverbInput = this.reverbInput
    const delayInput = this.delayInput
    if (!ctx || !dryBus || !reverbInput || !delayInput) return

    const carrier = ctx.createOscillator()
    carrier.type = 'sine'
    carrier.frequency.setValueAtTime(freq, time)

    const mod = ctx.createOscillator()
    mod.type = 'sine'
    mod.frequency.setValueAtTime(freq * 2, time)

    const modGain = ctx.createGain()
    modGain.gain.setValueAtTime(freq * 0.85, time)
    modGain.gain.exponentialRampToValueAtTime(0.001, time + 0.075)
    mod.connect(modGain)
    modGain.connect(carrier.frequency)

    const env = ctx.createGain()
    env.gain.setValueAtTime(0.0001, time)
    env.gain.linearRampToValueAtTime(peak, time + 0.008)
    env.gain.exponentialRampToValueAtTime(0.0001, time + 0.56)

    const panner = ctx.createStereoPanner()
    panner.pan.setValueAtTime(panValue, time)

    carrier.connect(env)
    env.connect(panner)
    panner.connect(dryBus)
    panner.connect(delayInput)
    panner.connect(reverbInput)

    carrier.start(time)
    mod.start(time)
    carrier.stop(time + 0.62)
    mod.stop(time + 0.1)
  }

  public async start(): Promise<boolean> {
    if (this.disposed) return false
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return false

    if (this.suspendTimerId !== null) {
      window.clearTimeout(this.suspendTimerId)
      this.suspendTimerId = null
    }

    this.muted = false
    if (ctx.state === 'suspended') {
      try {
        await ctx.resume()
      } catch {
        return false
      }
    }

    const running = ctx.state === 'running'
    if (running) {
      this.masterGain.gain.setTargetAtTime(MASTER_TARGET_GAIN, ctx.currentTime, 0.45)
      this.startScheduler()
    }
    return running
  }

  public setMuted(muted: boolean) {
    this.muted = muted
    const ctx = this.ctx
    const masterGain = this.masterGain
    if (!ctx || !masterGain || this.disposed) return

    if (this.suspendTimerId !== null) {
      window.clearTimeout(this.suspendTimerId)
      this.suspendTimerId = null
    }

    if (muted) {
      this.stopScheduler()
      masterGain.gain.setTargetAtTime(0.0, ctx.currentTime, 0.22)
      this.suspendTimerId = window.setTimeout(() => {
        if (this.muted && this.ctx && this.ctx.state === 'running') {
          this.ctx.suspend().catch(() => {})
        }
        this.suspendTimerId = null
      }, 900)
    } else {
      void this.start()
    }
  }

  public setSceneMood(mode: LightingMode, duoActive: boolean) {
    this.lightingMode = mode
    this.duoActive = duoActive
    if (!this.ctx || !this.padFilter || this.disposed) return
    const targetCutoff = (mode === 'cyber' ? 620 : 860) + (duoActive ? 140 : 0)
    this.padFilter.frequency.setTargetAtTime(targetCutoff, this.ctx.currentTime, 0.8)
  }

  public dispose() {
    this.disposed = true
    this.stopScheduler()
    if (this.suspendTimerId !== null) {
      window.clearTimeout(this.suspendTimerId)
      this.suspendTimerId = null
    }
    try {
      this.airSource?.stop()
    } catch {
      // ignore already-stopped node
    }
    this.airSource = null
    if (this.ctx) {
      const toClose = this.ctx
      this.ctx = null
      toClose.close().catch(() => {})
    }
    this.masterGain = null
    this.padFilter = null
    this.dryBus = null
    this.reverbInput = null
    this.delayInput = null
  }
}
