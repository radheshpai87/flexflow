import React, { useEffect, useRef, useState } from 'react';

/* ─── Particle canvas ─── */
const ParticleBg = () => {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current; if (!cv) return;
    const ctx = cv.getContext('2d'); let id;
    const pts = Array.from({ length: 55 }, () => ({
      x: Math.random(), y: Math.random(),
      vx: (Math.random() - 0.5) * 0.00018, vy: (Math.random() - 0.5) * 0.00018,
      r: Math.random() * 1.3 + 0.4, h: Math.random() > 0.5 ? 220 : 270, a: Math.random() * 0.4 + 0.1,
    }));
    let w, h;
    const resize = () => { w = cv.width = cv.offsetWidth; h = cv.height = cv.offsetHeight; };
    resize(); window.addEventListener('resize', resize);
    const tick = () => {
      ctx.clearRect(0, 0, w, h);
      pts.forEach(p => {
        p.x = (p.x + p.vx + 1) % 1; p.y = (p.y + p.vy + 1) % 1;
        ctx.beginPath(); ctx.arc(p.x * w, p.y * h, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `hsla(${p.h},80%,72%,${p.a})`; ctx.fill();
      });
      for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) {
        const dx = (pts[i].x - pts[j].x) * w, dy = (pts[i].y - pts[j].y) * h, d = Math.hypot(dx, dy);
        if (d < 100) { ctx.beginPath(); ctx.moveTo(pts[i].x * w, pts[i].y * h); ctx.lineTo(pts[j].x * w, pts[j].y * h); ctx.strokeStyle = `rgba(139,92,246,${0.06 * (1 - d / 100)})`; ctx.lineWidth = .5; ctx.stroke(); }
      }
      id = requestAnimationFrame(tick);
    };
    tick();
    return () => { cancelAnimationFrame(id); window.removeEventListener('resize', resize); };
  }, []);
  return <canvas ref={ref} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }} />;
};

/* ─── Arm geometry calculator ─── */
// Returns elbow and wrist position for one arm, given shoulder, a swing angle,
// and a flexion angle (the angle we DISPLAY)
const calcArm = (sx, sy, side, flexDeg, swingDeg) => {
  const UPPER = 72, FORE = 60;
  // Upper arm hangs ~80° from horizontal (pointing downward)
  const baseAngle = side === 'r' ? Math.PI * 0.52 : Math.PI * 0.48;
  const ua = baseAngle + (swingDeg * Math.PI / 180);
  const ex = sx + UPPER * Math.cos(ua);
  const ey = sy + UPPER * Math.sin(ua);
  // Forearm goes at ua + (PI - flexRad) rotated in side-appropriate direction
  const flexRad = (flexDeg * Math.PI) / 180;
  const sign = side === 'r' ? 1 : -1;
  const fa = ua - sign * (Math.PI - flexRad);
  const wx = ex + FORE * Math.cos(fa);
  const wy = ey + FORE * Math.sin(fa);
  return { elbow: { x: ex, y: ey }, wrist: { x: wx, y: wy } };
};

/* ─── SCRIPTED ANIMATION PHASES ─── */
// Each phase: [startTime(s), endTime(s), handler(t_local_0..1) -> state]
const CYCLE = 16; // seconds per loop

