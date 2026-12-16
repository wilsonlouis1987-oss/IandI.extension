'use client';

import { useEffect } from 'react';
import initProjects from '@/lib/home/projects';
import initFamiliesSlider from '@/lib/home/families-slider';
import initProjectRing from '@/lib/home/project-ring';
import initWhyUs from '@/lib/home/why-us';
import initWhyVideo from '@/lib/home/why-video';
import initFloatingCall from '@/lib/home/floating-call';
import initEnquiry from '@/lib/home/enquiry';
import initTeamProfiles from '@/lib/home/team-profiles';

// Same order as the original <script> tags at the end of index.html.
const INITS = [
  initProjects,
  initFamiliesSlider,
  initProjectRing,
  initWhyUs,
  initWhyVideo,
  initFloatingCall,
  initEnquiry,
  initTeamProfiles,
];

let started = false;

// Runs the original page scripts once, after React has rendered the page.
// The guard stops React Strict Mode (development) from running them twice.
export default function HomeScripts() {
  useEffect(() => {
    if (started) return;
    started = true;
    for (const init of INITS) {
      try {
        init();
      } catch (error) {
        // Each original <script> failed on its own, so one error must not stop the others.
        console.error(error);
      }
    }
  }, []);
  return null;
}
