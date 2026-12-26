// <section> section of the store page.
export default function Featured() {
  return (
    <section id="featured" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div style={{ textAlign: 'center', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <span style={{ fontSize: '12px', fontWeight: '700', letterSpacing: '0.08em', color: '#8A6414' }}>
          FEATURED TOOLS
        </span>
        <h2 style={{ margin: '0', fontSize: '30px' }}>Build the model, not just the data</h2>
        <p
          style={{
            margin: '0 auto',
            fontSize: '15px',
            color: '#4A5568',
            maxWidth: '680px',
            lineHeight: '1.5',
          }}
        >
          Most Revit add-ins manage parameters and sheets. I&amp;I BIM Tools also builds the model itself:
          from CAD, plan images and PDFs, straight into native Revit walls, stairs, structure and sheets.
        </p>
      </div>
      <div
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))', gap: '16px' }}
      >
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              B14
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>B · Model Creation</span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>Plan to 3D</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            A floor plan picture or PDF becomes a 3D Revit model.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Reads the dimensions on the plan for the scale, then makes walls with their thickness, doors and
            windows in place. Works with JPG, PNG and PDF plans.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              A14
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>A · Setup</span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>Project Template from Excel</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            Your whole office template, built in one run.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Materials, hatches, line and object styles, types, MEP systems, filters, view templates,
            parameters, schedules and ISO 19650 sheets from one standards file. Check, show errors and reset
            included.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              B24
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>B · Model Creation</span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>Automatic Stair Generator</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            Native Revit stairs from a line, shaft, room or CAD.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Straight, L, U, dog-leg and multi-flight stairs with landings and railings, floor to floor or on
            chosen levels, checked for riser, tread, landing, headroom and clashes.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              B25
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>B · Model Creation</span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>AI Structural Genius</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            Columns, beams and footings proposed from the architecture.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Studies the architectural model and proposes a structural layout with a load take-down, checks and
            a report. Native structural elements are made after approval.
          </p>
          <p
            style={{
              margin: '0',
              fontSize: '12px',
              color: '#78350F',
              background: '#FEF3C7',
              borderRadius: '6px',
              padding: '6px 10px',
              lineHeight: '1.4',
            }}
          >
            Preliminary proposal only. It must be checked and approved by a qualified structural engineer.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              D16
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>D · Documentation</span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>Auto Dimension</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            Every dimension string in a plan, in one click.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Grid to grid, wall to wall, wall to door and window, wall thickness and overall size, as evenly
            spaced strings in your own dimension styles. Run again and they are replaced, not doubled.
          </p>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <span
              style={{
                fontFamily: "'Space Grotesk', sans-serif",
                fontWeight: '700',
                fontSize: '14px',
                background: '#0B0B0B',
                color: '#E8C877',
                borderRadius: '6px',
                padding: '4px 9px',
              }}
            >
              MGR
            </span>{' '}
            <span style={{ fontSize: '12px', fontWeight: '600', color: '#4A5568' }}>
              F · BIM Data &amp; Manager
            </span>
          </div>
          <h3 style={{ margin: '0', fontSize: '19px', lineHeight: '1.3' }}>Model Problems</h3>
          <p
            style={{ margin: '0', fontSize: '15px', fontWeight: '600', color: '#0E1A2B', lineHeight: '1.45' }}
          >
            One list of what is wrong, with one-click fixes.
          </p>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Collects the model problems in one place, links each one to the I&amp;I tool that fixes it, and
            keeps a history for the Progress Report.
          </p>
        </div>
      </div>
      <p style={{ margin: '0', textAlign: 'center', fontSize: '15px' }}>
        <a href="#tools">See all 167 tools below</a>
      </p>
    </section>
  );
}
