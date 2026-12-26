'use client';

import { useEffect } from 'react';
import initProjects from '@/lib/home/projects';
import initFamiliesSlider from '@/lib/home/families-slider';
import initProjectRing from '@/lib/home/project-ring';
import initWhyUs from '@/lib/home/why-us';
import initWhyVideo from '@/lib/home/why-video';
import initEnquiry from '@/lib/home/enquiry';
import initMailLinks from '@/lib/home/mail-links';
import initTeamProfiles from '@/lib/home/team-profiles';
import initPageLinks from '@/lib/home/page-links';

// Same order as the original <script> tags at the end of index.html. The page links go last, after the
// scripts that make links of their own (the "Why us" card).
const INITS = [
  initProjects,
  initFamiliesSlider,
  initProjectRing,
  initWhyUs,
  initWhyVideo,
  initEnquiry,
  initTeamProfiles,
  initMailLinks,
  initPageLinks,
];

let started = false;

// Browser caching. GitHub Pages lets browsers keep files for only 10 minutes and that cannot be changed there, so
// public/sw.js keeps them: a second visit on mobile data downloads almost nothing. The page tells it what this
// first visit already loaded. Not in development, where it would hide changes.
function keepForNextVisit() {
  if (process.env.NODE_ENV !== 'production' || !('serviceWorker' in navigator)) return;
  navigator.serviceWorker
    .register('/sw.js')
    .then(() => navigator.serviceWorker.ready)
    .then(({ active }) =>
      active.postMessage([location.pathname, ...performance.getEntriesByType('resource').map((x) => x.name)]),
    )
    .catch(() => {}); // private windows and old browsers go without
}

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
    keepForNextVisit();
  }, []);
  return null;
}
