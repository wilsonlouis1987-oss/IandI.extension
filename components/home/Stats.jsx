// <section> from the original index.html.
export default function Stats() {
  return (
    <section className="band" style={{ paddingTop: 'clamp(32px,4vw,56px)', paddingBottom: '0' }}>
      <div className="wrap stats">
        <div>
          <b data-n="15" data-s="+">
            15+
          </b>
          <span>Years of founder experience in BIM and coordination</span>
        </div>
        <div>
          <b data-n="2" data-s="+">
            2+
          </b>
          <span>Years of company delivery</span>
        </div>
        <div>
          <b data-n="11">11</b>
          <span>Disciplines under one roof</span>
        </div>
        <div>
          <b data-n="11">11</b>
          <span>Selected projects, from Qatar to Kerala</span>
        </div>
      </div>
    </section>
  );
}
