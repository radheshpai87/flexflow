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

const Audience = () => {
  const ref = useRef(null);
  useReveal(ref);

  const groups = [
    { icon: '🦴', title: 'Post-Surgery Patients', desc: 'Knee, shoulder, hip, and spine recovery with surgeon-aligned movement limits.', accentColor: '#3B82F6' },
    { icon: '🧬', title: 'Back & Neck Pain', desc: 'Chronic pain management with gentle, progressive exercise tracking.', accentColor: '#8B5CF6' },
    { icon: '🩹', title: 'Injury Rehabilitation', desc: 'Sports injuries, muscular tears, and ligament rehab guided by AI.', accentColor: '#06B6D4' },
    { icon: '🧘‍♀️', title: 'Preventive Care', desc: 'Desk workers and athletes correcting posture before problems arise.', accentColor: '#10B981' },
  ];

  return (
    <section id="audience" ref={ref} style={{ background: 'var(--bg-surface)' }}>
      <div className="divider" />
      <div className="container" style={{ paddingTop: '7rem', paddingBottom: '7rem' }}>
        <div className="section-header reveal">
          <span className="tag">Who Is It For?</span>
          <h2>Designed for <span className="text-gradient">every recovery</span></h2>
          <p>Whether you're recovering from major surgery or just want to move better, FlexFlow adapts to your exact needs.</p>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.5rem' }}>
          {groups.map((g, i) => (
            <div key={i} className={`card reveal reveal-delay-${i + 1}`} style={{ textAlign: 'center', borderColor: 'var(--border-subtle)' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1.25rem' }}>{g.icon}</div>
              <h3 style={{ fontSize: '1.15rem', marginBottom: '0.75rem', fontWeight: 700 }}>{g.title}</h3>
              <p style={{ margin: 0, fontSize: '0.9rem' }}>{g.desc}</p>
              <div style={{ marginTop: '1.5rem', height: '2px', background: `linear-gradient(90deg, transparent, ${g.accentColor}, transparent)`, borderRadius: '2px' }} />
            </div>
          ))}
        </div>
      </div>
      <div className="divider" />
    </section>
  );
};

export default Audience;
