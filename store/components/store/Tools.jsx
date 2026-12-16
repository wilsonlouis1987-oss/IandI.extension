import ToolFilter from './ToolFilter';

// The tool catalogue: heading, group filter and the 167 tool cards.
export default function Tools() {
  return (
    <section id="tools" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div style={{ textAlign: 'center', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <h2 style={{ margin: '0', fontSize: '28px' }}>Every tool, explained</h2>
        <p style={{ margin: '0', fontSize: '15px', color: '#4A5568' }}>
          Pick a group to see what each tool does. Green tools are free for 30 days. All others run in preview
          until you buy a licence.
        </p>
      </div>
      <ToolFilter />
    </section>
  );
}
