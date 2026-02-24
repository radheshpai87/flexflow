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

const SmartFeatures = () => {
  const ref = useRef(null);
  useReveal(ref);

  const features = [
    { label: 'Recovery Stage Alerts', icon: '🔔', desc: 'Context-aware alerts when you\'re approaching your stage-specific movement limits.' },
    { label: 'Weekly Reports', icon: '📈', desc: 'Beautiful data visualizations of your improvement over time, shareable with your doctor.' },
    { label: 'Goal-Based Plans', icon: '🎯', desc: 'Set targets by week and receive programmatic plans automatically adjusted to your rate of progress.' },
    { label: 'Fatigue Detection', icon: '🧠', desc: 'AI monitors your cadence and form quality to detect fatigue before you push too far.' },
    { label: 'Violation Warnings', icon: '🚨', desc: 'Instant audio and visual alerts when you exceed safe range — protecting you in real time.' },
  ];

  return (
    <section id="smart-features" ref={ref}>
      <div className="container">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.25fr', gap: '6rem', alignItems: 'center' }}>
          {/* Left: text */}
          <div>
            <div className="reveal">
              <span className="tag">Unique Capabilities</span>
              <h2 style={{ marginBottom: '1.5rem' }}>
                Intelligence that <span className="text-gradient">protects you</span>
              </h2>
              <p style={{ marginBottom: '2.5rem', fontSize: '1.05rem' }}>
                FlexFlow's AI doesn't just track — it actively interprets your data and intervenes the moment something could cause harm.
              </p>
              <button className="btn btn-primary">Explore All Features →</button>
            </div>
          </div>

          {/* Right: feature list */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {features.map((f, i) => (
              <div key={i} className={`card reveal reveal-delay-${i + 1}`} style={{ display: 'flex', gap: '1.25rem', alignItems: 'flex-start', padding: '1.25rem 1.5rem' }}>
                <div style={{ fontSize: '1.75rem', flexShrink: 0 }}>{f.icon}</div>
                <div>
                  <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.3rem' }}>{f.label}</h3>
                  <p style={{ margin: 0, fontSize: '0.875rem', lineHeight: 1.6 }}>{f.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
      <style>{`@media (max-width: 900px) { #smart-features .container > div { grid-template-columns: 1fr !important; gap: 3rem !important; } }`}</style>
    </section>
  );
};

export default SmartFeatures;
