import { ArrowLeft, Hammer } from "lucide-react";
import { Link } from "react-router";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";

type Props = { title: string; about: string; phase?: string };

/** Stands in for a screen that is not built yet, and says so plainly. Removed screen by screen in U3 to U6. */
export function Planned({ title, about, phase }: Props) {
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-semibold">{title}</h1>
      <EmptyState icon={<Hammer aria-hidden />} title={phase ? `This screen is built in phase ${phase}` : "Page not found"}>
        <p>{about}</p>
        <Button asChild>
          <Link to="/"><ArrowLeft aria-hidden /> Back to Home</Link>
        </Button>
      </EmptyState>
    </div>
  );
}
