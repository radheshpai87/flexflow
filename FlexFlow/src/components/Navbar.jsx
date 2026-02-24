import React, { useState, useEffect } from 'react';

const Navbar = () => {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const links = [
    { label: 'About', href: '#about' },
    { label: 'Features', href: '#features' },
    { label: 'How It Works', href: '#how-it-works' },
    { label: 'Testimonials', href: '#testimonials' },
  ];

  return (
    <>
      <style>{`
        .navbar {
          position: fixed;
          top: 0; left: 0; right: 0;
          z-index: 1000;
          transition: all 280ms cubic-bezier(0.4, 0, 0.2, 1);
          padding: 1.25rem 0;
        }
        .navbar.scrolled {
          background: rgba(5, 8, 20, 0.85);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border-bottom: 1px solid rgba(255,255,255,0.06);
          padding: 0.85rem 0;
          box-shadow: 0 4px 30px rgba(0,0,0,0.4);
        }
        .nav-inner {
          max-width: 1200px;
          margin: 0 auto;
          padding: 0 2rem;
          display: flex;
          align-items: center;
          justify-content: space-between;
        }
        .nav-logo {
          display: flex;
          align-items: center;
          gap: 0.6rem;
          font-size: 1.3rem;
          font-weight: 800;
          letter-spacing: -0.04em;
          color: #F1F5F9;
        }
        .logo-icon {
          width: 34px;
          height: 34px;
          border-radius: 9px;
          background: linear-gradient(135deg, #3B82F6, #8B5CF6);
          display: flex;
          align-items: center;
          justify-content: center;
          box-shadow: 0 0 16px rgba(59,130,246,0.5);
        }
        .nav-links {
          display: flex;
          align-items: center;
          gap: 0.25rem;
          list-style: none;
        }
        .nav-links a {
          position: relative;
          padding: 0.5rem 0.85rem;
          font-size: 0.9rem;
          font-weight: 500;
          color: rgba(241,245,249,0.65);
          border-radius: 8px;
          transition: color 200ms, background 200ms;
        }
        .nav-links a::after {
          content: '';
          position: absolute;
          left: 50%; right: 50%;
          bottom: 0;
          height: 2px;
          background: linear-gradient(90deg, #3B82F6, #8B5CF6);
          transition: left 200ms, right 200ms;
          border-radius: 2px;
        }
        .nav-links a:hover {
          color: #F1F5F9;
          background: rgba(255,255,255,0.05);
        }
        .nav-links a:hover::after {
          left: 0.85rem;
          right: 0.85rem;
        }
        .nav-actions { display: flex; align-items: center; gap: 0.75rem; }
        .hamburger {
          display: none;
          flex-direction: column;
          gap: 5px;
          background: none;
          border: none;
          cursor: pointer;
          padding: 4px;
        }
        .hamburger span {
          display: block;
          width: 22px;
          height: 2px;
          background: #F1F5F9;
          border-radius: 2px;
          transition: all 280ms;
        }
        @media (max-width: 768px) {
          .hamburger { display: flex; }
          .nav-links { display: none; }
          .nav-actions .btn { display: none; }
          .mobile-menu {
            position: fixed;
            inset: 0;
            top: 64px;
            background: rgba(5,8,20,0.97);
            backdrop-filter: blur(30px);
            padding: 2rem;
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
          }
          .mobile-menu a {
            padding: 1rem;
            font-size: 1.125rem;
            font-weight: 600;
            color: #F1F5F9;
            border-bottom: 1px solid rgba(255,255,255,0.06);
          }
        }
      `}</style>

      <nav className={`navbar ${scrolled ? 'scrolled' : ''}`}>
        <div className="nav-inner">
          {/* Logo */}
          <a href="#" className="nav-logo">
            <div className="logo-icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M22 12h-4l-3 9L9 3l-3 9H2"/>
              </svg>
            </div>
            FlexFlow
          </a>

          {/* Desktop Nav */}
          <ul className="nav-links">
            {links.map(link => (
              <li key={link.href}>
                <a href={link.href}>{link.label}</a>
              </li>
            ))}
          </ul>

          {/* Actions */}
          <div className="nav-actions">
            <button className="btn btn-primary" style={{ padding: '0.6rem 1.4rem', fontSize: '0.875rem' }}>Get Started →</button>
            <button className="hamburger" onClick={() => setMobileOpen(!mobileOpen)} aria-label="Toggle menu">
              <span style={{ transform: mobileOpen ? 'rotate(45deg) translate(5px, 5px)' : 'none' }} />
              <span style={{ opacity: mobileOpen ? 0 : 1 }} />
              <span style={{ transform: mobileOpen ? 'rotate(-45deg) translate(5px, -5px)' : 'none' }} />
            </button>
          </div>
        </div>

        {/* Mobile Menu */}
        {mobileOpen && (
          <div className="mobile-menu">
            {links.map(link => (
              <a key={link.href} href={link.href} onClick={() => setMobileOpen(false)}>{link.label}</a>
            ))}
            <button className="btn btn-primary" style={{ marginTop: '1.5rem' }}>Get Started →</button>
          </div>
        )}
      </nav>
    </>
  );
};

export default Navbar;
