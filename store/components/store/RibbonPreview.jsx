// <section> section of the store page.
export default function RibbonPreview() {
  return (
    <section
      aria-label="I&amp;I BIM Tools ribbon in Revit"
      style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}
    >
      <div
        style={{
          background: '#2B2F36',
          borderRadius: '12px',
          overflowX: 'auto',
          boxShadow: '0 6px 18px rgba(14,26,43,0.15)',
        }}
      >
        <img
          src="/img/ribbon.png"
          alt="The I&amp;I BIM Tools tab in Revit, with Setup, Model, Annotate, Sheets, Interior and Issue panels"
          style={{ display: 'block', width: '100%', minWidth: '900px', height: 'auto' }}
        />
      </div>
      <p style={{ margin: '0', textAlign: 'center', fontSize: '13px', color: '#4A5568' }}>
        The I&amp;I BIM Tools tab as it appears in Revit · 167 tools in 6 groups: A Setup · B Model · C
        Interiors · D Documentation · E Export &amp; QA · F BIM Data &amp; Manager
      </p>
    </section>
  );
}
