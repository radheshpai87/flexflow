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

const CheckItem = ({ text, good }) => (
  <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.85rem', padding: '0.875rem 0', borderBottom: '1px solid var(--border-subtle)' }}>
    <div style={{ width: '22px', height: '22px', borderRadius: '50%', background: good ? 'rgba(16,185,129,0.15)' : 'rgba(239,68,68,0.15)', border: `1px solid ${good ? '#10B981' : '#EF4444'}`, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, color: good ? '#10B981' : '#EF4444', fontSize: '0.75rem', fontWeight: 700, marginTop: '1px' }}>
      {good ? '✓' : '✕'}
    </div>
    <span style={{ fontSize: '0.95rem', color: good ? 'var(--text-secondary)' : 'var(--text-muted)', lineHeight: 1.5 }}>{text}</span>
  </div>
);

const Comparison = () => {
  const ref = useRef(null);
  useReveal(ref);

  return (
    <section id="comparison" ref={ref}>
      <div className="container">
        <div className="section-header reveal">
          <span className="tag">The Difference</span>
          <h2>Why FlexFlow beats <span className="text-gradient">going it alone</span></h2>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem', maxWidth: '860px', margin: '0 auto' }}>
          {/* Without */}
          <div className="card reveal" style={{ borderColor: 'rgba(239,68,68,0.2)', borderTopColor: '#EF4444', borderTopWidth: '3px' }}>
            <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '1.1rem', marginBottom: '0.25rem', color: '#F87171' }}>
              <span style={{ fontSize: '1.2rem' }}>✕</span> Without FlexFlow
            </h3>
            <p style={{ fontSize: '0.85rem', marginBottom: '1.5rem', color: 'var(--text-muted)' }}>Recovering without AI guidance</p>
            {['Risk of overexertion and re-injury', 'No posture correction', 'No progress tracking', 'Injury risk increases over time', 'Guessing when to push harder'].map(t => (
              <CheckItem key={t} text={t} good={false} />
            ))}
          </div>

          {/* With */}
          <div className="card reveal reveal-delay-1" style={{ borderColor: 'rgba(59,130,246,0.3)', borderTopColor: '#3B82F6', borderTopWidth: '3px', position: 'relative' }}>
            <div style={{ position: 'absolute', top: '-1px', right: '1.5rem', background: 'var(--gradient-primary)', color: 'white', fontSize: '0.7rem', fontWeight: 700, padding: '3px 10px', borderRadius: '0 0 8px 8px', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
              Recommended
            </div>
            <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '1.1rem', marginBottom: '0.25rem', color: '#60A5FA' }}>
              <span style={{ fontSize: '1.2rem' }}>✓</span> With FlexFlow
            </h3>
            <p style={{ fontSize: '0.85rem', marginBottom: '1.5rem', color: 'var(--text-muted)' }}>AI-guided intelligent rehabilitation</p>
            {['Safe range monitoring every rep', 'Real-time posture correction', 'Doctor-guided movement limits', 'Structured, data-backed progress', 'Know exactly when to push harder'].map(t => (
              <CheckItem key={t} text={t} good={true} />
            ))}
          </div>
        </div>
      </div>
      <style>{`@media (max-width: 640px) { #comparison .container > div:last-child { grid-template-columns: 1fr !important; } }`}</style>
    </section>
  );
};

export default Comparison;