const getAnimState = (t) => {
  const phase = (t % CYCLE) / CYCLE; // 0..1

  // ── Smoothstep easing ──
  const ease = x => x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2;

  /* Phase breakdown (0..1):
     0.00 – 0.10  → Neutral: flex=90, swing=0  (resting, green)
     0.10 – 0.35  → Flexion:  flex 90 → 50   (arm bending in)
     0.35 – 0.45  → Hold at 50° (deep flex)
     0.45 – 0.65  → Extension: flex 50 → 145° (straightening, enters warning zone)
     0.65 – 0.75  → Warning hold at 145°
     0.75 – 0.85  → Return: flex 145 → 90°
     0.85 – 1.00  → Pronation/supination phase: flex~95°, pronation 0→1→0
  */

  let flexR = 90, flexL = 90, swingR = 0, swingL = 0;
  let pronation = 0;
  let phaseLabel = 'FLEXION';

  if (phase < 0.10) {
    // Neutral rest
    flexR = 90; flexL = 88; swingR = 3; swingL = -2;
    phaseLabel = 'NEUTRAL';
  } else if (phase < 0.35) {
    // Flexion: flex deep down to 50°
    const p = ease((phase - 0.10) / 0.25);
    flexR = 90 - p * 42;
    flexL = 88 - p * 38;
    swingR = 3 + p * 8; swingL = -2 - p * 6;
    phaseLabel = 'FLEXION ↓';
  } else if (phase < 0.45) {
    // Hold deep flex
    flexR = 48; flexL = 50; swingR = 11; swingL = -8;
    phaseLabel = 'HOLD';
  } else if (phase < 0.65) {
    // Extension → approaches/exceeds safe limit (120°)
    const p = ease((phase - 0.45) / 0.20);
    flexR = 48 + p * 98;   // 48 → 146
    flexL = 50 + p * 90;   // 50 → 140
    swingR = 11 - p * 12; swingL = -8 + p * 9;
    phaseLabel = flexR > 120 ? 'EXTENSION ⚠' : 'EXTENSION ↑';
  } else if (phase < 0.75) {
    // Hold warning
    flexR = 146; flexL = 140; swingR = -1; swingL = 1;
    phaseLabel = '⚠ LIMIT EXCEEDED';
  } else if (phase < 0.85) {
    // Return to neutral
    const p = ease((phase - 0.75) / 0.10);
    flexR = 146 - p * 56;
    flexL = 140 - p * 52;
    swingR = -1 + p * 4; swingL = 1 - p * 3;
    phaseLabel = 'RETURNING';
  } else {
    // Pronation / supination
    const p = (phase - 0.85) / 0.15;
    const wave = Math.sin(p * Math.PI * 4); // 2 full rotations
    pronation = wave;
    flexR = 90 + wave * 5; // slight flex change to accompany rotation
    flexL = 90 - wave * 4;
    swingR = 3 + wave * 3; swingL = -2 - wave * 2;
    phaseLabel = wave > 0 ? 'PRONATION ↻' : 'SUPINATION ↺';
  }

  const armR = calcArm(215, 105, 'r', flexR, swingR);
  const armL = calcArm(125, 105, 'l', flexL, swingL);

  // Displayed angle = average of both arms (rounded)
  const currentAngle = Math.round((flexR + flexL) / 2);
  const MAX_SAFE = 120;
  const isWarning = currentAngle > MAX_SAFE;

  // Fatigue: increases with angle, rises faster when over limit
  const fatigue = Math.max(12, Math.min(98,
    Math.round(10 + ((currentAngle / 160) ** 1.8) * 75)
  ));
  const postureOk = !isWarning;

  return {
    armR, armL,
    flexR: Math.round(flexR), flexL: Math.round(flexL),
    currentAngle, isWarning, postureOk, fatigue, pronation, phaseLabel,
    angleColor: currentAngle <= 90 ? '#10B981' : currentAngle <= MAX_SAFE ? '#3B82F6' : '#EF4444',
    angleStatus: currentAngle <= 90 ? 'Optimal Range' : currentAngle <= MAX_SAFE ? 'Safe Range' : '⚠ Exceeds Limit',
    fatigueColor: fatigue < 40 ? '#10B981' : fatigue < 65 ? '#F59E0B' : '#EF4444',
    fatigueLabel: fatigue < 40 ? 'Low stress' : fatigue < 65 ? 'Moderate' : 'High – rest!',
    pronation,
  };
};

