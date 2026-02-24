import React from 'react';
import './index.css';
import Navbar from './components/Navbar';
import Hero from './components/Hero';
import About from './components/About';
import Features from './components/Features';
import HowItWorks from './components/HowItWorks';
import Comparison from './components/Comparison';
import Audience from './components/Audience';
import SmartFeatures from './components/SmartFeatures';
import SafetyTrust from './components/SafetyTrust';
import Testimonials from './components/Testimonials';
import Footer from './components/Footer';

function App() {
  return (
    <div className="noise">
      <Navbar />
      <Hero />
      <About />
      <Features />
      <HowItWorks />
      <Comparison />
      <Audience />
      <SmartFeatures />
      <SafetyTrust />
      <Testimonials />
      <Footer />
    </div>
  );
}

export default App;

