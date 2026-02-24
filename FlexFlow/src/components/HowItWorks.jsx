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

const HowItWorks = () => {
  const ref = useRef(null);
  useReveal(ref);

  const steps = [
    { num: '01', icon: '📋', title: 'Enter Medical Details', desc: 'Input your surgery type, recovery stage, and pain level. Our AI tailors everything to you.' },
    { num: '02', icon: '🧮', title: 'AI Sets Safe Limits', desc: 'The system calculates your safe movement angles based on clinical guidelines and your profile.' },
    { num: '03', icon: '📷', title: 'Perform with Live Tracking', desc: 'Your camera tracks real-time joint angles. Get instant audio-visual feedback as you move.' },
    { num: '04', icon: '📊', title: 'Track Your Progress', desc: 'Get detailed weekly reports, trend graphs, and your doctor can review your data anytime.' },
  ];

  return (
    <section id="how-it-works" ref={ref} style={{ background: 'var(--bg-surface)' }}>
      <div className="divider" />
      <div className="container" style={{ paddingTop: '7rem', paddingBottom: '7rem' }}>
        <div className="section-header reveal">
          <span className="tag">Simple Process</span>
          <h2>Up and running in <span className="text-gradient">4 steps</span></h2>
          <p>No complex setup. Just open the app and start your recovery with AI guidance from the first minute.</p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.5rem', position: 'relative' }}>
          {steps.map((step, i) => (
            <div key={i} className={`card reveal reveal-delay-${i + 1}`} style={{ borderColor: 'var(--border-subtle)', position: 'relative' }}>
              {/* Step number */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '1.5rem' }}>
                <div style={{ fontSize: '2.5rem' }}>{step.icon}</div>
                <span style={{ fontSize: '3.5rem', fontWeight: 900, color: 'rgba(255,255,255,0.04)', letterSpacing: '-0.05em', lineHeight: 1 }}>{step.num}</span>
              </div>
              <h3 style={{ fontSize: '1.15rem', fontWeight: 700, marginBottom: '0.75rem' }}>{step.title}</h3>
              <p style={{ margin: 0, fontSize: '0.925rem', lineHeight: 1.65 }}>{step.desc}</p>
              {/* Connector arrow */}
              {i < steps.length - 1 && (
                <div style={{ position: 'absolute', right: '-22px', top: '50%', transform: 'translateY(-50%)', zIndex: 3, color: 'var(--border-visible)', fontSize: '1.2rem', display: 'none' }}>→</div>
              )}
            </div>
          ))}
        </div>
      </div>
      <div className="divider" />
    </section>
  );
};

export default HowItWorks;
