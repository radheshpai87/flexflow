import React, { useEffect, useRef } from 'react';

const useReveal = (ref) => {
  useEffect(() => {
    if (!ref.current) return;
    const observer = new IntersectionObserver(
      (entries) => entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('visible'); observer.unobserve(e.target); } }),
      { threshold: 0.12 }
    );
    ref.current.querySelectorAll('.reveal').forEach(el => observer.observe(el));
    return () => observer.disconnect();
  }, []);
};

const About = () => {
  const ref = useRef(null);
  useReveal(ref);

  return (
    <section id="about" ref={ref} style={{ background: 'var(--bg-surface)' }}>
      <div className="divider" />
      <div className="container" style={{ paddingTop: '7rem', paddingBottom: '7rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '5rem', alignItems: 'center' }}>

          {/* Left side: visual */}
          <div className="reveal" style={{ position: 'relative' }}>
            <div className="card" style={{ padding: '2.5rem', background: 'var(--bg-elevated)', borderColor: 'var(--border-subtle)' }}>
              {/* Metrics */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem', marginBottom: '2rem' }}>
                {[
                  { val: '94%', sub: 'Injury Prevention Rate', color: 'var(--blue)' },
                  { val: '3x', sub: 'Faster Recovery', color: 'var(--purple)' },
                  { val: '24/7', sub: 'AI Monitoring', color: 'var(--cyan)' },
                  { val: '120+', sub: 'Exercise Library', color: 'var(--green)' },
                ].map((m, i) => (
                  <div key={i} className="card" style={{ textAlign: 'center', padding: '1.5rem', background: 'var(--bg-card)', borderColor: 'var(--border-subtle)' }}>
                    <div style={{ fontSize: '2rem', fontWeight: 800, letterSpacing: '-0.04em', color: m.color, marginBottom: '0.4rem' }}>{m.val}</div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>{m.sub}</div>
                  </div>
                ))}
              </div>
              <div style={{ padding: '1.25rem', background: 'rgba(59,130,246,0.05)', border: '1px solid var(--border-accent)', borderRadius: '12px', display: 'flex', alignItems: 'center', gap: '1rem' }}>
                <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#10B981', flexShrink: 0, animation: 'pulse-ring 2s infinite' }} />
                <span style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>Live AI analysis now active — monitoring 1,247 active sessions</span>
              </div>
            </div>
            {/* Glow effect */}
            <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', width: '300px', height: '300px', background: 'radial-gradient(circle, rgba(59,130,246,0.1), transparent 70%)', borderRadius: '50%', pointerEvents: 'none', zIndex: -1 }} />
          </div>

          {/* Right side: text */}
          <div>
            <div className="reveal reveal-delay-1">
              <span className="tag">What is FlexFlow?</span>
              <h2 style={{ marginBottom: '1.5rem' }}>
                Your AI Physiotherapist,{' '}
                <span className="text-gradient">Always On</span>
              </h2>
            </div>
            <div className="reveal reveal-delay-2">
              <p style={{ marginBottom: '1.5rem', fontSize: '1.1rem' }}>
                FlexFlow is an AI-based home physiotherapy assistant that uses real-time posture detection to guide your recovery safely, 24 hours a day.
              </p>
              <p style={{ marginBottom: '2.5rem' }}>
                It monitors joint angles, prevents overextension, and ensures you stay within safe movement ranges based on your surgery stage and pain level.
              </p>
              <div style={{ padding: '1.5rem', borderLeft: '3px solid #3B82F6', paddingLeft: '1.5rem', background: 'rgba(59,130,246,0.05)', borderRadius: '0 12px 12px 0' }}>
                <p style={{ margin: 0, fontStyle: 'italic', fontWeight: 500, color: 'var(--text-primary)', fontSize: '1.05rem' }}>
                  "It acts like a virtual physiotherapist at home — always watching, always guiding."
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div className="divider" />

      <style>{`@media (max-width: 768px) { #about .container > div { grid-template-columns: 1fr !important; gap: 3rem !important; } }`}</style>
    </section>
  );
};

export default About;
