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

const Features = () => {
  const ref = useRef(null);
  useReveal(ref);

  const features = [
    {
      title: 'AI Posture Detection',
      desc: 'Real-time joint angle tracking with instant correction feedback using computer vision.',
      icon: (
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="10"/><path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
        </svg>
      ),
      accentColor: '#3B82F6',
    },
    {
      title: 'Surgery-Based Limits',
      desc: 'Automatically sets safe movement angles depending on your exact recovery stage.',
      icon: (
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
        </svg>
      ),
      accentColor: '#8B5CF6',
    },
    {
      title: 'Smart Monitoring',
      desc: 'Tracks daily routine, repetitions, sets, and long-term progress with beautiful insights.',
      icon: (
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
        </svg>
      ),
      accentColor: '#06B6D4',
    },
    {
      title: 'Personalized Plans',
      desc: 'Customized exercise routines based on your injury type, pain level, and recovery phase.',
      icon: (
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>
          <rect x="8" y="2" width="8" height="4" rx="1" ry="1"/><path d="M9 14h6M9 10h6M9 18h6"/>
        </svg>
      ),
      accentColor: '#10B981',
    },
  ];

  return (
    <section id="features" ref={ref}>
      <div className="container">
        <div className="section-header reveal">
          <span className="tag">What We Provide</span>
          <h2>Everything you need to <span className="text-gradient">recover safely</span></h2>
          <p>Four intelligent pillars working together to make your rehabilitation as safe, effective, and motivating as possible.</p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1.5rem' }}>
          {features.map((f, i) => (
            <div key={i} className={`card reveal reveal-delay-${i + 1}`} style={{ borderColor: 'var(--border-subtle)' }}>
              {/* Top accent line */}
              <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '2px', background: `linear-gradient(90deg, transparent, ${f.accentColor}, transparent)`, borderRadius: '20px 20px 0 0' }} />

              <div className="icon-box" style={{ background: `rgba(${f.accentColor.replace('#','').match(/.{2}/g).map(h=>parseInt(h,16)).join(',')},0.12)`, borderColor: `rgba(${f.accentColor.replace('#','').match(/.{2}/g).map(h=>parseInt(h,16)).join(',')},0.25)`, color: f.accentColor }}>
                {f.icon}
              </div>
              <h3 style={{ fontSize: '1.2rem', marginBottom: '0.75rem', fontWeight: 700 }}>{f.title}</h3>
              <p style={{ margin: 0, fontSize: '0.95rem', lineHeight: 1.65 }}>{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default Features;
