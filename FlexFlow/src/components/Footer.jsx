import React from 'react';

const Footer = () => {
  const year = new Date().getFullYear();

  const SocialLink = ({ children, href = '#' }) => (
    <a href={href} style={{
      width: '38px', height: '38px', borderRadius: '10px',
      border: '1px solid var(--border-visible)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      color: 'var(--text-muted)',
      transition: 'all 200ms',
    }}
    onMouseOver={e => { e.currentTarget.style.borderColor = 'var(--blue)'; e.currentTarget.style.color = 'var(--blue-light)'; e.currentTarget.style.background = 'rgba(59,130,246,0.1)'; }}
    onMouseOut={e => { e.currentTarget.style.borderColor = 'var(--border-visible)'; e.currentTarget.style.color = 'var(--text-muted)'; e.currentTarget.style.background = 'transparent'; }}
    >
      {children}
    </a>
  );

  return (
    <>
      {/* Final CTA */}
      <section style={{ padding: '7rem 0', position: 'relative', overflow: 'hidden', textAlign: 'center' }}>
        <div style={{ position: 'absolute', inset: 0, background: 'radial-gradient(ellipse 70% 60% at 50% 50%, rgba(59,130,246,0.12) 0%, transparent 70%)' }} />
        <div style={{ position: 'absolute', inset: 0, backgroundImage: 'linear-gradient(rgba(255,255,255,0.015) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.015) 1px, transparent 1px)', backgroundSize: '50px 50px' }} />
        <div className="container" style={{ position: 'relative', zIndex: 2 }}>
          <span className="tag" style={{ marginBottom: '2rem' }}>Start Today</span>
          <h2 style={{ marginBottom: '1.5rem', maxWidth: '700px', margin: '0 auto 1.5rem' }}>
            Ready to recover the <span className="text-gradient">right way?</span>
          </h2>
          <p style={{ maxWidth: '500px', margin: '0 auto 3rem', fontSize: '1.1rem' }}>
            Join thousands of patients recovering smarter, safer, and faster with AI-guided physiotherapy at home.
          </p>
          <div style={{ display: 'flex', gap: '1rem', justifyContent: 'center', flexWrap: 'wrap' }}>
            <button className="btn btn-primary" style={{ padding: '1rem 2.25rem', fontSize: '1rem' }}>
              Start Your Safe Recovery →
            </button>
            <button className="btn btn-ghost" style={{ padding: '1rem 2.25rem', fontSize: '1rem' }}>
              Try Free Demo
            </button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer style={{ background: 'var(--bg-surface)', borderTop: '1px solid var(--border-subtle)', padding: '3.5rem 0 2.5rem' }}>
        <div className="container">
          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr', gap: '3rem', paddingBottom: '3rem', borderBottom: '1px solid var(--border-subtle)' }}>
            {/* Brand */}
            <div>
              <a href="#" style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontWeight: 800, fontSize: '1.2rem', letterSpacing: '-0.04em', color: 'var(--text-primary)', marginBottom: '1.1rem' }}>
                <div style={{ width: '30px', height: '30px', borderRadius: '8px', background: 'var(--gradient-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: '0 0 12px rgba(59,130,246,0.4)' }}>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M22 12h-4l-3 9L9 3l-3 9H2"/>
                  </svg>
                </div>
                FlexFlow
              </a>
              <p style={{ fontSize: '0.875rem', color: 'var(--text-muted)', maxWidth: '260px', lineHeight: 1.7, margin: '0 0 1.5rem' }}>
                AI-powered posture detection for safe, personalized rehabilitation from the comfort of home.
              </p>
              <div style={{ display: 'flex', gap: '0.75rem' }}>
                <SocialLink>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 4s-.7 2.1-2 3.4c1.6 10-9.4 17.3-18 11.6 2.2.1 4.4-.6 6-2C3 15.5.5 9.6 3 5c2.2 2.6 5.6 4.1 9 4-.9-4.2 4-6.6 7-3.8 1.1 0 3-1.2 3-1.2z"/></svg>
                </SocialLink>
                <SocialLink>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z"></path><rect x="2" y="9" width="4" height="12"></rect><circle cx="4" cy="4" r="2"></circle></svg>
                </SocialLink>
                <SocialLink>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="2" y="2" width="20" height="20" rx="5" ry="5"></rect><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"></path><line x1="17.5" y1="6.5" x2="17.51" y2="6.5"></line></svg>
                </SocialLink>
              </div>
            </div>

            {/* Links */}
            {[
              { title: 'Product', links: ['Features', 'How It Works', 'Testimonials', 'Pricing'] },
              { title: 'Company', links: ['About', 'Blog', 'Careers', 'Contact'] },
              { title: 'Legal', links: ['Privacy Policy', 'Terms of Service', 'Cookie Policy'] },
            ].map(col => (
              <div key={col.title}>
                <h4 style={{ fontSize: '0.8rem', fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--text-secondary)', marginBottom: '1.25rem' }}>{col.title}</h4>
                <ul style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '0.7rem' }}>
                  {col.links.map(link => (
                    <li key={link}>
                      <a href="#" style={{ fontSize: '0.875rem', color: 'var(--text-muted)', transition: 'color 150ms' }}
                        onMouseOver={e => e.target.style.color = 'var(--text-primary)'}
                        onMouseOut={e => e.target.style.color = 'var(--text-muted)'}
                      >{link}</a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '2rem', flexWrap: 'wrap', gap: '1rem' }}>
            <span style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>© {year} FlexFlow AI. All rights reserved.</span>
            <span style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>Not a replacement for professional medical advice.</span>
          </div>
        </div>

        <style>{`@media (max-width: 768px) { footer .container > div:first-child { grid-template-columns: 1fr !important; gap: 2rem !important; } footer .container > div:last-child { flex-direction: column; align-items: flex-start; } }`}</style>
      </footer>
    </>
  );
};

export default Footer;
