import React, { useEffect, useRef } from 'react';

const useReveal = (ref) => {
  useEffect(() => {
    if (!ref.current) return;
    const observer = new IntersectionObserver(
      (entries) => entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('visible'); observer.unobserve(e.target); } }),
      { threshold: 0.1 }
    );
    ref.current.querySelectorAll('.reveal').forEach(el => observer.observe(el));
    return () => observer.disconnect();
  }, []);
};

const SafetyTrust = () => {
  const ref = useRef(null);
  useReveal(ref);

  return (
    <section id="safety-trust" ref={ref} style={{ background: 'var(--bg-surface)' }}>
      <div className="divider" />
      <div className="container" style={{ paddingTop: '7rem', paddingBottom: '7rem' }}>
        <div className="card reveal" style={{ background: 'var(--bg-elevated)', borderColor: 'var(--border-subtle)', padding: '4rem', textAlign: 'center', maxWidth: '900px', margin: '0 auto', position: 'relative', overflow: 'hidden' }}>
          {/* Decorative glow */}
          <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: '600px', height: '300px', background: 'radial-gradient(ellipse, rgba(59,130,246,0.08), transparent 70%)', pointerEvents: 'none' }} />
          
          <span className="tag" style={{ marginBottom: '2rem' }}>Safety & Trust</span>
          <h2 style={{ marginBottom: '3rem' }}>Built on <span className="text-gradient">clinical principles</span></h2>
          
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '2rem', marginBottom: '3rem' }}>
            {[
              {
                icon: (
                  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
                  </svg>
                ),
                title: 'Physiotherapy Principles',
                desc: 'Every algorithm is validated against clinical rehabilitation protocols.'
              },
              {
                icon: (
                  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
                    <circle cx="12" cy="12" r="3"/>
                  </svg>
                ),
                title: 'Privacy-First Analysis',
                desc: 'All motion data is processed on-device. Nothing leaves your phone.'
              },
              {
                icon: (
                  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>
                    <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                  </svg>
                ),
                title: 'Data Security',
                desc: 'Your health data is encrypted end-to-end and never sold.'
              },
            ].map((item, i) => (
              <div key={i} className={`reveal reveal-delay-${i+1}`} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '1rem' }}>
                <div style={{ width: '60px', height: '60px', borderRadius: '16px', background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.25)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#60A5FA' }}>
                  {item.icon}
                </div>
                <h3 style={{ fontSize: '1.05rem', fontWeight: 700 }}>{item.title}</h3>
                <p style={{ fontSize: '0.875rem', textAlign: 'center', margin: 0 }}>{item.desc}</p>
              </div>
            ))}
          </div>

          <div className="reveal reveal-delay-4" style={{ padding: '1.25rem 1.75rem', background: 'rgba(245,158,11,0.06)', border: '1px solid rgba(245,158,11,0.2)', borderRadius: '12px', textAlign: 'left', fontSize: '0.875rem', color: 'var(--text-muted)', lineHeight: 1.65, display: 'flex', gap: '0.85rem', alignItems: 'flex-start' }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0, marginTop: '1px' }}>
              <path d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
            </svg>
            <span><strong style={{ color: '#FCD34D' }}>Medical Disclaimer:</strong> FlexFlow is a rehabilitation assistance tool and is <em>not</em> a replacement for professional medical advice, diagnosis, or treatment. Always consult your physician or licensed physiotherapist before beginning any physical therapy program.</span>
          </div>
        </div>
      </div>
      <div className="divider" />
    </section>
  );
};

export default SafetyTrust;
