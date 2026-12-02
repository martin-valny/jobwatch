import { useEffect, useMemo, useState } from "react";
import { Header } from "../components/Header";
import { DotMap } from "../map/DotMap";
import { rolesDensity } from "../map/dots";
import type { Snapshot } from "../types";
import { plural, REPO } from "../format";

const EVAL = `${REPO}/blob/main/eval/README.md`;

const ACCURACY = [
  { run: "Rules alone", open: "9 of 12", size: 11, closed: 0, unclear: 2 },
  { run: "Rules plus model, reading 1", open: "12 of 12", size: 16, closed: 1, unclear: 3 },
  { run: "Rules plus model, reading 2", open: "12 of 12", size: 18, closed: 2, unclear: 4 },
];

export function HowItWorks({ load }: { load?: () => Promise<Snapshot> }) {
  // The map is a picture of today's list; without the list (offline, a failed load) it is simply left out.
  const [snap, setSnap] = useState<Snapshot | null>(null);
  useEffect(() => {
    let live = true;
    load?.().then((s) => live && setSnap(s), () => {});
    return () => { live = false; };
  }, [load]);
  const roles = useMemo(() => (snap ? snap.roles.filter((r) => !r.broad) : []), [snap]);
  const lit = useMemo(() => rolesDensity(roles), [roles]);
  return (
    <>
      <Header current="how" />
      <main className="page prose">
        <h1>How jobwatch works</h1>
        <p className="lede">
          jobwatch is a small open-source program that reads public job boards every morning, keeps the roles in
          computational biology and nearby fields, and works out where each one can be done from.
        </p>

        <h2>Where the roles come from</h2>
        <p>
          Companies publish their open roles through job systems with public listings: Ashby, Greenhouse, Lever,
          SmartRecruiters, Workable, Recruitee, Personio and Teamtailor, and the career-site search of Workday and
          Phenom for large pharma companies. jobwatch reads a list of named companies, Y Combinator companies and
          several thousand boards found in the Common Crawl web archive. Some systems limit how fast they may be
          read, so the larger lists are read in turn over several days, and a system that asks jobwatch to slow
          down is not asked again until the next run.
        </p>
        <p>A role is kept when its title matches the field: computational biology, bioinformatics, machine learning for biology and similar.</p>

        <h2>How a role is placed</h2>
        <p>
          A role marked "Remote" is often only remote within one country. jobwatch reads the location the posting
          gives, the description (for wording such as "US only" or "anywhere in Europe"), and, where the system has
          one, the location question on the application form. When a model reading is available, a language
          model reads the posting once and must quote the sentence its answer rests on; a quote that is not in the
          posting is thrown away. Each role on the site shows the words its placement rests on, so you can check it.
        </p>
        <ul>
          <li><strong>Worldwide</strong>: the posting says anywhere, worldwide or global.</li>
          <li><strong>Europe-wide</strong>: Europe, the EU or EMEA as a whole.</li>
          <li><strong>Specific countries</strong>: one or more named European countries.</li>
          <li><strong>US &amp; Canada</strong>: remote, but only in the US or Canada.</li>
          <li><strong>Outside Europe &amp; the US</strong>: another named region or country.</li>
          <li><strong>Unclear</strong>: remote, but the posting does not say where. Ask the recruiter.</li>
        </ul>
        {snap && (
          <figure className="how-figure">
            <DotMap className="how-map" lit={lit} title={`Where the ${plural(roles.length, "role")} on the list can be done from`} />
            <figcaption className="how-map-label">Brighter where more of these roles can be done from</figcaption>
          </figure>
        )}

        <h2>How well it works</h2>
        <p>
          Placement is measured against 78 real postings, each labelled by hand. The measurement asks one question:
          whether a role open to someone living in Czechia reaches the top group, and whether a closed one gets
          there too. It does not yet score the six groups above. Rules measured on 2 December 2026, the model
          on 23 November:
        </p>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th scope="col">Run</th><th scope="col">Open roles in the top group</th><th scope="col">Top group size</th>
                <th scope="col">Closed roles in it</th><th scope="col">Unclear roles in it</th></tr>
            </thead>
            <tbody>
              {ACCURACY.map((a) => (
                <tr key={a.run}><th scope="row">{a.run}</th><td>{a.open}</td><td>{a.size}</td><td>{a.closed}</td><td>{a.unclear}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          The daily run currently uses the rules alone. The labels, the scoring script and the method are in{" "}
          <a href={EVAL}>eval/README.md</a>.
        </p>

        <h2>What it does not do</h2>
        <p>
          The list is a snapshot from the morning run, so a role may have closed since. jobwatch never applies for
          you and keeps no data about visitors; your filters stay in your own browser.
        </p>
      </main>
      <footer className="foot"><p><a href={REPO}>Source code on GitHub</a></p></footer>
    </>
  );
}