/* ─── Animated Product Mockup ─── */
const ProductMockup = () => {
  const [state, setState] = useState(() => getAnimState(0));
  const startRef = useRef(null);
  const rafRef = useRef(null);

  useEffect(() => {
    const tick = (now) => {
      if (!startRef.current) startRef.current = now;
      const t = (now - startRef.current) / 1000; // seconds
      setState(getAnimState(t));
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, []);

  const S = state;
  const MAX_SAFE = 120;

  // Fixed skeleton joints
  const F = {
    head:  { x: 170, y: 44 },
    neck:  { x: 170, y: 77 },
    lShoulder: { x: 125, y: 105 },
    rShoulder: { x: 215, y: 105 },
    lHip:  { x: 142, y: 218 },  rHip:  { x: 198, y: 218 },
    lKnee: { x: 135, y: 312 }, rKnee: { x: 207, y: 308 },
    lAnkle:{ x: 128, y: 398 }, rAnkle:{ x: 215, y: 395 },
  };

  // Animated joints
  const J = {
    ...F,
    lElbow: S.armL.elbow, lWrist: S.armL.wrist,
    rElbow: S.armR.elbow, rWrist: S.armR.wrist,
  };

  const bones = [
    ['head','neck'],
    ['neck','lShoulder'], ['neck','rShoulder'],
    ['lShoulder','lElbow'], ['lElbow','lWrist'],
    ['rShoulder','rElbow'], ['rElbow','rWrist'],
    ['lShoulder','lHip'], ['rShoulder','rHip'],
    ['lHip','rHip'],
    ['lHip','lKnee'], ['lKnee','lAnkle'],
    ['rHip','rKnee'], ['rKnee','rAnkle'],
  ];

  const isArmBone = (a, b) => [a, b].some(n => ['Elbow','Wrist','Shoulder'].some(k => n.includes(k)));

  const armColor = S.isWarning ? '#EF4444' : '#38BDF8';
  const jointColor = S.isWarning ? '#EF4444' : '#38BDF8';

  // Pronation visual: shrink forearm height proportionally (3D rotation illusion)
  const pronateScale = 1 - Math.abs(S.pronation) * 0.3;

  return (
    <div style={{ width: '100%', background: '#060B18', border: '1px solid rgba(59,130,246,0.18)', borderRadius: '20px', overflow: 'hidden', boxShadow: '0 0 0 1px rgba(255,255,255,0.04) inset, 0 40px 100px rgba(0,0,0,0.7), 0 0 80px rgba(59,130,246,0.12)' }}>
      {/* Window chrome */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '0.75rem 1.25rem', background: 'rgba(0,0,0,0.35)', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
        {['#EF4444','#F59E0B','#10B981'].map((c, i) => <div key={i} style={{ width: '10px', height: '10px', borderRadius: '50%', background: c, opacity: 0.8 }} />)}
        <span style={{ marginLeft: 'auto', fontSize: '0.7rem', color: 'rgba(148,163,184,0.45)', fontFamily: 'monospace' }}>flexflow.ai — live demo</span>
      </div>

      {/* Two-panel layout */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.3fr 1fr', minHeight: '460px' }}>

        {/* LEFT: skeleton view */}
        <div style={{ position: 'relative', background: 'linear-gradient(160deg, #0B1628 0%, #060B18 100%)', borderRight: '1px solid rgba(255,255,255,0.05)', overflow: 'hidden' }}>
          {/* Grid */}
          <div style={{ position: 'absolute', inset: 0, backgroundImage: 'linear-gradient(rgba(59,130,246,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(59,130,246,0.04) 1px, transparent 1px)', backgroundSize: '28px 28px' }} />
          {/* Radial glow */}
          <div style={{ position: 'absolute', top: '45%', left: '45%', transform: 'translate(-50%,-50%)', width: '260px', height: '360px', background: `radial-gradient(ellipse, rgba(${S.isWarning ? '239,68,68' : '59,130,246'},0.07) 0%, transparent 70%)`, transition: 'background 0.5s', pointerEvents: 'none' }} />

          {/* Scan line */}
          <div style={{ position: 'absolute', left: 0, right: 0, height: '2.5px', zIndex: 5, background: 'linear-gradient(90deg, transparent, rgba(56,189,248,0.8), rgba(139,92,246,0.5), transparent)', boxShadow: '0 0 14px rgba(56,189,248,0.7)', animation: 'scan 3.5s ease-in-out infinite' }} />

          {/* Dynamic phase badge */}
          <div style={{ position: 'absolute', top: 12, left: 12, zIndex: 6, display: 'flex', alignItems: 'center', gap: '6px', padding: '4px 10px', borderRadius: '999px', background: 'rgba(0,0,0,0.65)', border: `1px solid rgba(${S.isWarning ? '239,68,68' : '56,189,248'},0.3)`, backdropFilter: 'blur(10px)', fontSize: '0.65rem', fontWeight: 700, color: S.isWarning ? '#FCA5A5' : '#7DD3FC', letterSpacing: '0.05em', transition: 'all 0.3s', whiteSpace: 'nowrap' }}>
            <div style={{ width: '7px', height: '7px', borderRadius: '50%', background: S.isWarning ? '#EF4444' : '#10B981', animation: 'pulse-ring 1.5s infinite', flexShrink: 0 }} />
            {S.phaseLabel}
          </div>

          {/* Floating angle bubble near right elbow */}
          <div style={{
            position: 'absolute',
            left: `calc(${(J.rElbow.x / 340) * 100}% + 18px)`,
            top: `calc(${(J.rElbow.y / 480) * 100}% - 14px)`,
            zIndex: 7,
            padding: '3px 8px',
            borderRadius: '6px',
            background: `rgba(${S.isWarning ? '239,68,68' : '16,185,129'},0.15)`,
            border: `1px solid ${S.isWarning ? '#EF4444' : '#10B981'}`,
            fontSize: '0.72rem', fontWeight: 800, color: S.isWarning ? '#FCA5A5' : '#6EE7B7',
            fontFamily: 'monospace', transition: 'all 0.1s linear',
            pointerEvents: 'none',
          }}>
            {S.currentAngle}°
          </div>

          {/* Pronation indicator */}
          {Math.abs(S.pronation) > 0.2 && (
            <div style={{ position: 'absolute', bottom: 14, left: '50%', transform: 'translateX(-50%)', zIndex: 6, padding: '4px 10px', borderRadius: '999px', background: 'rgba(139,92,246,0.15)', border: '1px solid rgba(139,92,246,0.4)', fontSize: '0.65rem', fontWeight: 700, color: '#A78BFA', letterSpacing: '0.05em', whiteSpace: 'nowrap' }}>
              {S.pronation > 0 ? '↻ PRONATION' : '↺ SUPINATION'} — FOREARM ROTATION
            </div>
          )}

          {/* SVG skeleton */}
          <svg viewBox="0 0 340 480" style={{ width: '100%', height: '100%', padding: '12px', position: 'relative', zIndex: 4, userSelect: 'none' }}>
            <defs>
              <filter id="glow-a"><feGaussianBlur stdDeviation="4" result="b"/><feComposite in="SourceGraphic" in2="b" operator="over"/></filter>
              <filter id="glow-g"><feGaussianBlur stdDeviation="3" result="b"/><feComposite in="SourceGraphic" in2="b" operator="over"/></filter>
            </defs>

            {/* Bones */}
            {bones.map(([a, b], i) => {
              const arm = isArmBone(a, b);
              // For pronation: apply Y-scale on forearm segments
              const isPronatable = arm && (a.includes('Elbow') || b.includes('Elbow') || a.includes('Wrist') || b.includes('Wrist'));
              const ax = J[a]?.x, ay = J[a]?.y, bx = J[b]?.x, by = J[b]?.y;
              if (ax == null) return null;
              // Pronation illusion: slightly squish the segment midpoint Y
              let midy = (ay + by) / 2;
              if (isPronatable) midy = (ay + by) / 2 * pronateScale + (ay + by) / 2 * (1 - pronateScale);
              return arm ? (
                <polyline key={i} points={`${ax},${ay} ${(ax + bx) / 2},${isPronatable ? midy * pronateScale + (ay + by) / 2 * (1 - pronateScale) : (ay + by) / 2} ${bx},${by}`}
                  stroke={armColor} strokeWidth="2.8" fill="none" filter="url(#glow-a)" strokeOpacity="0.85"
                  style={{ transition: 'stroke 0.3s' }}
                />
              ) : (
                <line key={i} x1={ax} y1={ay} x2={bx} y2={by} stroke="rgba(56,189,248,0.75)" strokeWidth="2" />
              );
            })}

            {/* Arc at right elbow showing the bend angle */}
            {(() => {
              const sh = J.rShoulder, el = J.rElbow, wr = J.rWrist;
              const len = 30;
              const uaAngle = Math.atan2(el.y - sh.y, el.x - sh.x);
              const faAngle = Math.atan2(wr.y - el.y, wr.x - el.x);
              // Compute arc endpoints
              const ax1 = el.x + len * Math.cos(uaAngle + Math.PI);
              const ay1 = el.y + len * Math.sin(uaAngle + Math.PI);
              const ax2 = el.x + len * Math.cos(faAngle);
              const ay2 = el.y + len * Math.sin(faAngle);
              const arcColor = S.isWarning ? '#EF4444' : '#10B981';
              return (
                <g>
                  <path d={`M ${ax1} ${ay1} Q ${el.x} ${el.y} ${ax2} ${ay2}`}
                    stroke={arcColor} strokeWidth="3" fill="none" filter="url(#glow-g)" strokeOpacity="0.9"
                    style={{ transition: 'stroke 0.3s' }} />
                  {/* Mirror on left elbow */}
                </g>
              );
            })()}

            {/* Arc at left elbow */}
            {(() => {
              const sh = J.lShoulder, el = J.lElbow, wr = J.lWrist;
              const len = 28;
              const uaAngle = Math.atan2(el.y - sh.y, el.x - sh.x);
              const faAngle = Math.atan2(wr.y - el.y, wr.x - el.x);
              const ax1 = el.x + len * Math.cos(uaAngle + Math.PI);
              const ay1 = el.y + len * Math.sin(uaAngle + Math.PI);
              const ax2 = el.x + len * Math.cos(faAngle);
              const ay2 = el.y + len * Math.sin(faAngle);
              const arcColor = S.isWarning ? '#EF4444' : '#10B981';
              return (
                <path d={`M ${ax1} ${ay1} Q ${el.x} ${el.y} ${ax2} ${ay2}`}
                  stroke={arcColor} strokeWidth="3" fill="none" filter="url(#glow-g)" strokeOpacity="0.8"
                  style={{ transition: 'stroke 0.3s' }} />
              );
            })()}

            {/* Joints */}
            {Object.entries(J).map(([name, { x, y }]) => {
              if (!x || !y) return null;
              const arm = ['lElbow','rElbow','lWrist','rWrist','lShoulder','rShoulder'].includes(name);
              const knee = name.includes('Knee');
              const color = arm ? jointColor : knee ? '#10B981' : '#38BDF8';
              const r = arm ? 5.5 : knee ? 5.5 : 3.5;
              return (
                <g key={name}>
                  {(arm || knee) && <circle cx={x} cy={y} r={r + 5} fill="none" stroke={color} strokeWidth="1.2" opacity="0.3" />}
                  <circle cx={x} cy={y} r={r} fill={color} stroke="white" strokeWidth="1.5" filter="url(#glow-a)" style={{ transition: 'fill 0.3s' }} />
                </g>
              );
            })}

            {/* Head */}
            <circle cx={F.head.x} cy={F.head.y} r="22" fill="none" stroke="rgba(56,189,248,0.28)" strokeWidth="1.5" />
          </svg>
        </div>

        {/* RIGHT: Live data panel */}
        <div style={{ padding: '1.4rem', display: 'flex', flexDirection: 'column', gap: '0.9rem', background: '#0A0F1E', overflow: 'hidden' }}>

          {/* Session header */}
          <div style={{ paddingBottom: '0.85rem', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
            <div style={{ fontSize: '0.62rem', color: 'rgba(148,163,184,0.38)', textTransform: 'uppercase', letterSpacing: '0.1em', marginBottom: '0.2rem' }}>Live Session</div>
            <div style={{ fontWeight: 700, fontSize: '0.95rem', color: '#F1F5F9' }}>Post-Surgery Rehab · Week 2</div>
          </div>

          {/* Posture status */}
          <div style={{ padding: '0.85rem', borderRadius: '12px', background: `rgba(${S.postureOk ? '16,185,129' : '239,68,68'},0.07)`, border: `1px solid rgba(${S.postureOk ? '16,185,129' : '239,68,68'},0.22)`, display: 'flex', alignItems: 'center', gap: '0.75rem', transition: 'all 0.4s ease' }}>
            <div style={{ width: '34px', height: '34px', borderRadius: '10px', background: `rgba(${S.postureOk ? '16,185,129' : '239,68,68'},0.15)`, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, transition: 'all 0.4s' }}>
              {S.postureOk
                ? <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#10B981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                : <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#EF4444" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 9v2m0 4h.01"/><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/></svg>
              }
            </div>
            <div>
              <div style={{ fontSize: '0.62rem', color: `rgba(${S.postureOk ? '16,185,129' : '239,68,68'},0.7)`, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Posture Alignment</div>
              <div style={{ fontSize: '1.1rem', fontWeight: 800, color: S.postureOk ? '#10B981' : '#EF4444', transition: 'color 0.4s' }}>
                {S.postureOk ? 'Correct' : 'Adjust Angle'}
              </div>
            </div>
          </div>

          {/* Metrics */}
          {[
            { label: 'Current Angle', value: `${S.currentAngle}°`, sub: S.angleStatus, color: S.angleColor, pct: Math.min(100, (S.currentAngle / 150) * 100) },
            { label: 'Max Safe Limit', value: `${MAX_SAFE}°`, sub: 'Dr. Approved', color: '#3B82F6', pct: 100 },
            { label: 'Fatigue Index', value: `${S.fatigue}%`, sub: S.fatigueLabel, color: S.fatigueColor, pct: S.fatigue },
          ].map((m) => (
            <div key={m.label} style={{ padding: '0.8rem', borderRadius: '11px', background: 'rgba(255,255,255,0.025)', border: '1px solid rgba(255,255,255,0.055)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '0.55rem' }}>
                <div>
                  <div style={{ fontSize: '0.58rem', color: 'rgba(148,163,184,0.42)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: '1px' }}>{m.label}</div>
                  <div style={{ fontSize: '1.5rem', fontWeight: 900, color: m.color, letterSpacing: '-0.05em', lineHeight: 1.1, transition: 'color 0.3s' }}>{m.value}</div>
                </div>
                <div style={{ fontSize: '0.65rem', color: m.color, fontWeight: 600, opacity: 0.8, textAlign: 'right', maxWidth: '80px', lineHeight: 1.3, transition: 'color 0.3s' }}>{m.sub}</div>
              </div>
              <div style={{ height: '4px', borderRadius: '2px', background: 'rgba(255,255,255,0.05)', overflow: 'hidden' }}>
                <div style={{ height: '100%', width: `${m.pct}%`, borderRadius: '2px', background: `linear-gradient(90deg, ${m.color}99, ${m.color})`, boxShadow: `0 0 8px ${m.color}55`, transition: 'width 0.15s linear, background 0.3s' }} />
              </div>
            </div>
          ))}

          {/* Rep counter */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
            {[{ label: 'Reps Done', value: '8 / 12' }, { label: 'Sets', value: '2 / 3' }].map(s => (
              <div key={s.label} style={{ padding: '0.7rem', borderRadius: '10px', background: 'rgba(255,255,255,0.022)', border: '1px solid rgba(255,255,255,0.05)', textAlign: 'center' }}>
                <div style={{ fontSize: '0.56rem', color: 'rgba(148,163,184,0.36)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: '0.25rem' }}>{s.label}</div>
                <div style={{ fontSize: '1rem', fontWeight: 700, color: '#F1F5F9' }}>{s.value}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Status bar */}
      <div style={{ padding: '0.6rem 1.5rem', background: 'rgba(0,0,0,0.25)', borderTop: '1px solid rgba(255,255,255,0.05)', display: 'flex', alignItems: 'center', fontSize: '0.68rem', color: 'rgba(148,163,184,0.35)', fontFamily: 'monospace' }}>
        <span>🔒 On-device AI · Privacy Protected</span>
        <span style={{ marginLeft: 'auto' }}>FlexFlow v2.1</span>
      </div>
    </div>
  );
};

/* ─── Hero Section ─── */
const Hero = () => (
  <>
    <style>{`
      .hs{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:9rem 2rem 5rem;text-align:center;position:relative;overflow:hidden}
      .hm{position:absolute;inset:0;background:var(--gradient-hero);animation:mesh-move 22s ease-in-out infinite}
      .hg{position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.02) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.02) 1px,transparent 1px);background-size:56px 56px;pointer-events:none}
      .heb{display:inline-flex;align-items:center;gap:.5rem;padding:.4rem 1rem;border-radius:999px;font-size:.75rem;font-weight:700;text-transform:uppercase;letter-spacing:.08em;background:rgba(59,130,246,.08);border:1px solid rgba(59,130,246,.3);color:#60A5FA;margin-bottom:2.25rem;animation:fadeInUp .6s ease both}
      .hh1{font-size:clamp(2.8rem,5.5vw,4.75rem);font-weight:900;letter-spacing:-.04em;line-height:1.08;margin-bottom:1.75rem;animation:fadeInUp .65s 100ms ease both}
      .htag{font-size:clamp(.95rem,1.7vw,1.15rem);color:rgba(148,163,184,.85);max-width:540px;margin:0 auto 3rem;line-height:1.8;animation:fadeInUp .65s 180ms ease both}
      .hact{display:flex;align-items:center;justify-content:center;gap:1rem;flex-wrap:wrap;animation:fadeInUp .65s 260ms ease both;margin-bottom:1.25rem}
      .hnote{font-size:.78rem;color:rgba(148,163,184,.38);animation:fadeInUp .65s 320ms ease both;margin-bottom:4.5rem}
      .hstat{display:flex;align-items:center;justify-content:center;gap:3.5rem;flex-wrap:wrap;padding-top:2.75rem;margin-bottom:4.5rem;border-top:1px solid rgba(255,255,255,.06);animation:fadeInUp .65s 360ms ease both}
      .hsv{font-size:1.85rem;font-weight:900;letter-spacing:-.05em;background:linear-gradient(135deg,#F1F5F9,rgba(148,163,184,.65));-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
      .hsl{font-size:.75rem;color:rgba(148,163,184,.42);margin-top:.15rem}
      .hv{position:relative;z-index:2;width:100%;max-width:960px;margin:0 auto;animation:fadeInUp .8s 300ms ease both}
      @keyframes fadeInUp{from{opacity:0;transform:translateY(26px)}to{opacity:1;transform:translateY(0)}}
      @keyframes pulse-ring{0%,100%{box-shadow:0 0 0 0 rgba(59,130,246,.5)}70%{box-shadow:0 0 0 7px transparent}}
      @media(max-width:640px){.hstat{gap:2rem}.hh1{font-size:2.4rem}}
    `}</style>

    <section className="hs">
      <div className="hm" />
      <ParticleBg />
      <div className="hg" />

      <div style={{ position: 'relative', zIndex: 2 }}>
        <div className="heb">
          <div style={{ width: 6, height: 6, borderRadius: '50%', background: '#3B82F6', animation: 'pulse-ring 2s infinite' }} />
          FlexFlow AI · Open Beta
        </div>
        <h1 className="hh1">
          Your AI Physiotherapist,<br />
          <span style={{ background: 'linear-gradient(135deg,#60A5FA 0%,#A78BFA 50%,#34D399 100%)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent', backgroundClip: 'text' }}>
            Always Watching.
          </span>
        </h1>
        <p className="htag">Real-time AI posture detection that guides your rehabilitation after surgery or injury — safely, precisely, at home.</p>
        <div className="hact">
          <button className="btn btn-primary" style={{ padding: '1rem 2.25rem', fontSize: '1rem' }}>
            Start Your Recovery
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ marginLeft: 4 }}><path d="M5 12h14M12 5l7 7-7 7"/></svg>
          </button>
          <button className="btn btn-ghost" style={{ padding: '1rem 2.25rem', fontSize: '1rem' }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="rgba(255,255,255,0.5)" stroke="none"><path d="M8 5v14l11-7z"/></svg>
            Watch Demo
          </button>
        </div>
        <p className="hnote">Free to start · No equipment needed · Works on any device</p>
        <div className="hstat">
          {[{v:'98%',l:'Safety compliance'},{v:'10K+',l:'Active patients'},{v:'4.9★',l:'Average rating'},{v:'<200ms',l:'Detection latency'}].map((s,i) => (
            <div key={i} style={{ textAlign: 'center' }}>
              <div className="hsv">{s.v}</div>
              <div className="hsl">{s.l}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="hv"><ProductMockup /></div>
    </section>
  </>
);

export default Hero;
