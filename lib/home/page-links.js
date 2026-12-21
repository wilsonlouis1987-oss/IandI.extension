// Sections made for the home page link to each other (#contact, #services…). On a page without the
// section, the link goes to the page that has it. A link to the enquiry form takes its own text along,
// so the form there can preselect the enquiry type (lib/home/enquiry.js).
export const PAGE_OF = {
  contact: '/contact',
  services: '/services',
  interiors: '/services',
  automation: '/bim-automation',
};

export default function initPageLinks() {
  document.querySelectorAll('a[href^="#"]').forEach((a) => {
    const id = a.getAttribute('href').slice(1);
    if (!PAGE_OF[id] || document.getElementById(id)) return;
    const about = id === 'contact' ? `?about=${encodeURIComponent(a.textContent.trim())}` : '';
    a.setAttribute('href', `${PAGE_OF[id]}${about}#${id}`);
  });
}
