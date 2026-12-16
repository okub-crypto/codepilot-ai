import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import Features from "../../components/common/Features";
import Hero from "../../components/common/Hero";
import Footer from "../../components/layout/Footer";
import Navbar from "../../components/layout/Navbar";
import CTA from "../../components/sections/CTA";
import FAQ from "../../components/sections/FAQ";
import Founder from "../../components/sections/Founder";
import HowItWorks from "../../components/sections/HowItWorks";
import Pricing from "../../components/sections/Pricing";
import Stats from "../../components/sections/Stats";
import TechStack from "../../components/sections/TechStack";

function HomePage() {
  const { hash } = useLocation();

  // React Router does not scroll to `#pricing` on its own, so the nav links
  // would otherwise land at the top of the page.
  useEffect(() => {
    if (!hash) return;
    document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: "smooth" });
  }, [hash]);

  return (
    <div className="min-h-screen bg-slate-950">
      <Navbar />
      <main>
        <Hero />
        <Features />
        <HowItWorks />
        <TechStack />
        <Stats />
        <Founder />
        <CTA />
        <Pricing />
        <FAQ />
      </main>
      <Footer />
    </div>
  );
}

export default HomePage;
