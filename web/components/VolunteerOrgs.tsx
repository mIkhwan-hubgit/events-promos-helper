import { VOLUNTEER_GROUPS } from "@/lib/volunteer-orgs";

// Hand-picked groups that take volunteers all year, for when there's no dated role that suits you
export default function VolunteerOrgs() {
  return (
    <div className="mt-12">
      <h2 className="font-display text-2xl font-semibold">Volunteer all year round</h2>
      <p className="mt-1 text-muted">These groups in KL and Selangor welcome volunteers regularly. Check their page for the next session.</p>
      <div className="mt-4 grid gap-6">
        {VOLUNTEER_GROUPS.map((group) => (
          <section key={group.cause}>
            <h3 className="font-display text-lg font-semibold">{group.cause}</h3>
            <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {group.orgs.map((org) => (
                <li key={org.name} className="card-hover rounded-2xl border-[1.5px] border-line bg-surface p-4">
                  <span className="font-display text-lg font-semibold">{org.name}</span>
                  <p className="text-sm text-muted">{org.note}</p>
                  <a
                    href={org.link}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-2 inline-block text-sm font-semibold text-accent hover:underline"
                  >
                    Volunteer page ↗
                  </a>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}