// The top of a website page other than the home page: a short label, the page's one <h1> and a line or two
// about it.
export default function PageIntro({ kicker, title, children }) {
  return (
    <section className="band pin">
      <div className="wrap">
        <p className="kick">{kicker}</p>
        <h1>{title}</h1>
        <p className="lead">{children}</p>
      </div>
    </section>
  );
}
