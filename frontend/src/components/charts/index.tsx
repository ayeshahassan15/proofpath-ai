"use client";

import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const axis = { stroke: "var(--muted)", fontSize: 12 };

/** Charts always ship with a visually hidden data table so screen-reader users get the same numbers. */
function DataTable({ caption, rows }: { caption: string; rows: [string, string | number][] }) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <tbody>
        {rows.map(([k, v], i) => (
          <tr key={i}>
            <th scope="row">{k}</th>
            <td>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ScoreLine({ data, label }: { data: { date: string; score: number; title: string }[]; label: string }) {
  return (
    <figure dir="ltr">
      <div className="h-52" aria-hidden>
        <ResponsiveContainer>
          <LineChart accessibilityLayer={false} data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis dataKey="date" {...axis} />
            <YAxis domain={[0, 100]} {...axis} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} />
            <Line type="monotone" dataKey="score" stroke="var(--brand)" strokeWidth={2} dot={{ r: 3 }} name="%" />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <DataTable caption={label} rows={data.map((d) => [`${d.date} ${d.title}`, `${d.score}%`])} />
    </figure>
  );
}

export function ActivityBars({ data, label }: { data: { week: string; events: number }[]; label: string }) {
  return (
    <figure dir="ltr">
      <div className="h-40" aria-hidden>
        <ResponsiveContainer>
          <BarChart accessibilityLayer={false} data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="week" {...axis} />
            <YAxis allowDecimals={false} {...axis} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} />
            <Bar dataKey="events" fill="var(--brand)" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <DataTable caption={label} rows={data.map((d) => [d.week, d.events])} />
    </figure>
  );
}

export function SkillBars({ data, label }: { data: { name: string; score: number; importance: number }[]; label: string }) {
  return (
    <figure dir="ltr">
      <div style={{ height: Math.max(160, data.length * 28) }} aria-hidden>
        <ResponsiveContainer>
          <BarChart accessibilityLayer={false} data={data} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 8 }}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" horizontal={false} />
            <XAxis type="number" domain={[0, 100]} {...axis} />
            <YAxis type="category" dataKey="name" width={150} {...axis} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} />
            <Bar dataKey="score" fill="var(--brand)" radius={[0, 4, 4, 0]} name="%" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <DataTable caption={label} rows={data.map((d) => [d.name, `${d.score}%`])} />
    </figure>
  );
}
