import { useEffect, useRef } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Navbar } from '../components/Navbar';
import { HeroSection } from '../components/sections/HeroSection';
import { ChallengeSection } from '../components/sections/ChallengeSection';
import { IntroPlatformSection } from '../components/sections/IntroPlatformSection';
import { SevenAgentsSection } from '../components/sections/SevenAgentsSection';
import { MissionFlowSection } from '../components/sections/MissionFlowSection';
import { DigitalTwinSection } from '../components/sections/DigitalTwinSection';
import { DescentPlumeSection } from '../components/sections/DescentPlumeSection';
import { StressTestSection } from '../components/sections/StressTestSection';
import { PariSection } from '../components/sections/PariSection';
import { ArchitectureSection } from '../components/sections/ArchitectureSection';
import { EvidenceSection } from '../components/sections/EvidenceSection';
import { TechOutcomesSection } from '../components/sections/TechOutcomesSection';
import { FinalCtaFooter } from '../components/sections/FinalCtaFooter';
import { usePrefersReducedMotion } from '../utils/webgl';

gsap.registerPlugin(ScrollTrigger);

interface LandingPageProps {
  onOpenMissionConsole: () => void;
}

export function LandingPage({ onOpenMissionConsole }: LandingPageProps) {
  const mainRef = useRef<HTMLDivElement>(null);
  const reducedMotion = usePrefersReducedMotion();

  useEffect(() => {
    if (reducedMotion || !mainRef.current) return;
    const ctx = gsap.context(() => {
      const blocks = gsap.utils.toArray<HTMLElement>('.reveal-section');
      blocks.forEach((el) => {
        gsap.fromTo(
          el,
          { opacity: 0.25, y: 24 },
          {
            opacity: 1,
            y: 0,
            duration: 0.65,
            ease: 'power2.out',
            scrollTrigger: {
              trigger: el,
              start: 'top 92%',
              once: true,
            },
          }
        );
      });
    }, mainRef);

    const refreshId = window.setTimeout(() => ScrollTrigger.refresh(), 400);
    return () => {
      window.clearTimeout(refreshId);
      ctx.revert();
    };
  }, [reducedMotion]);

  return (
    <div ref={mainRef} className="min-h-screen bg-[#03060d] text-slate-100">
      <Navbar onOpenMissionConsole={onOpenMissionConsole} />
      <main>
        <HeroSection onOpenMissionConsole={onOpenMissionConsole} />
        <ChallengeSection />
        <IntroPlatformSection />
        <SevenAgentsSection />
        <MissionFlowSection />
        <DigitalTwinSection />
        <DescentPlumeSection />
        <StressTestSection />
        <PariSection />
        <ArchitectureSection />
        <EvidenceSection />
        <TechOutcomesSection />
      </main>
      <FinalCtaFooter onExploreConsole={onOpenMissionConsole} />
    </div>
  );
}
