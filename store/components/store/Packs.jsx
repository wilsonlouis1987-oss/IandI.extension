// <section> section of the store page. Prices come from lib/server/catalog.js, the list checkout charges.
import { CATALOG, computers } from '@/lib/server/catalog';
import { usd, inr, PRO_REGULAR_USD, PRO_REGULAR_INR } from './Download';

const { PRO, TOOL, TOOL_BEP, TOOL_FOLDER, TOOL_VIEWS } = CATALOG;
const both = (p) => `${usd(p.usd)} (${inr(p.inr)})`;

// A product's price with its India price under it.
function Money({ sku, size = '17px' }) {
  const p = CATALOG[sku];
  return (
    <span style={{ lineHeight: '1.25' }}>
      <b style={{ fontSize: size }}>{usd(p.usd)}</b>
      <br />
      <span style={{ fontSize: '12px', color: '#8A6414', fontWeight: '600' }}>{inr(p.inr)} in India</span>
    </span>
  );
}

export default function Packs() {
  return (
    <section id="packs" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div style={{ textAlign: 'center', display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <h2 style={{ margin: '0', fontSize: '28px' }}>Buy by category, or get everything</h2>
        <p style={{ margin: '0', fontSize: '15px', color: '#4A5568' }}>
          Each pack unlocks every tool in that group, including its free tools, for the Revit version you
          choose.
        </p>
      </div>
      <div
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '16px' }}
      >
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            A
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>Setup, BEP &amp; Views</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Project setup, the A14 project template, discipline standards, view templates and quality checks.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>49 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_A" />{' '}
            <a
              href="/buy.html?sku=PACK_A"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            B
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>Model Creation</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Grids, walls, doors, columns, footings, slabs, roofs, stairs, curtain walls, site and terrain from
            CAD, images or survey data.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>41 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_B" />{' '}
            <a
              href="/buy.html?sku=PACK_B"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            C
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>Interiors &amp; Finishes</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Room finishes, ceilings, floors, partitions, furniture, skirting, lights and interior elevations.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>11 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_C" />{' '}
            <a
              href="/buy.html?sku=PACK_C"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            D
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>Documentation &amp; Sheets</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Tags, dimensions, sheets, details, schedules, quantities and area statements.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>45 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_D" />{' '}
            <a
              href="/buy.html?sku=PACK_D"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            E
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>Export &amp; QA</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Model QA report, PDF, DWG, IFC and NWC export with transmittal, and the Revit version converter.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>5 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_E" />{' '}
            <a
              href="/buy.html?sku=PACK_E"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
        <div
          style={{
            background: '#FFFFFF',
            border: '1px solid #DDE3EA',
            borderRadius: '12px',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            gap: '10px',
            boxShadow: '0 2px 8px rgba(14,26,43,0.06)',
          }}
        >
          <div
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '8px',
              background: '#0B0B0B',
              color: '#E8C877',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            F
          </div>
          <h3 style={{ margin: '0', fontSize: '18px' }}>BIM Data &amp; Manager</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            Asset IDs and information, data checks, Excel exchange, model problems, progress reports, folder
            structure and the I&amp;I Assistant.
          </p>
          <p style={{ margin: '0', fontSize: '13px', color: '#4A5568' }}>16 tools</p>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              marginTop: 'auto',
              paddingTop: '8px',
              flexWrap: 'wrap',
            }}
          >
            <Money sku="PACK_F" />{' '}
            <a
              href="/buy.html?sku=PACK_F"
              style={{
                background: '#D8AD58',
                color: '#0B0B0B',
                textDecoration: 'none',
                padding: '10px 16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontWeight: '700',
              }}
            >
              Buy pack
            </a>
          </div>
        </div>
      </div>
      <div
        style={{
          background: '#0B0B0B',
          color: '#FFFFFF',
          border: '2px solid #D8AD58',
          borderRadius: '12px',
          padding: '24px',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '16px',
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: '1 1 320px' }}>
          <span style={{ fontSize: '11px', fontWeight: '700', letterSpacing: '0.08em', color: '#E8C877' }}>
            BEST VALUE
          </span>
          <h3 style={{ margin: '0', fontSize: '22px', color: '#E8C877' }}>All Access: every tool</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#CBD5E1', lineHeight: '1.5' }}>
            All 167 tools across A to F, plus every future update for your Revit version. The six packs bought
            separately cost $424.
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
          <span style={{ fontWeight: '700', fontSize: '22px', lineHeight: '1.3' }}>
            {usd(PRO_REGULAR_USD)}{' '}
            <span style={{ fontSize: '13px', fontWeight: '600', color: '#E8C877' }}>
              launch price {usd(PRO.usd)}
            </span>
            <br />
            <span style={{ fontSize: '13px', fontWeight: '600', color: '#E8C877' }}>
              India {inr(PRO_REGULAR_INR)}, launch price {inr(PRO.inr)}
            </span>
          </span>{' '}
          <a
            href="/buy.html?sku=PRO"
            style={{
              background: '#D8AD58',
              color: '#0B0B0B',
              textDecoration: 'none',
              padding: '12px 22px',
              borderRadius: '6px',
              fontSize: '14px',
              fontWeight: '700',
            }}
          >
            Buy All Access
          </a>
        </div>
      </div>
      <div
        style={{
          background: '#FFFFFF',
          border: '1px solid #DDE3EA',
          borderRadius: '12px',
          padding: '20px',
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '16px',
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', flex: '1 1 320px' }}>
          <h3 style={{ margin: '0', fontSize: '18px' }}>BEP + Project &amp; Folder Management Suite</h3>
          <p style={{ margin: '0', fontSize: '14px', color: '#4A5568', lineHeight: '1.5' }}>
            A00 BIM Execution Plan setup, A14 ISO 19650 folder system with BEP, MIDP and transmittal
            templates, and A01 Project Info from Excel. Single prices: BEP {usd(TOOL_BEP.usd)}, Folder System{' '}
            {usd(TOOL_FOLDER.usd)}, Project Info {usd(TOOL.usd)}.
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
          <Money sku="SUITE_BEP" size="20px" />{' '}
          <a
            href="/buy.html?sku=SUITE_BEP"
            style={{
              background: '#D8AD58',
              color: '#0B0B0B',
              textDecoration: 'none',
              padding: '10px 16px',
              borderRadius: '6px',
              fontSize: '13px',
              fontWeight: '700',
            }}
          >
            Buy Suite
          </a>
        </div>
      </div>
      <p style={{ margin: '0', textAlign: 'center', fontSize: '13px', color: '#4A5568' }}>
        Single tools: {both(TOOL)} each; View Discipline {both(TOOL_VIEWS)}, BEP {both(TOOL_BEP)}, Folder System{' '}
        {both(TOOL_FOLDER)}. One-time payment per Revit version, {computers(TOOL.seats)} per licence.
      </p>
    </section>
  );
}
