import { DataTable } from "@/components/DataTable";
import { Card, CardHeader } from "@/components/ui/card";
import { useHealth } from "@/lib/api";

const TEAM = [["Jnanesh J P", "1RV24CS112"], ["Jhenkar H N", "1RV25CS409"], ["Likhith", "1RV25CS411"]];
const COURSE = [
  ["Course", "Artificial Intelligence and Machine Learning (IS353IA), Experiential Learning"],
  ["Academic year", "2026–27"],
  ["Guide", "Prof. Sahana D Shejwadkar, Assistant Professor"],
  ["Department", "Computer Science and Engineering"],
  ["College", "RV College of Engineering, Bengaluru"],
];
const STACK = [
  ["Detector", "Ultralytics YOLO26n", "AGPL-3.0"],
  ["Deep learning", "PyTorch, torchvision", "BSD-3-Clause"],
  ["Classical models", "scikit-learn, scikit-image", "BSD-3-Clause"],
  ["Image processing", "OpenCV", "Apache-2.0"],
  ["Server", "FastAPI, SQLite", "MIT, public domain"],
  ["Web app", "React, Tailwind CSS, Recharts, Motion, Radix UI", "MIT"],
  ["Icons and fonts", "Lucide, Inter, Archivo, JetBrains Mono", "ISC, OFL-1.1"],
  ["PDF reports", "ReportLab", "BSD-3-Clause"],
];

export function About() {
  const version = useHealth().data?.version;
  return (
    <div className="space-y-6">
      <header className="dark rounded-card bg-background px-6 py-14 lg:px-12">
        <h1 className="display max-w-4xl text-[clamp(2.25rem,5vw,4.5rem)]">Design-Aware AI for Jewellery Defect Inspection</h1>
        <p className="mt-6 max-w-2xl text-lg text-muted-foreground">JewelInspect compares every stone of a ring with its design, explains what it found, and asks a person when it is not sure.</p>
      </header>
      <ul className="grid gap-4 sm:grid-cols-3">
        {TEAM.map(([name, usn]) => (
          <li key={usn} className="rounded-card bg-card p-6"><p className="font-heading text-2xl font-bold">{name}</p><p className="mt-1 font-mono text-muted-foreground">{usn}</p></li>
        ))}
      </ul>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Course" />
          <dl className="space-y-3">
            {COURSE.map(([k, v]) => <div key={k}><dt className="text-sm text-muted-foreground">{k}</dt><dd className="font-medium">{v}</dd></div>)}
          </dl>
        </Card>
        <Card>
          <CardHeader title="Built with" />
          <DataTable text caption="Technology and licences" head={["Part", "Software", "Licence"]} rows={STACK} />
          <p className="mt-4 text-sm text-muted-foreground">YOLO is under AGPL-3.0: a closed product built on it would need a licence from Ultralytics. All images and the film are computer-made by this project.{version && ` Version ${version}.`}</p>
        </Card>
      </div>
    </div>
  );
}
