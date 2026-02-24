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

const Stars = () => (
  <div style={{ display: 'flex', gap: '2px', marginBottom: '1rem' }}>
    {[...Array(5)].map((_, i) => (
      <svg key={i} width="16" height="16" viewBox="0 0 24 24" fill="#F59E0B" stroke="none">
        <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
      </svg>
    ))}
  </div>
);

const Testimonials = () => {
  const ref = useRef(null);
  useReveal(ref);

  const testimonials = [
    {
      text: "FlexFlow felt like having my physical therapist in my living room. The real-time angle feedback gave me confidence to push my limits safely after my knee replacement.",
      name: "Sarah J.",
      role: "Post-ACL Surgery",
      initials: "SJ",
      color: '#3B82F6',
    },
    {
      text: "My chronic back pain journey changed completely. Knowing my exact safe range every session means I no longer second-guess my form. The weekly reports are genuinely insightful.",
      name: "Michael R.",
      role: "Chronic Back Pain",
      initials: "MR",
      color: '#8B5CF6',
    },
    {
      text: "The fatigue detection is what surprises me most. It caught that I was overcompensating with my opposite shoulder before I even felt it. That kind of intelligence is remarkable.",
      name: "Emily T.",
      role: "Shoulder Rehabilitation",
      initials: "ET",
      color: '#06B6D4',
    },
  ];

  return (
    <section id="testimonials" ref={ref}>
      <div className="container">
        <div className="section-header reveal">
          <span className="tag">Patient Stories</span>
          <h2>Trusted by people who <span className="text-gradient">recovered with us</span></h2>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.5rem' }}>
          {testimonials.map((t, i) => (
            <div key={i} className={`card reveal reveal-delay-${i+1}`} style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', borderColor: 'var(--border-subtle)' }}>
              <div>
                <Stars />
                <p style={{ fontSize: '0.975rem', lineHeight: 1.75, fontStyle: 'italic', color: 'var(--text-secondary)', margin: 0, marginBottom: '2rem' }}>"{t.text}"</p>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.875rem', paddingTop: '1.5rem', borderTop: '1px solid var(--border-subtle)' }}>
                <div style={{ width: '44px', height: '44px', borderRadius: '50%', background: `rgba(${t.color.replace('#','').match(/.{2}/g).map(h=>parseInt(h,16)).join(',')},0.15)`, border: `1px solid rgba(${t.color.replace('#','').match(/.{2}/g).map(h=>parseInt(h,16)).join(',')},0.3)`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: '0.875rem', color: t.color, flexShrink: 0 }}>
                  {t.initials}
                </div>
                <div>
                  <div style={{ fontWeight: 700, fontSize: '0.925rem' }}>{t.name}</div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{t.role}</div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default Testimonials;
