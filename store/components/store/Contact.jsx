import ContactForm from './ContactForm';

// <section> section of the store page.
export default function Contact() {
  return (
    <section
      id="contact"
      style={{
        background: '#FFFFFF',
        border: '1px solid #DDE3EA',
        borderRadius: '12px',
        padding: '28px',
        display: 'flex',
        flexDirection: 'column',
        gap: '18px',
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
        <h2 style={{ margin: '0', fontSize: '24px' }}>Contact us</h2>
        <p style={{ margin: '0', fontSize: '15px', color: '#4A5568', lineHeight: '1.5' }}>
          Office quotes, discounts, support or a custom script request. Send your message here and we reply by
          email.
        </p>
      </div>
      <ContactForm
        style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '16px' }}
      >
        <input type="hidden" name="form-name" defaultValue="contact" />{' '}
        <label
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: '14px',
            fontWeight: '600',
          }}
        >
          Your name
          <input
            type="text"
            name="name"
            required="required"
            autoComplete="name"
            style={{
              font: 'inherit',
              fontWeight: '400',
              padding: '12px',
              border: '1px solid #C9D1DB',
              borderRadius: '8px',
              minHeight: '44px',
              boxSizing: 'border-box',
            }}
          />
        </label>{' '}
        <label
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: '14px',
            fontWeight: '600',
          }}
        >
          Email
          <input
            type="email"
            name="email"
            required="required"
            autoComplete="email"
            style={{
              font: 'inherit',
              fontWeight: '400',
              padding: '12px',
              border: '1px solid #C9D1DB',
              borderRadius: '8px',
              minHeight: '44px',
              boxSizing: 'border-box',
            }}
          />
        </label>{' '}
        <label
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: '14px',
            fontWeight: '600',
          }}
        >
          Company (optional)
          <input
            type="text"
            name="company"
            autoComplete="organization"
            style={{
              font: 'inherit',
              fontWeight: '400',
              padding: '12px',
              border: '1px solid #C9D1DB',
              borderRadius: '8px',
              minHeight: '44px',
              boxSizing: 'border-box',
            }}
          />
        </label>{' '}
        <label
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: '14px',
            fontWeight: '600',
          }}
        >
          Topic
          <select
            name="topic"
            style={{
              font: 'inherit',
              fontWeight: '400',
              padding: '12px',
              border: '1px solid #C9D1DB',
              borderRadius: '8px',
              minHeight: '44px',
              background: '#FFFFFF',
            }}
          >
            <option>Office licence quote</option>
            <option>Student or educator discount</option>
            <option>Licence key or activation</option>
            <option>Support or bug report</option>
            <option>Custom script request</option>
            <option>Other</option>
          </select>
        </label>{' '}
        <label
          style={{
            gridColumn: '1 / -1',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: '14px',
            fontWeight: '600',
          }}
        >
          Message
          <textarea
            name="message"
            required="required"
            rows="5"
            style={{
              font: 'inherit',
              fontWeight: '400',
              padding: '12px',
              border: '1px solid #C9D1DB',
              borderRadius: '8px',
              resize: 'vertical',
            }}
          />
        </label>
        <p style={{ display: 'none' }}>
          <label>
            Leave this empty
            <input name="bot-field" />
          </label>
        </p>
        <div
          style={{
            gridColumn: '1 / -1',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '12px',
          }}
        >
          <span style={{ fontSize: '13px', color: '#4A5568' }}>We usually reply within one working day.</span>{' '}
          <button
            type="submit"
            style={{
              font: 'inherit',
              fontWeight: '700',
              background: '#D8AD58',
              color: '#0B0B0B',
              border: 'none',
              borderRadius: '8px',
              padding: '14px 24px',
              minHeight: '44px',
              cursor: 'pointer',
            }}
          >
            Send message
          </button>
        </div>
      </ContactForm>
    </section>
  );
}
